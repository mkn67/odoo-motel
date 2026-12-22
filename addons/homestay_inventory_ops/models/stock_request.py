from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import float_compare


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    homestay_stock_request_id = fields.Many2one(
        'homestay.stock.request',
        string='Yêu cầu xuất kho nhà nghỉ',
        copy=False,
        ondelete='set null',
        index=True,
    )

    def _create_backorder_picking(self):
        backorder = super()._create_backorder_picking()
        if self.homestay_stock_request_id:
            backorder.homestay_stock_request_id = self.homestay_stock_request_id
        return backorder

    def _action_done(self):
        requests = self.homestay_stock_request_id
        requests._lock_for_update()
        result = super()._action_done()
        requests._refresh_after_transfer()
        return result

    def action_cancel(self):
        requests = self.homestay_stock_request_id
        requests._lock_for_update()
        result = super().action_cancel()
        requests._refresh_after_transfer()
        return result


class HomestayStockRequest(models.Model):
    _name = 'homestay.stock.request'
    _description = 'Phiếu yêu cầu xuất kho nhà nghỉ'
    _order = 'request_date desc, id desc'
    _check_company_auto = True

    name = fields.Char(
        string='Mã yêu cầu xuất',
        required=True,
        copy=False,
        readonly=True,
        default='New',
        index=True,
    )
    requester_id = fields.Many2one(
        'res.users',
        string='Người yêu cầu',
        required=True,
        default=lambda self: self.env.user,
        readonly=True,
    )
    request_date = fields.Date(
        string='Ngày yêu cầu',
        required=True,
        default=fields.Date.context_today,
    )
    department = fields.Selection(
        [
            ('housekeeping', 'Buồng phòng'),
            ('reception', 'Lễ tân'),
            ('maintenance', 'Kỹ thuật'),
            ('other', 'Bộ phận khác'),
        ],
        string='Bộ phận yêu cầu',
        required=True,
        default='housekeeping',
    )
    issue_type = fields.Selection(
        [
            ('consumption', 'Xuất tiêu hao / vận hành'),
            ('minibar', 'Điều chuyển bổ sung Minibar'),
        ],
        string='Loại xuất kho',
        required=True,
        default='consumption',
    )
    room_id = fields.Many2one(
        'homestay.room',
        string='Phòng liên quan',
        check_company=True,
    )
    complaint_id = fields.Many2one('homestay.complaint', string='Phiếu khiếu nại', check_company=True, index=True, ondelete='restrict')
    housekeeping_id = fields.Many2one('homestay.housekeeping', string='Công việc dọn phòng', check_company=True, index=True, ondelete='restrict')
    booking_id = fields.Many2one('homestay.booking', string='Phiếu thuê', check_company=True, index=True, ondelete='restrict')
    warehouse_id = fields.Many2one(
        'stock.warehouse',
        string='Kho xuất',
        required=True,
        default=lambda self: self._default_warehouse_id(),
        check_company=True,
    )
    source_location_id = fields.Many2one(
        'stock.location',
        string='Vị trí xuất',
        required=True,
        domain="[('usage', '=', 'internal'), '|', ('company_id', '=', False), ('company_id', '=', company_id)]",
        check_company=True,
    )
    dest_location_id = fields.Many2one(
        'stock.location',
        string='Vị trí nhận / tiêu hao',
        required=True,
        domain="[('usage', 'in', ('internal', 'inventory', 'production', 'customer')), '|', ('company_id', '=', False), ('company_id', '=', company_id)]",
        check_company=True,
    )
    reason = fields.Text(string='Ghi chú / Mục đích sử dụng')
    cancel_reason = fields.Text(string='Lý do hủy')
    state = fields.Selection(
        [
            ('draft', 'Nháp'),
            ('checked', 'Đủ hàng - Chờ xuất'),
            ('shortage', 'Thiếu hàng - Chờ xử lý'),
            ('partial', 'Xử lý xuất một phần'),
            ('waiting_stock', 'Chờ nhập hàng'),
            ('waiting_transfer', 'Chờ xác nhận xuất kho'),
            ('done', 'Đã xuất đủ'),
            ('cancelled', 'Đã hủy'),
        ],
        string='Trạng thái',
        required=True,
        default='draft',
        copy=False,
        index=True,
    )
    line_ids = fields.One2many(
        'homestay.stock.request.line',
        'request_id',
        string='Chi tiết hàng cần xuất',
    )
    picking_ids = fields.One2many(
        'stock.picking',
        'homestay_stock_request_id',
        string='Phiếu xuất / điều chuyển kho',
    )
    picking_count = fields.Integer(
        string='Số phiếu kho',
        compute='_compute_related_counts',
    )
    purchase_request_ids = fields.One2many(
        'homestay.purchase.request',
        'stock_request_id',
        string='Yêu cầu mua hàng liên quan',
    )
    purchase_request_count = fields.Integer(
        string='Số YCMH',
        compute='_compute_related_counts',
    )
    has_shortage = fields.Boolean(
        string='Có dòng thiếu hàng',
        compute='_compute_shortage_flags',
    )
    has_issuable_qty = fields.Boolean(
        string='Có thể xuất một phần',
        compute='_compute_shortage_flags',
    )
    company_id = fields.Many2one(
        'res.company',
        string='Công ty',
        required=True,
        default=lambda self: self.env.company,
    )

    @api.model
    def _default_warehouse_id(self):
        return self.env['stock.warehouse'].search(
            [('company_id', '=', self.env.company.id)],
            order='id asc',
            limit=1,
        )

    @api.model
    def _find_dest_location(self, warehouse, issue_type, company):
        Location = self.env['stock.location'].sudo()
        if issue_type == 'minibar' and warehouse:
            minibar = Location.search([
                ('usage', '=', 'internal'),
                ('company_id', '=', company.id),
                ('id', 'child_of', warehouse.view_location_id.id),
                ('name', 'ilike', 'minibar'),
            ], limit=1)
            return minibar
        consumption_loc = Location.search([
            ('usage', '=', 'inventory'),
            ('scrap_location', '=', False),
            '|', ('company_id', '=', company.id), ('company_id', '=', False),
        ], order='company_id asc, id asc', limit=1)
        if not consumption_loc:
            consumption_loc = Location.search([
                ('usage', 'in', ('inventory', 'production')),
                '|', ('company_id', '=', company.id), ('company_id', '=', False),
            ], order='company_id asc, id asc', limit=1)
        return consumption_loc

    @api.model
    def default_get(self, fields_list):
        vals = super().default_get(fields_list)
        company = self.env['res.company'].browse(vals.get('company_id') or self.env.context.get('default_company_id')) or self.env.company
        warehouse = self.env['stock.warehouse'].browse(vals.get('warehouse_id')) or self.with_company(company)._default_warehouse_id()
        if warehouse and not vals.get('warehouse_id'):
            vals['warehouse_id'] = warehouse.id
        if warehouse and not vals.get('source_location_id'):
            vals['source_location_id'] = warehouse.lot_stock_id.id
        if not vals.get('dest_location_id'):
            issue_type = vals.get('issue_type', 'consumption')
            dest = self._find_dest_location(warehouse, issue_type, company)
            if dest:
                vals['dest_location_id'] = dest.id
        return vals

    @api.onchange('warehouse_id', 'issue_type')
    def _onchange_warehouse_or_issue_type(self):
        for req in self:
            if req.warehouse_id:
                req.source_location_id = req.warehouse_id.lot_stock_id
            dest = self._find_dest_location(req.warehouse_id, req.issue_type, req.company_id or self.env.company)
            req.dest_location_id = dest

    @api.depends('line_ids.qty_shortage', 'line_ids.qty_available', 'line_ids.qty_remaining')
    def _compute_shortage_flags(self):
        for req in self:
            req.has_shortage = any(line.qty_shortage > 0 for line in req.line_ids)
            req.has_issuable_qty = any(
                min(line.qty_remaining, line.qty_available) > 0 for line in req.line_ids
            )

    def _compute_related_counts(self):
        for req in self:
            req.picking_count = len(req.picking_ids)
            req.purchase_request_count = len(req.purchase_request_ids)

    @api.model_create_multi
    def create(self, vals_list):
        seq = self.env['ir.sequence']
        values = []
        for incoming in vals_list:
            vals = dict(incoming)
            if vals.get('state', 'draft') != 'draft':
                raise ValidationError(_('Yêu cầu xuất kho mới phải ở trạng thái Nháp.'))
            vals.update(state='draft', requester_id=self.env.uid)
            if vals.get('name', 'New') == 'New':
                vals['name'] = seq.next_by_code('homestay.stock.request') or 'New'
            values.append(vals)
        requests = super().create(values)
        requests._check_operation_source()
        return requests

    @api.constrains('complaint_id', 'housekeeping_id', 'booking_id', 'room_id')
    def _check_operation_source(self):
        for request in self:
            if request.complaint_id and request.housekeeping_id:
                raise ValidationError(_('Chỉ chọn một chứng từ nguồn cho yêu cầu xuất kho.'))
            source = request.complaint_id or request.housekeeping_id
            if source:
                source.check_access('read')
                if source.room_id != request.room_id:
                    raise ValidationError(_('Phòng phải khớp với chứng từ nguồn.'))
                if request.booking_id and source.sudo().booking_id != request.booking_id:
                    raise ValidationError(_('Phiếu thuê phải khớp với chứng từ nguồn.'))
            if request.booking_id:
                if not source:
                    request.booking_id.check_access('read')
                if request.booking_id.sudo().room_id != request.room_id:
                    raise ValidationError(_('Phòng phải khớp với phiếu thuê.'))
            if (
                self.env.user.has_group('homestay_booking.group_homestay_maintenance')
                and not self.env.user.has_group('homestay_booking.group_homestay_manager')
                and request.requester_id == self.env.user
                and not request.complaint_id
            ):
                raise AccessError(_('Kỹ thuật lập yêu cầu vật tư từ phiếu khiếu nại được giao.'))

    def _lock_for_update(self):
        if self.ids:
            self.env.cr.execute(
                'SELECT id FROM homestay_stock_request WHERE id IN %s ORDER BY id FOR NO KEY UPDATE',
                [tuple(self.ids)],
            )
            self.env.cr.execute('UPDATE homestay_stock_request SET id = id WHERE id IN %s', [tuple(self.ids)])
            self.invalidate_recordset(['state'])

    def _start_change(self):
        self.check_access('write')
        self._lock_for_update()

    def write(self, vals):
        self._start_change()
        if {'state', 'requester_id', 'name'} & vals.keys():
            raise AccessError(_('Hãy dùng nút nghiệp vụ để thay đổi yêu cầu xuất kho.'))
        if (set(vals) - {'cancel_reason'}) and any(req.state != 'draft' for req in self):
            raise UserError(_('Chỉ sửa nội dung yêu cầu xuất kho khi phiếu còn nháp.'))
        return super().write(vals)

    def unlink(self):
        self.check_access('unlink')
        self._lock_for_update()
        if any(req.state != 'draft' or req.picking_ids for req in self):
            raise UserError(_('Chỉ xóa được yêu cầu xuất kho nháp chưa có chứng từ.'))
        return super().unlink()

    def _set_state(self, state):
        return super().write({'state': state})

    def _check_draft_lines(self):
        self._start_change()
        if any(req.state != 'draft' for req in self):
            raise UserError(_('Chỉ sửa dòng vật tư khi yêu cầu xuất kho còn nháp.'))

    def _check_warehouse_or_manager(self):
        if not (
            self.env.user.has_group('homestay_booking.group_homestay_warehouse_keeper')
            or self.env.user.has_group('homestay_booking.group_homestay_manager')
        ):
            raise AccessError(_('Chỉ Thủ kho hoặc Quản lý mới được xử lý xuất kho.'))

    def _validate_quotas(self):
        for req in self:
            if not req.line_ids:
                raise UserError(_('Phiếu yêu cầu xuất kho phải có ít nhất một dòng hàng hóa.'))
            if len(req.line_ids.product_id) != len(req.line_ids):
                raise ValidationError(_('Hãy gộp các dòng trùng sản phẩm trên phiếu yêu cầu xuất kho.'))
            for line in req.line_ids:
                if line.max_quota > 0 and line.qty_requested > line.max_quota:
                    raise ValidationError(
                        _('Sản phẩm "%s" yêu cầu %.2f vượt quá định mức cho phép (%.2f).')
                        % (line.product_id.display_name, line.qty_requested, line.max_quota)
                    )

    def _refresh_availability_and_state(self):
        for req in self:
            req.line_ids.invalidate_recordset(['qty_shortage', 'qty_remaining', 'qty_actual', 'qty_issued'])
            if all(float_compare(line.qty_actual, line.qty_requested, precision_rounding=line.uom_id.rounding) >= 0 for line in req.line_ids):
                req._set_state('done')
            elif not any(line.qty_remaining > 0 for line in req.line_ids):
                req._set_state('waiting_transfer')
            else:
                req._set_state('shortage' if any(line.qty_shortage > 0 for line in req.line_ids) else 'checked')

    def _refresh_after_transfer(self):
        self.sudo().filtered(lambda req: req.state not in ('draft', 'cancelled', 'waiting_stock'))._refresh_availability_and_state()

    def action_check_availability(self):
        self._check_warehouse_or_manager()
        self._start_change()
        self._validate_quotas()
        for req in self:
            if req.state not in ('draft', 'shortage', 'waiting_stock', 'partial', 'waiting_transfer', 'done'):
                raise UserError(_('Không thể kiểm tra tồn ở trạng thái hiện tại.'))
            req._refresh_availability_and_state()
        return True

    def action_submit(self):
        self._start_change()
        self._validate_quotas()
        for req in self:
            if req.state != 'draft':
                raise UserError(_('Chỉ phiếu Nháp mới được gửi kiểm tra xuất kho.'))
            req._refresh_availability_and_state()
        return True

    def _create_picking(self, line_qty_pairs):
        self.ensure_one()
        if not line_qty_pairs:
            raise UserError(_('Không có hàng hóa khả dụng để tạo phiếu xuất kho.'))
        if self.source_location_id == self.dest_location_id:
            raise UserError(_('Vị trí xuất và vị trí nhận không được trùng nhau. Hãy tạo vị trí Minibar hoặc chọn vị trí đích khác.'))
        picking_type = self.warehouse_id.int_type_id or self.warehouse_id.out_type_id
        if not picking_type:
            raise UserError(_('Kho %s chưa cấu hình loại điều chuyển nội bộ / xuất kho.') % self.warehouse_id.display_name)
        moves_vals = []
        for line, qty in line_qty_pairs:
            moves_vals.append((0, 0, {
                'name': line.product_id.display_name,
                'product_id': line.product_id.id,
                'product_uom_qty': qty,
                'product_uom': line.uom_id.id,
                'location_id': self.source_location_id.id,
                'location_dest_id': self.dest_location_id.id,
                'company_id': self.company_id.id,
            }))
        picking = self.env['stock.picking'].with_company(self.company_id).create({
            'picking_type_id': picking_type.id,
            'location_id': self.source_location_id.id,
            'location_dest_id': self.dest_location_id.id,
            'origin': self.name,
            'company_id': self.company_id.id,
            'homestay_stock_request_id': self.id,
            'move_ids': moves_vals,
        })
        picking.action_confirm()
        picking.action_assign()
        return picking

    def action_issue_full(self):
        self.ensure_one()
        self._check_warehouse_or_manager()
        self._start_change()
        self._validate_quotas()
        for req in self:
            if req.state != 'checked':
                raise UserError(_('Chỉ xuất đủ khi phiếu đã kiểm tra đủ tồn kho.'))
            pairs = []
            for line in req.line_ids:
                if line.qty_remaining <= 0:
                    continue
                if line.qty_available < line.qty_remaining:
                    raise UserError(_('Tồn kho khả dụng đã thay đổi, không còn đủ để xuất. Hãy kiểm tra lại tồn kho.'))
                pairs.append((line, line.qty_remaining))
            req._create_picking(pairs)
            req._refresh_availability_and_state()
        return self.action_view_pickings()

    def action_issue_partial(self):
        """Nhánh 1 (BPMN 3.7): Xuất một phần số lượng hiện có."""
        self.ensure_one()
        self._check_warehouse_or_manager()
        self._start_change()
        self._validate_quotas()
        for req in self:
            if req.state != 'shortage':
                raise UserError(_('Chỉ xử lý xuất một phần khi phiếu đang ở trạng thái Thiếu hàng.'))
            pairs = []
            for line in req.line_ids:
                qty = min(line.qty_remaining, line.qty_available)
                if qty > 0:
                    pairs.append((line, qty))
            if not pairs:
                raise UserError(_('Không có sản phẩm nào còn tồn khả dụng > 0 để xuất một phần. Hãy chọn Chờ nhập hàng hoặc Hủy.'))
            req._create_picking(pairs)
            req.line_ids.invalidate_recordset(['qty_remaining', 'qty_actual', 'qty_issued'])
            req._set_state('partial' if any(line.qty_remaining > 0 for line in req.line_ids) else 'waiting_transfer')
        return self.action_view_pickings()

    def action_wait_purchase(self):
        """Nhánh 2 (BPMN 3.7): Tạo yêu cầu mua hàng cho phần thiếu và chuyển sang Chờ nhập hàng."""
        self.ensure_one()
        self._check_warehouse_or_manager()
        self._start_change()
        for req in self:
            if req.state not in ('shortage', 'partial'):
                raise UserError(_('Chỉ tạo yêu cầu mua hàng khi phiếu đang thiếu hàng hoặc đã xuất một phần.'))
            existing = req.purchase_request_ids.filtered(lambda item: item._has_open_supply())
            if existing:
                req._set_state('waiting_stock')
                return req.action_view_purchase_requests()
            req_lines = []
            for line in req.line_ids:
                shortage = line.qty_shortage
                if shortage > 0:
                    seller = line.product_id.seller_ids[:1]
                    purchase_uom = line.product_id.uom_po_id
                    quantity = line.uom_id._compute_quantity(shortage, purchase_uom, rounding_method='UP')
                    price = line.uom_id._compute_price(line.product_id.with_company(req.company_id).standard_price, purchase_uom)
                    if seller:
                        price = seller.currency_id._convert(seller.price, req.company_id.currency_id, req.company_id)
                    req_lines.append((0, 0, {
                        'product_id': line.product_id.id,
                        'qty_requested': quantity,
                        'vendor_id': seller.partner_id.id if seller else False,
                        'estimated_unit_price': price,
                    }))
            if not req_lines:
                raise UserError(_('Không còn sản phẩm nào thiếu để lập yêu cầu mua hàng.'))
            pr = self.env['homestay.purchase.request'].with_company(req.company_id).create({
                'warehouse_id': req.warehouse_id.id,
                'company_id': req.company_id.id,
                'stock_request_id': req.id,
                'reason': _('Bổ sung tồn kho từ yêu cầu xuất %s') % req.name,
                'line_ids': req_lines,
            })
            pr.action_submit_warehouse()
            req._set_state('waiting_stock')
        return {
            'name': _('Phiếu yêu cầu mua hàng'),
            'type': 'ir.actions.act_window',
            'res_model': 'homestay.purchase.request',
            'res_id': pr.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_cancel(self):
        """Nhánh 3 (BPMN 3.7): Hủy yêu cầu xuất kho."""
        self._start_change()
        for req in self:
            if req.requester_id != self.env.user:
                req._check_warehouse_or_manager()
            if req.state in ('done', 'cancelled'):
                raise UserError(_('Không thể hủy phiếu đã tạo xuất kho xong hoặc đã hủy.'))
            if req.state == 'shortage' and not req.cancel_reason:
                raise UserError(_('Vui lòng nhập lý do hủy khi từ chối/hủy yêu cầu thiếu hàng.'))
            if req.picking_ids.sudo().filtered(lambda picking: picking.state not in ('done', 'cancel')):
                raise UserError(_('Hãy hủy phiếu xuất còn mở trước khi hủy yêu cầu.'))
            req._set_state('cancelled')
        return True

    def action_view_pickings(self):
        self.ensure_one()
        self.check_access('read')
        self.env['stock.picking'].check_access('read')
        action = {
            'name': _('Phiếu xuất / điều chuyển kho'),
            'type': 'ir.actions.act_window',
            'res_model': 'stock.picking',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.picking_ids.ids)],
        }
        if len(self.picking_ids) == 1:
            action['view_mode'] = 'form'
            action['res_id'] = self.picking_ids.id
        return action

    def action_view_purchase_requests(self):
        self.ensure_one()
        self.check_access('read')
        self.env['homestay.purchase.request'].check_access('read')
        action = {
            'name': _('Yêu cầu mua hàng'),
            'type': 'ir.actions.act_window',
            'res_model': 'homestay.purchase.request',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.purchase_request_ids.ids)],
        }
        if len(self.purchase_request_ids) == 1:
            action['view_mode'] = 'form'
            action['res_id'] = self.purchase_request_ids.id
        return action


class HomestayStockRequestLine(models.Model):
    _name = 'homestay.stock.request.line'
    _description = 'Chi tiết yêu cầu xuất kho nhà nghỉ'
    _order = 'id'
    _check_company_auto = True

    request_id = fields.Many2one(
        'homestay.stock.request',
        string='Phiếu yêu cầu xuất',
        required=True,
        ondelete='cascade',
        index=True,
    )
    company_id = fields.Many2one(
        'res.company',
        related='request_id.company_id',
        store=True,
        readonly=True,
    )
    product_id = fields.Many2one(
        'product.product',
        string='Sản phẩm / Vật tư',
        required=True,
        domain="[('is_storable', '=', True), '|', ('company_id', '=', False), ('company_id', '=', company_id)]",
        check_company=True,
    )
    uom_id = fields.Many2one(
        'uom.uom',
        string='Đơn vị tính',
        related='product_id.uom_id',
        readonly=True,
    )
    max_quota = fields.Float(string='Định mức tối đa', default=0.0)
    qty_requested = fields.Float(string='SL yêu cầu', required=True, default=1.0)
    qty_issued = fields.Float(string='SL đã lập phiếu xuất', compute='_compute_move_quantities', compute_sudo=True)
    qty_actual = fields.Float(string='SL đã xuất thực tế', compute='_compute_move_quantities', compute_sudo=True)
    qty_remaining = fields.Float(
        string='SL còn cần xuất',
        compute='_compute_availability',
    )
    qty_available = fields.Float(
        string='Tồn khả dụng',
        compute='_compute_availability',
    )
    qty_shortage = fields.Float(
        string='Thiếu hụt',
        compute='_compute_availability',
    )
    note = fields.Char(string='Ghi chú')

    @api.depends(
        'request_id.picking_ids.move_ids.state', 'request_id.picking_ids.move_ids.quantity',
        'request_id.picking_ids.move_ids.product_uom_qty', 'request_id.picking_ids.move_ids.product_uom',
        'request_id.picking_ids.move_ids.product_id', 'request_id.line_ids.qty_requested', 'product_id',
    )
    def _compute_move_quantities(self):
        for line in self:
            actual = committed = 0.0
            moves = line.request_id.picking_ids.move_ids.filtered(
                lambda move: move.product_id == line.product_id and move.state != 'cancel'
            )
            for move in moves:
                if move.state == 'done':
                    actual += move.product_uom._compute_quantity(move.quantity, line.uom_id, round=False)
                else:
                    committed += move.product_uom._compute_quantity(move.product_uom_qty, line.uom_id, round=False)
            # Older requests could contain the same product on several lines.
            # Allocate its moves in line order so the completed quantity is counted once.
            prior_demand = sum(other.qty_requested for other in line.request_id.line_ids if (
                other.product_id == line.product_id and other._origin.id and line._origin.id
                and other._origin.id < line._origin.id
            ))
            line.qty_actual = min(line.qty_requested, max(0.0, actual - prior_demand))
            line.qty_issued = min(line.qty_requested, max(0.0, actual + committed - prior_demand))

    @api.model_create_multi
    def create(self, vals_list):
        requests = self.env['homestay.stock.request'].browse([vals['request_id'] for vals in vals_list if vals.get('request_id')])
        requests._check_draft_lines()
        return super().create(vals_list)

    def write(self, vals):
        (self.request_id | self.env['homestay.stock.request'].browse(vals.get('request_id')))._check_draft_lines()
        return super().write(vals)

    def unlink(self):
        self.request_id._check_draft_lines()
        return super().unlink()

    @api.depends(
        'product_id',
        'qty_requested',
        'qty_issued',
        'request_id.source_location_id',
        'request_id.company_id',
    )
    def _compute_availability(self):
        for line in self:
            remaining = max(0.0, line.qty_requested - line.qty_issued)
            line.qty_remaining = remaining
            if line.product_id and line.request_id.source_location_id:
                loc = line.request_id.source_location_id
                avail = max(
                    0.0,
                    line.product_id.sudo().with_company(line.company_id).with_context(location=loc.id).free_qty,
                )
            else:
                avail = 0.0
            line.qty_available = avail
            line.qty_shortage = max(0.0, remaining - avail)

    @api.constrains('qty_requested', 'max_quota')
    def _check_quantities(self):
        for line in self:
            if line.qty_requested <= 0:
                raise ValidationError(_('Số lượng yêu cầu xuất phải lớn hơn 0.'))
            if line.max_quota < 0:
                raise ValidationError(_('Định mức tối đa không được âm.'))
