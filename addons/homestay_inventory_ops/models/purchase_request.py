from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import float_compare


_CREATE_RFQ = object()
_REPLENISH = object()
_REORDER = object()


class ProductProduct(models.Model):
    _inherit = 'product.product'

    def _homestay_select_supplier(self, company, quantity, date, uom, preferred=None):
        self.ensure_one()
        product = self.with_company(company)
        sellers = product._get_filtered_sellers(quantity=quantity, date=date, uom_id=uom).filtered(
            lambda seller: seller.partner_id.active
            and (not seller.partner_id.company_id or seller.partner_id.company_id == company)
        )
        return preferred if preferred and preferred in sellers else sellers[:1]

    def _homestay_supplier_price(self, seller, company, date, uom):
        price = seller.product_uom._compute_price(seller.price, uom)
        return seller.currency_id._convert(price, company.currency_id, company, date)


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    homestay_purchase_request_id = fields.Many2one(
        'homestay.purchase.request',
        string='Yêu cầu mua hàng nhà nghỉ',
        copy=False,
        ondelete='set null',
        index=True,
        check_company=True,
    )
    homestay_controlled = fields.Boolean(copy=False, readonly=True)
    homestay_supplier_contact = fields.Text(string='Trao đổi với nhà cung cấp', copy=False)
    homestay_supplier_contact_at = fields.Datetime(string='Đã ghi nhận lúc', readonly=True, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            request = self.env['homestay.purchase.request'].browse(
                vals.get('homestay_purchase_request_id') or self.env.context.get('default_homestay_purchase_request_id')
            )
            if request:
                request.check_access('read')
                request._check_manager()
                request._start_change()
                if request.state != 'approved' or self.env.context.get('_homestay_create_rfq') is not _CREATE_RFQ:
                    raise UserError(_('Chỉ lập RFQ từ yêu cầu mua đã được duyệt.'))
                vals.update(homestay_purchase_request_id=request.id, homestay_controlled=True, state='draft')
            else:
                vals['homestay_controlled'] = False
        return super().create(vals_list)

    def write(self, vals):
        if {'homestay_purchase_request_id', 'homestay_controlled', 'homestay_supplier_contact_at'} & vals.keys():
            raise AccessError(_('Liên kết yêu cầu mua và lịch sử liên hệ do quy trình quản lý.'))
        if vals.get('state') in ('purchase', 'done'):
            self._homestay_check_po_approval()
        return super().write(vals)

    def _homestay_check_po_approval(self):
        for order in self.filtered('homestay_controlled'):
            request = order.homestay_purchase_request_id
            request._check_manager()
            request._start_change()
            if request.state != 'po_created':
                raise UserError(_('Hãy tạo RFQ từ nút trên yêu cầu mua đã duyệt.'))
            approved = defaultdict(float)
            ordered = defaultdict(float)
            for line in request.line_ids:
                approved[line.product_id] += line.uom_id._compute_quantity(line.qty_approved, line.product_id.uom_id)
            for line in request.purchase_order_ids.filtered(lambda po: po.state != 'cancel').order_line.filtered('product_id'):
                ordered[line.product_id] += line.product_uom._compute_quantity(line.product_qty, line.product_id.uom_id)
            if any(float_compare(qty, approved[product], precision_rounding=product.uom_id.rounding) > 0
                   for product, qty in ordered.items()):
                raise UserError(_('Tổng hàng trên các PO không được vượt số lượng đã duyệt trên yêu cầu mua.'))

    def button_confirm(self):
        self._homestay_check_po_approval()
        return super().button_confirm()

    def action_homestay_record_supplier_contact(self):
        self.check_access('write')
        for order in self:
            order.homestay_purchase_request_id._check_manager()
            if not order.homestay_controlled or order.state not in ('purchase', 'done') or not order.homestay_supplier_contact:
                raise UserError(_('Cần xác nhận PO và nhập nội dung trao đổi thực tế với nhà cung cấp.'))
            super(PurchaseOrder, order).write({'homestay_supplier_contact_at': fields.Datetime.now()})
            order.sudo().with_context(mail_notify_force_send=False).message_post(body=_('Ghi nhận liên hệ thủ công: %s') % order.homestay_supplier_contact)
        return True


class HomestayPurchaseRequest(models.Model):
    _name = 'homestay.purchase.request'
    _inherit = ['mail.thread']
    _description = 'Phiếu yêu cầu mua hàng nhà nghỉ'
    _order = 'request_date desc, id desc'
    _check_company_auto = True

    name = fields.Char(
        string='Mã yêu cầu',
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
    needed_date = fields.Date(string='Ngày cần hàng')
    warehouse_id = fields.Many2one(
        'stock.warehouse',
        string='Kho nhận',
        required=True,
        default=lambda self: self._default_warehouse_id(),
        check_company=True,
    )
    reason = fields.Text(string='Lý do đề xuất')
    reject_reason = fields.Text(string='Lý do từ chối / hủy')
    review_reason = fields.Text(string='Nội dung cần sửa', tracking=True)
    approved_by_id = fields.Many2one('res.users', string='Người duyệt', readonly=True, copy=False)
    approved_at = fields.Datetime(string='Thời điểm duyệt', readonly=True, copy=False)
    state = fields.Selection(
        [
            ('draft', 'Nháp'),
            ('correction', 'Yêu cầu chỉnh sửa'),
            ('warehouse_check', 'Thủ kho kiểm tra'),
            ('to_approve', 'Chờ quản lý duyệt'),
            ('approved', 'Đã duyệt'),
            ('po_created', 'Đã tạo yêu cầu báo giá'),
            ('rejected', 'Từ chối'),
            ('cancelled', 'Đã hủy'),
        ],
        string='Trạng thái',
        required=True,
        default='draft',
        copy=False,
        index=True,
        tracking=True,
    )
    line_ids = fields.One2many(
        'homestay.purchase.request.line',
        'request_id',
        string='Chi tiết hàng cần mua',
    )
    purchase_order_ids = fields.One2many(
        'purchase.order',
        'homestay_purchase_request_id',
        string='Đơn mua hàng (PO)',
    )
    purchase_count = fields.Integer(
        string='Số PO',
        compute='_compute_order_counts',
    )
    picking_count = fields.Integer(
        string='Số phiếu nhập',
        compute='_compute_order_counts',
    )
    stock_request_id = fields.Many2one(
        'homestay.stock.request',
        string='Từ yêu cầu xuất kho',
        copy=False,
        ondelete='set null',
        check_company=True,
    )
    orderpoint_id = fields.Many2one(
        'stock.warehouse.orderpoint', string='Quy tắc bổ sung tồn', readonly=True,
        copy=False, ondelete='set null', index=True, check_company=True,
    )
    company_id = fields.Many2one(
        'res.company',
        string='Công ty',
        required=True,
        default=lambda self: self.env.company,
    )
    currency_id = fields.Many2one(
        'res.currency',
        related='company_id.currency_id',
        store=True,
        readonly=True,
    )
    estimated_total = fields.Monetary(
        string='Tổng dự kiến',
        compute='_compute_estimated_total',
        store=True,
        currency_field='currency_id',
    )

    @api.model
    def _default_warehouse_id(self):
        return self.env['stock.warehouse'].search(
            [('company_id', '=', self.env.company.id)],
            order='id asc',
            limit=1,
        )

    @api.depends('line_ids.estimated_subtotal')
    def _compute_estimated_total(self):
        for req in self:
            req.estimated_total = sum(req.line_ids.mapped('estimated_subtotal'))

    def _compute_order_counts(self):
        for req in self:
            pos = req.sudo().purchase_order_ids
            req.purchase_count = len(pos)
            req.picking_count = len(pos.mapped('picking_ids'))

    @api.model_create_multi
    def create(self, vals_list):
        seq = self.env['ir.sequence']
        values = []
        for incoming in vals_list:
            vals = dict(incoming)
            if (vals.get('stock_request_id') or self.env.context.get('default_stock_request_id')) and (
                self.env.context.get('_homestay_replenish') is not _REPLENISH
            ):
                raise AccessError(_('Yêu cầu mua bù được lập từ phiếu xuất đã chọn Chờ nhập hàng.'))
            if (vals.get('orderpoint_id') or self.env.context.get('default_orderpoint_id')) and (
                self.env.context.get('_homestay_orderpoint') is not _REORDER
            ):
                raise AccessError(_('Đề nghị mua theo tồn tối thiểu được lập từ màn hình Bổ sung tồn.'))
            if vals.get('state', 'draft') != 'draft':
                raise ValidationError(_('Yêu cầu mua mới phải ở trạng thái Nháp.'))
            vals.update(state='draft', requester_id=self.env.uid, approved_by_id=False, approved_at=False)
            if vals.get('name', 'New') == 'New':
                vals['name'] = seq.next_by_code('homestay.purchase.request') or 'New'
            values.append(vals)
        return super().create(values)

    def _start_change(self):
        self.check_access('write')
        if self.ids:
            self.env.cr.execute(
                'SELECT id FROM homestay_purchase_request WHERE id IN %s ORDER BY id FOR NO KEY UPDATE',
                [tuple(self.ids)],
            )
            self.env.cr.execute('UPDATE homestay_purchase_request SET id = id WHERE id IN %s', [tuple(self.ids)])
            self.invalidate_recordset(['state'])

    def _set_state(self, state):
        return super().write({'state': state})

    def _check_draft_lines(self):
        self._start_change()
        if any(req.state not in ('draft', 'correction') for req in self):
            raise UserError(_('Chỉ thêm, xóa hoặc đổi mặt hàng khi yêu cầu mua còn nháp.'))
        if any(req.state == 'correction' and req.requester_id != self.env.user for req in self):
            raise AccessError(_('Chỉ người lập phiếu được chỉnh sửa yêu cầu bị trả lại.'))

    def write(self, vals):
        self._start_change()
        if {'state', 'requester_id', 'name', 'approved_by_id', 'approved_at', 'stock_request_id', 'orderpoint_id'} & vals.keys():
            raise AccessError(_('Hãy dùng nút nghiệp vụ để cập nhật yêu cầu mua.'))
        if any(req.state == 'correction' and req.requester_id != self.env.user for req in self):
            raise AccessError(_('Chỉ người lập phiếu được chỉnh sửa yêu cầu bị trả lại.'))
        if any(req.state not in ('draft', 'correction') for req in self):
            if set(vals) - {'reject_reason', 'review_reason', 'line_ids'}:
                raise UserError(_('Thông tin đề nghị đã khóa sau khi gửi duyệt.'))
            if any(req.state == 'to_approve' for req in self):
                self._check_manager()
            else:
                self._check_warehouse_or_manager()
            if any(req.state not in ('warehouse_check', 'to_approve') for req in self):
                raise UserError(_('Yêu cầu mua đã được xử lý.'))
        return super().write(vals)

    def unlink(self):
        self.check_access('unlink')
        self._check_draft_lines()
        if self.filtered(lambda req: req.state != 'draft'):
            raise UserError(_('Giữ lại phiếu đã gửi để tra cứu lịch sử.'))
        return super().unlink()

    def _has_open_supply(self):
        self.ensure_one()
        if self.state in ('draft', 'correction', 'warehouse_check', 'to_approve', 'approved'):
            return True
        return self.state == 'po_created' and any(
            order.state in ('draft', 'sent', 'to approve') or (
                order.state in ('purchase', 'done') and order.picking_ids.filtered(
                    lambda picking: picking.state not in ('done', 'cancel')
                )
            ) for order in self.sudo().purchase_order_ids
        )

    def _check_warehouse_or_manager(self):
        if not (
            self.env.user.has_group('homestay_booking.group_homestay_warehouse_keeper')
            or self.env.user.has_group('homestay_booking.group_homestay_manager')
        ):
            raise AccessError(_('Chỉ Thủ kho hoặc Quản lý mới được thực hiện bước này.'))

    def _check_manager(self):
        if not self.env.user.has_group('homestay_booking.group_homestay_manager'):
            raise AccessError(_('Chỉ Quản lý mới được duyệt yêu cầu mua hàng.'))

    def action_submit_for_approval(self):
        self._start_change()
        for req in self:
            if req.state not in ('draft', 'correction') or req.requester_id != self.env.user:
                raise UserError(_('Chỉ người lập được gửi Quản lý duyệt phiếu nháp hoặc phiếu được trả lại.'))
            if not req.line_ids:
                raise UserError(_('Hãy thêm ít nhất một dòng hàng hóa cần mua.'))
            if not (req.reason or '').strip() or not req.needed_date:
                raise ValidationError(_('Hãy nhập lý do và ngày cần hàng.'))
            req._set_state('to_approve')
        return True

    def action_submit_warehouse(self):
        return self.action_submit_for_approval()

    def action_approve(self):
        self._check_manager()
        self._start_change()
        for req in self:
            if req.state != 'to_approve':
                raise UserError(_('Chỉ phiếu đang chờ duyệt mới được phê duyệt.'))
            for line in req.line_ids:
                quantity = line.qty_approved or line.qty_requested
                if quantity <= 0 or quantity > line.qty_requested or (line.max_qty and quantity > line.max_qty):
                    raise ValidationError(_('Số lượng duyệt phải lớn hơn 0 và trong số đề xuất, định mức.'))
                if not line.qty_approved:
                    line.qty_approved = quantity
            super(HomestayPurchaseRequest, req).write({
                'state': 'approved', 'approved_by_id': self.env.uid, 'approved_at': fields.Datetime.now(),
            })
        return True

    def action_reject(self):
        self._check_manager()
        self._start_change()
        for req in self:
            if req.state != 'to_approve':
                raise UserError(_('Không thể từ chối phiếu ở trạng thái hiện tại.'))
            if not req.reject_reason:
                raise UserError(_('Vui lòng nhập lý do từ chối trước khi xác nhận.'))
            req._set_state('rejected')
            req.sudo().with_context(mail_notify_force_send=False).message_post(body=_('Quản lý từ chối: %s') % req.reject_reason,
                             partner_ids=req.requester_id.partner_id.ids)
        return True

    def action_cancel(self):
        self._start_change()
        for req in self:
            if req.requester_id != self.env.user or req.state not in ('draft', 'correction'):
                req._check_manager()
            if req.state not in ('draft', 'correction', 'warehouse_check', 'to_approve'):
                raise UserError(_('Không thể hủy phiếu đã duyệt hoặc đã tạo đơn mua hàng.'))
            req._set_state('cancelled')
        return True

    def action_create_po(self):
        self.ensure_one()
        self._check_manager()
        self._start_change()
        for req in self:
            if req.state != 'approved':
                raise UserError(_('Chỉ phiếu đã được quản lý duyệt mới được tạo yêu cầu báo giá.'))
            if req.purchase_order_ids.filtered(lambda order: order.state != 'cancel'):
                raise UserError(_('Yêu cầu mua đã có chứng từ mua hàng.'))
            picking_type = req.warehouse_id.in_type_id
            if not picking_type:
                raise UserError(_('Kho %s chưa có loại hoạt động nhập kho.') % req.warehouse_id.display_name)
            grouped_lines = defaultdict(list)
            for line in req.line_ids:
                qty = line.qty_approved
                if qty <= 0:
                    continue
                vendor = line.vendor_id
                if vendor and (not vendor.active or (vendor.company_id and vendor.company_id != req.company_id)):
                    raise UserError(_('Nhà cung cấp của %s không hợp lệ trong công ty của phiếu.') % line.product_id.display_name)
                if not vendor:
                    vendor = line.product_id._homestay_select_supplier(
                        req.company_id, qty, req.needed_date, line.uom_id,
                    ).partner_id
                if not vendor:
                    raise UserError(
                        _('Sản phẩm "%s" chưa có nhà cung cấp. Hãy chọn Nhà cung cấp trên dòng yêu cầu.')
                        % line.product_id.display_name
                    )
                grouped_lines[vendor].append((line, qty))
            if not grouped_lines:
                raise UserError(_('Không có dòng hàng hóa hợp lệ để tạo đơn mua hàng.'))
            planned_at = fields.Datetime.to_datetime(req.needed_date) or fields.Datetime.now()
            for vendor, items in grouped_lines.items():
                po_lines = []
                for line, qty in items:
                    po_lines.append((0, 0, {
                        'product_id': line.product_id.id,
                        'name': line.product_id.display_name,
                        'product_qty': qty,
                        'product_uom': line.uom_id.id,
                        'price_unit': line.estimated_unit_price,
                        'date_planned': planned_at,
                    }))
                self.env['purchase.order'].with_company(req.company_id).with_context(
                    _homestay_create_rfq=_CREATE_RFQ,
                ).create({
                    'partner_id': vendor.id,
                    'company_id': req.company_id.id,
                    'currency_id': req.currency_id.id,
                    'picking_type_id': picking_type.id,
                    'origin': req.name,
                    'homestay_purchase_request_id': req.id,
                    'notes': req.reason or '',
                    'order_line': po_lines,
                })
            req._set_state('po_created')
        return req.action_view_purchase_orders()

    def action_view_purchase_orders(self):
        self.ensure_one()
        self.check_access('read')
        self.env['purchase.order'].check_access('read')
        action = {
            'name': _('Yêu cầu báo giá và đơn mua hàng'),
            'type': 'ir.actions.act_window',
            'res_model': 'purchase.order',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.purchase_order_ids.ids)],
        }
        if len(self.purchase_order_ids) == 1:
            action['view_mode'] = 'form'
            action['res_id'] = self.purchase_order_ids.id
        return action

    def action_view_pickings(self):
        self.ensure_one()
        self.check_access('read')
        self.env['stock.picking'].check_access('read')
        pickings = self.sudo().purchase_order_ids.picking_ids
        action = {
            'name': _('Phiếu nhập kho'),
            'type': 'ir.actions.act_window',
            'res_model': 'stock.picking',
            'view_mode': 'list,form',
            'domain': [('id', 'in', pickings.ids)],
        }
        if len(pickings) == 1:
            action['view_mode'] = 'form'
            action['res_id'] = pickings.id
        return action


class HomestayPurchaseRequestLine(models.Model):
    _name = 'homestay.purchase.request.line'
    _description = 'Chi tiết yêu cầu mua hàng nhà nghỉ'
    _order = 'id'
    _check_company_auto = True

    request_id = fields.Many2one(
        'homestay.purchase.request',
        string='Phiếu yêu cầu',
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
    currency_id = fields.Many2one(
        'res.currency',
        related='request_id.currency_id',
        store=True,
        readonly=True,
    )
    product_id = fields.Many2one(
        'product.product',
        string='Sản phẩm / Vật tư',
        required=True,
        domain="[('purchase_ok', '=', True), '|', ('company_id', '=', False), ('company_id', '=', company_id)]",
        check_company=True,
    )
    uom_id = fields.Many2one(
        'uom.uom',
        string='Đơn vị tính',
        related='product_id.uom_po_id',
        readonly=True,
    )
    qty_available = fields.Float(
        string='Tồn hiện có',
        compute='_compute_qty_available',
    )
    qty_requested = fields.Float(string='SL đề xuất', required=True, default=1.0)
    max_qty = fields.Float(string='Định mức mua', help='Thủ kho nhập định mức áp dụng. Để 0 nếu không có định mức.')
    qty_approved = fields.Float(string='SL duyệt', default=0.0)
    vendor_id = fields.Many2one(
        'res.partner',
        string='Nhà cung cấp gợi ý',
        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]",
    )
    estimated_unit_price = fields.Monetary(
        string='Đơn giá dự kiến',
        currency_field='currency_id',
    )
    estimated_subtotal = fields.Monetary(
        string='Thành tiền dự kiến',
        compute='_compute_estimated_subtotal',
        store=True,
        currency_field='currency_id',
    )
    note = fields.Char(string='Ghi chú')

    @api.depends('product_id', 'request_id.warehouse_id', 'request_id.company_id')
    def _compute_qty_available(self):
        for line in self:
            if line.product_id and line.request_id.warehouse_id:
                loc = line.request_id.warehouse_id.lot_stock_id
                line.qty_available = max(
                    0.0,
                    line.product_id.sudo().with_company(line.company_id).with_context(location=loc.id).free_qty,
                )
            else:
                line.qty_available = 0.0

    @api.depends('qty_requested', 'qty_approved', 'estimated_unit_price')
    def _compute_estimated_subtotal(self):
        for line in self:
            qty = line.qty_approved if line.qty_approved > 0 else line.qty_requested
            line.estimated_subtotal = qty * line.estimated_unit_price

    @api.onchange('product_id')
    def _onchange_product_id(self):
        if self.product_id:
            company = self.company_id or self.env.company
            date = self.request_id.needed_date or fields.Date.context_today(self)
            uom = self.uom_id or self.product_id.uom_po_id
            seller = self.product_id._homestay_select_supplier(company, self.qty_requested, date, uom)
            if seller:
                self.vendor_id = seller.partner_id
                self.estimated_unit_price = self.product_id._homestay_supplier_price(seller, company, date, uom)
            else:
                self.estimated_unit_price = self.product_id.uom_id._compute_price(self.product_id.standard_price, self.uom_id)

    @api.model_create_multi
    def create(self, vals_list):
        requests = self.env['homestay.purchase.request'].browse([vals['request_id'] for vals in vals_list if vals.get('request_id')])
        requests._check_draft_lines()
        if any(vals.get('qty_approved') or vals.get('max_qty') for vals in vals_list):
            requests._check_warehouse_or_manager()
        return super().create(vals_list)

    def write(self, vals):
        requests = self.request_id | self.env['homestay.purchase.request'].browse(vals.get('request_id'))
        requests._start_change()
        if {'qty_approved', 'max_qty'} & vals.keys():
            requests._check_warehouse_or_manager()
        if requests.filtered(lambda req: req.state == 'correction' and req.requester_id != self.env.user):
            raise AccessError(_('Chỉ người lập phiếu được chỉnh sửa yêu cầu bị trả lại.'))
        if any(req.state not in ('draft', 'correction') for req in requests):
            if any(req.state == 'to_approve' for req in requests):
                requests._check_manager()
            else:
                requests._check_warehouse_or_manager()
            if set(vals) <= {'vendor_id'} and all(req.state in ('to_approve', 'approved') for req in requests):
                requests._check_manager()
                return super().write(vals)
            if set(vals) - {'qty_approved', 'max_qty', 'vendor_id', 'estimated_unit_price', 'note'} or any(
                req.state not in ('warehouse_check', 'to_approve') for req in requests
            ):
                raise UserError(_('Không thể thay đổi mặt hàng hoặc sửa dòng đã duyệt.'))
        return super().write(vals)

    def unlink(self):
        self.request_id._check_draft_lines()
        return super().unlink()

    @api.constrains('qty_requested', 'qty_approved', 'max_qty', 'estimated_unit_price')
    def _check_quantities(self):
        for line in self:
            if line.qty_requested <= 0:
                raise ValidationError(_('Số lượng đề xuất phải lớn hơn 0.'))
            if line.qty_approved < 0 or line.max_qty < 0:
                raise ValidationError(_('Số lượng duyệt không được âm.'))
            if line.estimated_unit_price < 0:
                raise ValidationError(_('Đơn giá dự kiến không được âm.'))
