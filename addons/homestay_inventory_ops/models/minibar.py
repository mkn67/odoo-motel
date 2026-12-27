from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import float_compare

_MINIBAR_LINK = object()


class MinibarShortage(UserError):
    pass


class HomestayService(models.Model):
    _inherit = 'homestay.service'

    product_id = fields.Many2one(
        'product.product', string='Sản phẩm kho liên kết', check_company=True,
        help='Hàng Minibar/vật tư bán kèm. Khi bán dịch vụ này, tồn kho được trừ tự động.',
    )
    deduct_minibar_stock = fields.Boolean(
        string='Tự trừ tồn kho khi bán', default=False,
        help='Tạo phiếu xuất từ vị trí Minibar tới khách hàng cho mỗi dòng dịch vụ trên phiếu thuê.',
    )
    minibar_qty_available = fields.Float(
        string='Tồn Minibar khả dụng',
        compute='_compute_minibar_stock_availability',
        compute_sudo=True,
    )
    is_minibar_in_stock = fields.Boolean(
        string='Còn tồn Minibar',
        compute='_compute_minibar_stock_availability',
        search='_search_is_minibar_in_stock',
        compute_sudo=True,
    )

    def _get_minibar_location(self, company):
        if not company:
            return self.env['stock.location'].sudo().browse()
        warehouse = self.env['stock.warehouse'].sudo().search([('company_id', '=', company.id)], limit=1)
        if not warehouse:
            return self.env['stock.location'].sudo().browse()
        return self.env['stock.location'].sudo().search([
            ('usage', '=', 'internal'),
            ('id', 'child_of', warehouse.view_location_id.id),
            ('name', 'ilike', 'minibar'),
        ], limit=1)

    @api.depends('deduct_minibar_stock', 'product_id', 'company_id')
    def _compute_minibar_stock_availability(self):
        location_cache = {}
        for service in self:
            if not (service.deduct_minibar_stock and service.product_id):
                service.minibar_qty_available = 0.0
                service.is_minibar_in_stock = True
                continue
            company = service.company_id or self.env.company
            if company.id not in location_cache:
                location_cache[company.id] = service._get_minibar_location(company)
            minibar_loc = location_cache[company.id]
            if not minibar_loc:
                service.minibar_qty_available = 0.0
                service.is_minibar_in_stock = False
                continue
            qty = service.product_id.sudo().with_company(company).with_context(location=minibar_loc.id).free_qty
            service.minibar_qty_available = max(0.0, qty)
            service.is_minibar_in_stock = float_compare(
                qty, 0.0, precision_rounding=service.product_id.uom_id.rounding
            ) > 0

    @api.model
    def _search_is_minibar_in_stock(self, operator, value):
        services = self.sudo().search([
            ('deduct_minibar_stock', '=', True),
            ('product_id', '!=', False),
        ])
        location_cache = {}
        out_of_stock_ids = []
        for service in services:
            company = service.company_id or self.env.company
            if company.id not in location_cache:
                location_cache[company.id] = service._get_minibar_location(company)
            minibar_loc = location_cache[company.id]
            if not minibar_loc:
                out_of_stock_ids.append(service.id)
                continue
            qty = service.product_id.sudo().with_company(company).with_context(location=minibar_loc.id).free_qty
            if float_compare(qty, 0.0, precision_rounding=service.product_id.uom_id.rounding) <= 0:
                out_of_stock_ids.append(service.id)
        want_in_stock = (operator == '=' and bool(value)) or (operator == '!=' and not bool(value))
        if want_in_stock:
            return [('id', 'not in', out_of_stock_ids)]
        return [('id', 'in', out_of_stock_ids)]

    @api.onchange('product_id')
    def _onchange_product_id(self):
        if self.product_id and not self.deduct_minibar_stock:
            self.deduct_minibar_stock = True


class HomestayServiceLine(models.Model):
    _inherit = 'homestay.service.line'

    minibar_picking_id = fields.Many2one(
        'stock.picking', string='Phiếu xuất Minibar', copy=False, readonly=True, ondelete='set null',
    )

    minibar_exception_ids = fields.One2many('homestay.minibar.exception', 'service_line_id', readonly=True)
    minibar_exception_state = fields.Selection(
        [('pending', 'Thiếu tồn'), ('approved', 'Đã duyệt ngoại lệ'), ('settled', 'Đã ghi xuất')],
        string='Trạng thái ngoại lệ Minibar',
        compute='_compute_minibar_exception_state',
    )

    @api.depends('minibar_exception_ids.state')
    def _compute_minibar_exception_state(self):
        for line in self:
            line.minibar_exception_state = line.sudo().minibar_exception_ids.state

    @api.model_create_multi
    def create(self, vals_list):
        if any({'minibar_picking_id', 'minibar_exception_ids'} & vals.keys() for vals in vals_list):
            raise AccessError(_('Liên kết Minibar được tạo từ nghiệp vụ kho.'))
        lines = super().create(vals_list)
        lines._sync_minibar_stock()
        return lines

    def write(self, vals):
        internal = self.env.context.get('_homestay_minibar_link') is _MINIBAR_LINK
        if not internal:
            if {'minibar_picking_id', 'minibar_exception_ids'} & vals.keys():
                raise AccessError(_('Liên kết Minibar được tạo từ nghiệp vụ kho.'))
            if {'booking_id', 'service_id', 'quantity', 'unit_price'} & vals.keys() and self.sudo().minibar_exception_ids.filtered(
                lambda case: case.state != 'pending' or case.stock_request_id
            ):
                raise UserError(_('Dòng Minibar đã được phê duyệt hoặc đã có yêu cầu cấp bù.'))
        result = super().write(vals)
        if not internal:
            self._sync_minibar_stock()
        return result

    def unlink(self):
        exceptions = self.sudo().minibar_exception_ids
        if exceptions.filtered(lambda case: case.state != 'pending' or case.stock_request_id):
            raise UserError(_('Dòng Minibar đã có hồ sơ kho cần được giữ lại.'))
        if exceptions:
            exceptions.with_context(_homestay_minibar_link=_MINIBAR_LINK).unlink()
        pickings = self.mapped('minibar_picking_id').sudo()
        for picking in pickings:
            self.env['stock.picking'].sudo().browse(picking.id)._homestay_reverse_minibar_issue()
        return super().unlink()

    def _minibar_wanted_qty(self):
        self.ensure_one()
        service = self.service_id
        if not (service.deduct_minibar_stock and service.product_id):
            return 0.0
        if self.booking_id.state in ('done', 'cancelled'):
            return 0.0
        return self.quantity

    def _sync_minibar_stock(self):
        for line in self:
            exception = line.sudo().minibar_exception_ids
            if exception.filtered(lambda case: case.state in ('approved', 'settled') or case.stock_request_id):
                continue
            picking = line.minibar_picking_id.sudo()
            wanted = line._minibar_wanted_qty()
            current = sum(picking.move_ids.mapped('product_uom_qty')) if picking else 0.0
            if picking and wanted and float_compare(current, wanted, precision_rounding=1e-6) == 0:
                continue
            if picking:
                picking._homestay_reverse_minibar_issue()
                line.with_context(_homestay_minibar_link=_MINIBAR_LINK).write({'minibar_picking_id': False})
            if wanted > 0:
                try:
                    with self.env.cr.savepoint():
                        picking = line.sudo()._create_minibar_picking(wanted)
                except MinibarShortage:
                    if not exception:
                        self.env['homestay.minibar.exception'].sudo().with_context(
                            _homestay_minibar_link=_MINIBAR_LINK,
                        ).create({'service_line_id': line.id})
                    continue
                line.with_context(_homestay_minibar_link=_MINIBAR_LINK).write({'minibar_picking_id': picking.id})
            if exception:
                exception.sudo().with_context(_homestay_minibar_link=_MINIBAR_LINK).unlink()

    def _create_minibar_picking(self, qty):
        self.ensure_one()
        product = self.service_id.product_id
        company = self.booking_id.company_id
        source = self._minibar_source_location(company)
        if not source:
            raise UserError(_('Chưa có vị trí Minibar trong kho của %s.') % company.name)
        warehouse = self.env['stock.warehouse'].sudo().search([('company_id', '=', company.id)], limit=1)
        StockPicking = self.env['stock.picking'].sudo().with_company(company).with_context(
            _homestay_minibar_link=_MINIBAR_LINK,
        )
        picking = StockPicking.create({
            'picking_type_id': warehouse.out_type_id.id,
            'location_id': source.id,
            'location_dest_id': self.env.ref('stock.stock_location_customers').id,
            'origin': self.booking_id.name,
            'company_id': company.id,
            'homestay_minibar_line_id': self.id,
            'move_ids': [(0, 0, {
                'name': self.name,
                'product_id': product.id,
                'product_uom_qty': qty,
                'product_uom': product.uom_id.id,
                'location_id': source.id,
                'location_dest_id': self.env.ref('stock.stock_location_customers').id,
                'company_id': company.id,
            })],
        })
        picking.action_confirm()
        picking.action_assign()
        available = sum(picking.move_ids.mapped('quantity'))
        if float_compare(available, qty, precision_rounding=product.uom_id.rounding) < 0:
            raise MinibarShortage(_('Không đủ hàng "%s" tại vị trí Minibar để bán.') % product.display_name)
        picking.with_context(skip_backorder=True, picking_ids_not_to_backorder=[picking.id]).button_validate()
        return picking

    def _minibar_source_location(self, company):
        Location = self.env['stock.location'].sudo()
        warehouse = self.env['stock.warehouse'].sudo().search([('company_id', '=', company.id)], limit=1)
        if not warehouse:
            return Location.browse()
        return Location.search([
            ('usage', '=', 'internal'),
            ('id', 'child_of', warehouse.view_location_id.id),
            ('name', 'ilike', 'minibar'),
        ], limit=1)


class HomestayBooking(models.Model):
    _inherit = 'homestay.booking'

    def action_checkout(self):
        pending = self.sudo().service_line_ids.minibar_exception_ids.filtered(lambda case: case.state == 'pending')
        if pending:
            raise UserError(_('Có dòng Minibar thiếu tồn. Cần cấp bù hoặc Quản lý xác nhận ngoại lệ trước khi trả phòng.'))
        return super().action_checkout()


class HomestayMinibarException(models.Model):
    _name = 'homestay.minibar.exception'
    _inherit = 'mail.thread'
    _description = 'Chênh lệch tồn Minibar'
    _rec_name = 'booking_reference'
    _order = 'id desc'

    service_line_id = fields.Many2one('homestay.service.line', required=True, readonly=True, ondelete='cascade', index=True)
    booking_reference = fields.Char(related='service_line_id.booking_id.name', store=True)
    company_id = fields.Many2one(related='service_line_id.booking_id.company_id', store=True, index=True)
    product_id = fields.Many2one(related='service_line_id.service_id.product_id', store=True)
    quantity = fields.Float(related='service_line_id.quantity')
    state = fields.Selection([('pending', 'Chờ xử lý'), ('approved', 'Đã duyệt ngoại lệ'), ('settled', 'Đã ghi xuất')],
                             required=True, default='pending', readonly=True, tracking=True)
    reason = fields.Text(string='Căn cứ khách đã sử dụng')
    approved_by_id = fields.Many2one('res.users', string='Người duyệt', readonly=True)
    stock_request_id = fields.Many2one('homestay.stock.request', string='Yêu cầu cấp bù', readonly=True, ondelete='restrict')
    picking_id = fields.Many2one('stock.picking', string='Phiếu xuất đã ghi nhận', readonly=True, ondelete='restrict')

    _sql_constraints = [
        ('unique_minibar_service_line', 'unique(service_line_id)', 'Dòng dịch vụ đã có hồ sơ chênh lệch.'),
        ('unique_minibar_settled_picking', 'unique(picking_id)', 'Phiếu xuất đã dùng cho hồ sơ khác.'),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.context.get('_homestay_minibar_link') is not _MINIBAR_LINK:
            raise AccessError(_('Hồ sơ chênh lệch được tạo từ dòng dịch vụ Minibar.'))
        return super().create(vals_list)

    def write(self, vals):
        if self.env.context.get('_homestay_minibar_link') is not _MINIBAR_LINK and (
            set(vals) - {'reason'} or self.filtered(lambda case: case.state != 'pending')
        ):
            raise AccessError(_('Dùng thao tác nghiệp vụ để xử lý chênh lệch Minibar.'))
        return super().write(vals)

    def unlink(self):
        if self.env.context.get('_homestay_minibar_link') is not _MINIBAR_LINK:
            raise AccessError(_('Giữ hồ sơ chênh lệch để kiểm toán.'))
        return super().unlink()

    def _lock_case(self):
        self.ensure_one()
        self.check_access('read')
        self.env.cr.execute('UPDATE homestay_minibar_exception SET id = id WHERE id = %s', [self.id])
        self.invalidate_recordset(['state', 'stock_request_id', 'picking_id', 'reason'])

    def action_approve(self):
        if not self.env.user.has_group('homestay_booking.group_homestay_manager'):
            raise AccessError(_('Chỉ Quản lý được xác nhận ngoại lệ Minibar.'))
        self._lock_case()
        if self.state != 'pending' or self.sudo().service_line_id.booking_id.state not in ('checkin', 'checked_in') or not (self.reason or '').strip():
            raise UserError(_('Cần phiếu khách đang lưu trú và lý do xác nhận khách đã sử dụng hàng.'))
        self.sudo().with_context(_homestay_minibar_link=_MINIBAR_LINK).write({
            'state': 'approved', 'approved_by_id': self.env.uid,
        })

    def action_request_supply(self):
        self.env['homestay.booking']._check_reception_or_manager()
        self._lock_case()
        if self.state == 'settled':
            raise UserError(_('Hồ sơ Minibar đã ghi xuất.'))
        linked_request = self.stock_request_id
        if linked_request and linked_request.state not in ('cancelled', 'done', 'partial_done'):
            return linked_request.get_formview_action()
        line = self.sudo().service_line_id
        source = line._minibar_source_location(self.company_id)
        if not source:
            raise UserError(_('Kho chưa cấu hình vị trí Minibar.'))
        warehouse = source.warehouse_id
        if not warehouse:
            raise UserError(_('Vị trí Minibar chưa thuộc cấu trúc kho.'))
        quant = self.env['stock.quant'].sudo()
        available_minibar = quant._get_available_quantity(self.product_id, source)
        shortage = self.quantity - available_minibar
        if float_compare(shortage, 0, precision_rounding=self.product_id.uom_id.rounding) <= 0:
            raise UserError(_('Minibar đã đủ. Hãy nhờ Thủ kho ghi xuất cho hồ sơ.'))
        available_main = quant._get_available_quantity(self.product_id, warehouse.lot_stock_id)
        if float_compare(available_main, 0, precision_rounding=self.product_id.uom_id.rounding) <= 0:
            raise UserError(_('Kho chính cũng hết hàng. Hãy xử lý yêu cầu mua trước.'))
        request = self.env['homestay.stock.request'].create({
            'company_id': self.company_id.id, 'department': 'reception', 'issue_type': 'minibar',
            'warehouse_id': warehouse.id, 'source_location_id': warehouse.lot_stock_id.id,
            'dest_location_id': source.id,
            'line_ids': [fields.Command.create({'product_id': self.product_id.id,
                                               'qty_requested': min(shortage, available_main)})],
        })
        request.action_submit()
        self.sudo().with_context(_homestay_minibar_link=_MINIBAR_LINK).write({'stock_request_id': request.id})
        return request.get_formview_action()

    def action_settle(self):
        self.env['homestay.stock.request']._check_warehouse_or_manager()
        self._lock_case()
        if self.state == 'settled':
            return True
        line = self.sudo().service_line_id
        if line.booking_id.state == 'cancelled':
            raise UserError(_('Phiếu thuê đã hủy. Cần đối chiếu thủ công hồ sơ Minibar.'))
        picking = line.minibar_picking_id or line._create_minibar_picking(self.quantity)
        self.sudo().with_context(_homestay_minibar_link=_MINIBAR_LINK).write({
            'state': 'settled', 'picking_id': picking.id,
        })
        self.sudo().message_post(body=_('Đã ghi xuất Minibar theo phiếu %s.') % picking.name)
        return True


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    homestay_minibar_line_id = fields.Many2one(
        'homestay.service.line', string='Dòng dịch vụ Minibar', copy=False, readonly=True, ondelete='set null',
    )

    def _homestay_reverse_minibar_issue(self):
        self.ensure_one()
        if self.state != 'done':
            return self.env['stock.picking'].sudo().browse()
        picking = self.sudo()
        company = picking.company_id
        reverse = self.env['stock.picking'].sudo().with_company(company).create({
            'picking_type_id': picking.picking_type_id.id,
            'location_id': picking.location_dest_id.id,
            'location_dest_id': picking.location_id.id,
            'origin': _('Hoàn trả: %s') % picking.origin,
            'company_id': company.id,
            'move_ids': [(0, 0, {
                'name': _('Hoàn trả Minibar'),
                'product_id': move.product_id.id,
                'product_uom_qty': move.quantity,
                'product_uom': move.product_uom.id,
                'location_id': picking.location_dest_id.id,
                'location_dest_id': picking.location_id.id,
                'company_id': company.id,
            }) for move in picking.move_ids],
        })
        reverse.action_confirm()
        reverse.action_assign()
        reverse.with_context(skip_backorder=True, picking_ids_not_to_backorder=[reverse.id]).button_validate()
        return reverse
