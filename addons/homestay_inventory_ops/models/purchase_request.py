from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    homestay_purchase_request_id = fields.Many2one(
        'homestay.purchase.request',
        string='Yêu cầu mua hàng nhà nghỉ',
        copy=False,
        ondelete='set null',
        index=True,
    )


class HomestayPurchaseRequest(models.Model):
    _name = 'homestay.purchase.request'
    _description = 'Phiếu yêu cầu mua hàng nhà nghỉ'
    _order = 'request_date desc, id desc'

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
    state = fields.Selection(
        [
            ('draft', 'Nháp'),
            ('warehouse_check', 'Thủ kho kiểm tra'),
            ('to_approve', 'Chờ quản lý duyệt'),
            ('approved', 'Đã duyệt'),
            ('po_created', 'Đã tạo PO'),
            ('rejected', 'Từ chối'),
            ('cancelled', 'Đã hủy'),
        ],
        string='Trạng thái',
        required=True,
        default='draft',
        copy=False,
        index=True,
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
            pos = req.purchase_order_ids
            req.purchase_count = len(pos)
            req.picking_count = len(pos.mapped('picking_ids'))

    @api.model_create_multi
    def create(self, vals_list):
        seq = self.env['ir.sequence']
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = seq.next_by_code('homestay.purchase.request') or 'New'
        return super().create(vals_list)

    def _check_warehouse_or_manager(self):
        if not (
            self.env.user.has_group('homestay_booking.group_homestay_warehouse_keeper')
            or self.env.user.has_group('homestay_booking.group_homestay_manager')
        ):
            raise AccessError(_('Chỉ Thủ kho hoặc Quản lý mới được thực hiện bước này.'))

    def _check_manager(self):
        if not self.env.user.has_group('homestay_booking.group_homestay_manager'):
            raise AccessError(_('Chỉ Quản lý mới được duyệt yêu cầu mua hàng.'))

    def action_submit_warehouse(self):
        for req in self:
            if req.state != 'draft':
                raise UserError(_('Chỉ phiếu Nháp mới được gửi Thủ kho kiểm tra.'))
            if not req.line_ids:
                raise UserError(_('Hãy thêm ít nhất một dòng hàng hóa cần mua.'))
            req.state = 'warehouse_check'
        return True

    def action_warehouse_confirm(self):
        self._check_warehouse_or_manager()
        for req in self:
            if req.state != 'warehouse_check':
                raise UserError(_('Chỉ phiếu đang chờ Thủ kho kiểm tra mới xác nhận được.'))
            for line in req.line_ids:
                if line.qty_approved <= 0:
                    line.qty_approved = line.qty_requested
            req.state = 'to_approve'
        return True

    def action_approve(self):
        self._check_manager()
        for req in self:
            if req.state != 'to_approve':
                raise UserError(_('Chỉ phiếu đang chờ duyệt mới được phê duyệt.'))
            for line in req.line_ids:
                if line.qty_approved <= 0:
                    raise ValidationError(_('Số lượng duyệt của sản phẩm %s phải lớn hơn 0.') % line.product_id.display_name)
            req.state = 'approved'
        return True

    def action_reject(self):
        self._check_warehouse_or_manager()
        for req in self:
            if req.state not in ('warehouse_check', 'to_approve'):
                raise UserError(_('Không thể từ chối phiếu ở trạng thái hiện tại.'))
            if not req.reject_reason:
                raise UserError(_('Vui lòng nhập lý do từ chối trước khi xác nhận.'))
            req.state = 'rejected'
        return True

    def action_cancel(self):
        for req in self:
            if req.state not in ('draft', 'warehouse_check', 'to_approve'):
                raise UserError(_('Không thể hủy phiếu đã duyệt hoặc đã tạo đơn mua hàng.'))
            req.state = 'cancelled'
        return True

    def action_create_po(self):
        self._check_manager()
        for req in self:
            if req.state != 'approved':
                raise UserError(_('Chỉ phiếu đã được Quản lý duyệt mới được tạo Đơn mua hàng (PO).'))
            picking_type = req.warehouse_id.in_type_id
            if not picking_type:
                raise UserError(_('Kho %s chưa có loại hoạt động nhập kho.') % req.warehouse_id.display_name)
            grouped_lines = defaultdict(list)
            for line in req.line_ids:
                qty = line.qty_approved or line.qty_requested
                if qty <= 0:
                    continue
                vendor = line.vendor_id or line.product_id.seller_ids[:1].partner_id
                if not vendor:
                    raise UserError(
                        _('Sản phẩm "%s" chưa có nhà cung cấp. Hãy chọn Nhà cung cấp trên dòng yêu cầu.')
                        % line.product_id.display_name
                    )
                grouped_lines[vendor].append((line, qty))
            if not grouped_lines:
                raise UserError(_('Không có dòng hàng hóa hợp lệ để tạo đơn mua hàng.'))
            now = fields.Datetime.now()
            for vendor, items in grouped_lines.items():
                po_lines = []
                for line, qty in items:
                    po_lines.append((0, 0, {
                        'product_id': line.product_id.id,
                        'name': line.product_id.display_name,
                        'product_qty': qty,
                        'product_uom': line.uom_id.id,
                        'price_unit': line.estimated_unit_price or line.product_id.standard_price,
                        'date_planned': now,
                    }))
                self.env['purchase.order'].with_company(req.company_id).create({
                    'partner_id': vendor.id,
                    'company_id': req.company_id.id,
                    'currency_id': req.currency_id.id,
                    'picking_type_id': picking_type.id,
                    'origin': req.name,
                    'homestay_purchase_request_id': req.id,
                    'notes': req.reason or '',
                    'order_line': po_lines,
                })
            req.state = 'po_created'
        return req.action_view_purchase_orders()

    def action_view_purchase_orders(self):
        self.ensure_one()
        action = {
            'name': _('Đơn mua hàng (PO)'),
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
        pickings = self.purchase_order_ids.mapped('picking_ids')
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
            seller = self.product_id.seller_ids[:1]
            if seller:
                self.vendor_id = seller.partner_id
                self.estimated_unit_price = seller.price
            else:
                self.estimated_unit_price = self.product_id.standard_price

    @api.constrains('qty_requested', 'qty_approved', 'estimated_unit_price')
    def _check_quantities(self):
        for line in self:
            if line.qty_requested <= 0:
                raise ValidationError(_('Số lượng đề xuất phải lớn hơn 0.'))
            if line.qty_approved < 0:
                raise ValidationError(_('Số lượng duyệt không được âm.'))
            if line.estimated_unit_price < 0:
                raise ValidationError(_('Đơn giá dự kiến không được âm.'))
