from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import float_compare

from .purchase_request import _REPLENISH


_ISSUE_LINK = object()
_MINIBAR_ORDERPOINT = object()


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    homestay_stock_request_id = fields.Many2one(
        'homestay.stock.request',
        string='Yêu cầu xuất kho nhà nghỉ',
        copy=False,
        ondelete='set null',
        index=True,
    )
    homestay_prepared = fields.Json(string='Chi tiết hàng đã soạn', readonly=True, copy=False)
    homestay_recipient_id = fields.Many2one('res.users', string='Người xác nhận nhận hàng', readonly=True, copy=False)
    homestay_received_at = fields.Datetime(string='Thời điểm bàn giao', readonly=True, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.context.get('_homestay_issue_link') is not _ISSUE_LINK and any(
            vals.get('homestay_stock_request_id') or self.env.context.get('default_homestay_stock_request_id')
            or {'homestay_prepared', 'homestay_recipient_id', 'homestay_received_at'} & vals.keys()
            for vals in vals_list
        ):
            raise AccessError(_('Hãy lập phiếu xuất từ yêu cầu xuất kho.'))
        return super().create(vals_list)

    def write(self, vals):
        if {'homestay_stock_request_id', 'homestay_prepared', 'homestay_recipient_id', 'homestay_received_at'} & vals.keys():
            if self.env.context.get('_homestay_issue_link') is not _ISSUE_LINK:
                raise AccessError(_('Hãy dùng nút bàn giao trên yêu cầu xuất kho.'))
        return super().write(vals)

    def _homestay_issue_snapshot(self):
        self.ensure_one()
        return [[move.id, move.product_id.id, move.product_uom.id, move.product_uom_qty,
                 move.quantity, move.location_id.id, move.location_dest_id.id,
                 [[line.id, line.lot_id.id, line.location_id.id, line.location_dest_id.id,
                   line.quantity, line.product_uom_id.id, line.package_id.id, line.result_package_id.id,
                   line.owner_id.id] for line in move.move_line_ids.sorted('id')]]
                for move in self.move_ids.sorted('id') if move.state != 'cancel']

    def _check_homestay_handover(self):
        for picking in self.filtered(lambda p: p.homestay_stock_request_id.bpmn_controlled and p.state not in ('done', 'cancel')):
            request = picking.homestay_stock_request_id
            request._check_warehouse_or_manager()
            if not picking.homestay_recipient_id or picking.homestay_prepared != picking._homestay_issue_snapshot():
                raise UserError(_('Người nhận phải xác nhận đúng số thực nhận trước khi thủ kho xác thực.'))
            picking._check_homestay_issue_quantities()

    def _check_homestay_issue_quantities(self):
        for picking in self:
            request = picking.sudo().homestay_stock_request_id
            source, destination = request.source_location_id, request.dest_location_id
            if picking.location_id != source or picking.location_dest_id != destination:
                raise UserError(_('Vị trí trên phiếu kho phải khớp với yêu cầu xuất đã duyệt.'))
            quantities = defaultdict(float)
            for move in picking.move_ids.filtered(lambda m: m.state != 'cancel'):
                if (move.product_id not in request.line_ids.product_id
                    or move.location_id != source or move.location_dest_id != destination
                    or float_compare(move.quantity, move.product_uom_qty, precision_rounding=move.product_uom.rounding) > 0):
                    raise UserError(_('Hàng thực xuất phải nằm trong phạm vi được duyệt.'))
                for detail in move.move_line_ids:
                    if not detail.location_id.parent_path.startswith(source.parent_path) or detail.location_dest_id != destination:
                        raise UserError(_('Vị trí chi tiết phải thuộc nơi xuất và nơi nhận trên yêu cầu.'))
                    if move.product_id.is_storable and detail.quantity > 0:
                        key = (move.product_id, detail.location_id, detail.lot_id, detail.package_id, detail.owner_id)
                        quantities[key] += detail.quantity_product_uom
            for (product, location, lot, package, owner), quantity in quantities.items():
                physical = self.env['stock.quant'].sudo()._gather(
                    product, location, lot_id=lot, package_id=package, owner_id=owner, strict=True,
                ).filtered(lambda quant: quant.lot_id == lot)
                if float_compare(quantity, sum(physical.mapped('quantity')), precision_rounding=product.uom_id.rounding) > 0:
                    raise UserError(_('Tồn thực tế đã đổi sau khi soạn. Hãy xử lý lại bàn giao.'))

    def _create_backorder_picking(self):
        backorder = super()._create_backorder_picking()
        if self.homestay_stock_request_id:
            backorder.with_context(_homestay_issue_link=_ISSUE_LINK).homestay_stock_request_id = self.homestay_stock_request_id
        return backorder

    def _action_done(self):
        requests = self.homestay_stock_request_id
        requests._lock_for_update()
        self._check_homestay_handover()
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
    _inherit = ['mail.thread']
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
    handover_delegate_id = fields.Many2one('res.users', string='Người nhận thay', readonly=True, copy=False, tracking=True)
    delegate_candidate_id = fields.Many2one('res.users', string='Chỉ định người nhận thay', copy=False)
    delegate_reason = fields.Char(string='Lý do bàn giao ca', copy=False)
    effective_requester_id = fields.Many2one('res.users', compute='_compute_effective_requester')
    minibar_orderpoint_id = fields.Many2one('stock.warehouse.orderpoint', readonly=True, copy=False, index=True,
                                          ondelete='restrict', check_company=True)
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
    review_reason = fields.Text(string='Nội dung cần sửa', tracking=True)
    bpmn_controlled = fields.Boolean(readonly=True, copy=False)
    shortage_choice = fields.Selection([('partial', 'Xuất một phần'), ('wait', 'Chờ nhập hàng'),
                                       ('cancel', 'Hủy yêu cầu')], string='Phương án thiếu hàng',
                                       readonly=True, copy=False, tracking=True)
    can_receive = fields.Boolean(compute='_compute_handover')
    handover_details = fields.Text(string='Số lượng thủ kho đã soạn', compute='_compute_handover')
    received_by_id = fields.Many2one('res.users', string='Người đã xác nhận nhận hàng', readonly=True, copy=False)
    received_at = fields.Datetime(string='Thời điểm người nhận xác nhận', readonly=True, copy=False)
    state = fields.Selection(
        [
            ('draft', 'Nháp'),
            ('warehouse_review', 'Chờ Thủ kho kiểm tra'),
            ('correction', 'Yêu cầu chỉnh sửa'),
            ('checked', 'Đủ hàng - Chờ xuất'),
            ('shortage', 'Thiếu hàng - Chờ xử lý'),
            ('partial', 'Xử lý xuất một phần'),
            ('partial_done', 'Đã xuất một phần'),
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
        tracking=True,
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
        compute='_compute_picking_count',
        groups='stock.group_stock_user',
    )
    purchase_request_ids = fields.One2many(
        'homestay.purchase.request',
        'stock_request_id',
        string='Yêu cầu mua hàng liên quan',
    )
    purchase_request_count = fields.Integer(
        string='Số YCMH',
        compute='_compute_purchase_request_count',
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
        return warehouse.sudo().homestay_consumption_location_id if warehouse else Location.browse()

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

    @api.depends('picking_ids')
    @api.depends_context('uid')
    def _compute_picking_count(self):
        for req in self:
            req.picking_count = len(req.picking_ids)

    @api.depends('purchase_request_ids')
    @api.depends_context('uid')
    def _compute_purchase_request_count(self):
        can_read_purchase_requests = self.env['homestay.purchase.request'].has_access('read')
        for req in self:
            req.purchase_request_count = len(req.purchase_request_ids) if can_read_purchase_requests else 0

    @api.model_create_multi
    def create(self, vals_list):
        seq = self.env['ir.sequence']
        values = []
        for incoming in vals_list:
            vals = dict(incoming)
            if (vals.get('minibar_orderpoint_id') or self.env.context.get('default_minibar_orderpoint_id')) and (
                self.env.context.get('_homestay_minibar_orderpoint') is not _MINIBAR_ORDERPOINT
            ):
                raise AccessError(_('Liên kết quy tắc Minibar được tạo qua Bổ sung tồn.'))
            if vals.get('state', 'draft') != 'draft':
                raise ValidationError(_('Yêu cầu xuất kho mới phải ở trạng thái Nháp.'))
            vals.update(state='draft', requester_id=self.env.uid, bpmn_controlled=True, shortage_choice=False,
                        received_by_id=False, received_at=False, handover_delegate_id=False,
                        delegate_candidate_id=False, delegate_reason=False)
            if vals.get('name', 'New') == 'New':
                vals['name'] = seq.next_by_code('homestay.stock.request') or 'New'
            values.append(vals)
        requests = super().create(values)
        requests._check_operation_source()
        for complaint in requests.sudo().complaint_id:
            complaint.room_id._lock_for_operations()
            complaint.invalidate_recordset(['state'])
            if complaint.state in ('acceptance', 'resolved', 'closed'):
                raise UserError(_('Cần mở lại khiếu nại trước khi lập thêm yêu cầu vật tư.'))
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
            self.invalidate_recordset(['state', 'shortage_choice', 'picking_ids', 'handover_delegate_id', 'received_by_id'])

    def _start_change(self):
        self.check_access('write')
        self._lock_for_update()

    def write(self, vals):
        self._start_change()
        if {'state', 'requester_id', 'name', 'bpmn_controlled', 'shortage_choice', 'received_by_id', 'received_at',
            'complaint_id', 'housekeeping_id', 'booking_id', 'handover_delegate_id', 'minibar_orderpoint_id',
            'picking_ids', 'purchase_request_ids'} & vals.keys():
            raise AccessError(_('Hãy dùng nút nghiệp vụ để thay đổi yêu cầu xuất kho.'))
        if {'delegate_candidate_id', 'delegate_reason'} & vals.keys():
            self._check_handover_manager()
        if 'review_reason' in vals:
            self._check_warehouse_or_manager()
            if any(req.state != 'warehouse_review' for req in self):
                raise UserError(_('Chỉ ghi phản hồi cho phiếu đang chờ thủ kho.'))
        if self.filtered(lambda req: req.state == 'correction' and req.requester_id != self.env.user):
            raise AccessError(_('Chỉ người lập phiếu được sửa yêu cầu bị trả lại.'))
        if (set(vals) - {'cancel_reason', 'review_reason', 'delegate_candidate_id', 'delegate_reason'}) and any(
            req.state not in ('draft', 'correction') for req in self
        ):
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
        if any(req.state not in ('draft', 'correction') for req in self):
            raise UserError(_('Chỉ sửa dòng vật tư khi yêu cầu xuất kho còn nháp.'))
        if self.filtered(lambda req: req.state == 'correction' and req.requester_id != self.env.user):
            raise AccessError(_('Chỉ người lập phiếu được sửa yêu cầu bị trả lại.'))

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
            elif req.sudo().picking_ids.filtered(lambda p: p.state not in ('done', 'cancel')) and req.bpmn_controlled:
                req._set_state('waiting_transfer')
            elif req.shortage_choice == 'partial' and any(line.qty_actual > 0 for line in req.line_ids):
                req._set_state('partial_done')
            elif req.shortage_choice == 'partial':
                req._set_state('partial')
            elif not any(line.qty_remaining > 0 for line in req.line_ids):
                req._set_state('waiting_transfer')
            else:
                next_state = 'shortage' if any(line.qty_shortage > 0 for line in req.line_ids) else 'checked'
                if next_state == 'shortage' and req.state == 'checked':
                    super(HomestayStockRequest, req).write({'state': next_state, 'shortage_choice': False})
                else:
                    req._set_state(next_state)

    def _refresh_after_transfer(self):
        self.sudo().filtered(lambda req: req.state not in ('draft', 'cancelled', 'waiting_stock'))._refresh_availability_and_state()

    def _recheck_after_receipt(self):
        requests = self.sudo().filtered(lambda req: req.state == 'waiting_stock')
        requests._lock_for_update()
        for req in requests.filtered(lambda req: req.state == 'waiting_stock'):
            req.line_ids.invalidate_recordset(['qty_available', 'qty_shortage'])
            if not any(line.qty_shortage > 0 for line in req.line_ids):
                req._refresh_availability_and_state()
                req.sudo().with_context(mail_notify_force_send=False).message_post(body=_('Tồn kho đã đủ sau khi xác thực phiếu nhập.'))

    def action_check_availability(self):
        self._check_warehouse_or_manager()
        self._start_change()
        self._validate_quotas()
        for req in self:
            allowed = ('warehouse_review', 'checked', 'shortage', 'waiting_stock', 'partial', 'waiting_transfer')
            if req.state not in allowed:
                raise UserError(_('Không thể kiểm tra tồn ở trạng thái hiện tại.'))
            if req.bpmn_controlled and req.state == 'waiting_stock':
                req._recheck_after_receipt()
                continue
            req._refresh_availability_and_state()
            if req.state == 'shortage':
                req.sudo().with_context(mail_notify_force_send=False).message_post(body=_('Kho báo thiếu hàng. Vui lòng chọn Xuất một phần, Chờ nhập hàng hoặc Hủy yêu cầu.'),
                                 partner_ids=req.requester_id.partner_id.ids)
        return True

    def action_submit(self):
        self._start_change()
        for req in self:
            if req.state not in ('draft', 'correction') or req.requester_id != self.env.user:
                raise UserError(_('Chỉ phiếu Nháp mới được gửi kiểm tra xuất kho.'))
            if not req.line_ids:
                raise UserError(_('Hãy thêm ít nhất một dòng hàng cần xuất.'))
            req._set_state('warehouse_review')
        return True

    def action_return_for_correction(self):
        self._check_warehouse_or_manager()
        self._start_change()
        for req in self:
            if req.state != 'warehouse_review' or not req.review_reason:
                raise UserError(_('Cần nhập nội dung sửa cho phiếu đang chờ thủ kho.'))
            req._set_state('correction')
            req.sudo().with_context(mail_notify_force_send=False).message_post(body=_('Thủ kho trả yêu cầu: %s') % req.review_reason,
                             partner_ids=req.requester_id.partner_id.ids)
        return True

    @api.depends('requester_id', 'handover_delegate_id')
    def _compute_effective_requester(self):
        for req in self:
            req.effective_requester_id = req.handover_delegate_id or req.requester_id

    def _check_handover_manager(self):
        if not self.env.user.has_group('homestay_booking.group_homestay_manager'):
            raise AccessError(_('Chỉ Quản lý được chỉ định người nhận thay.'))

    def action_delegate_handover(self):
        self.ensure_one()
        self._check_handover_manager()
        self._start_change()
        if self.state in ('draft', 'done', 'partial_done', 'cancelled') or self.received_by_id or self.sudo().picking_ids.filtered(
            lambda picking: picking.state != 'cancel' and picking.homestay_recipient_id
        ):
            raise UserError(_('Chỉ chuyển giao yêu cầu đã gửi và chưa xác nhận thực nhận.'))
        groups = {'housekeeping': 'housekeeping', 'reception': 'reception', 'maintenance': 'maintenance'}
        role = groups.get(self.department)
        user = self.delegate_candidate_id.sudo()
        reason = (self.delegate_reason or '').strip()
        if not reason or not role or not user.active or self.company_id not in user.company_ids or not user.has_group(
            'homestay_booking.group_homestay_' + role
        ) or user.has_group('homestay_booking.group_homestay_manager') or user.has_group(
            'homestay_booking.group_homestay_warehouse_keeper'
        ):
            raise UserError(_('Cần lý do và người nhận thuộc bộ phận yêu cầu, đúng công ty, có tài khoản đang hoạt động.'))
        super(HomestayStockRequest, self).write({
            'handover_delegate_id': user.id, 'delegate_candidate_id': False, 'delegate_reason': False,
        })
        self.message_post(body=_('Chuyển quyền thực nhận cho %(receiver)s. Lý do: %(reason)s.',
                                 receiver=user.display_name, reason=reason))
        return True

    def _check_requester(self):
        if self.filtered(lambda req: req.effective_requester_id != self.env.user):
            raise AccessError(_('Chỉ người được chỉ định nhận hàng được chọn phương án hoặc xác nhận thực nhận.'))

    def action_choose_partial(self):
        self._start_change()
        self._check_requester()
        for req in self:
            if req.state != 'shortage' or not req.has_issuable_qty or req.shortage_choice:
                raise UserError(_('Chỉ chọn xuất một phần khi có hàng khả dụng và chưa chọn phương án.'))
            super(HomestayStockRequest, req).write({'shortage_choice': 'partial', 'state': 'partial'})
        return True

    def action_choose_wait(self):
        self._start_change()
        self._check_requester()
        for req in self:
            if req.state != 'shortage' or req.shortage_choice:
                raise UserError(_('Chỉ chọn chờ nhập khi có thông báo thiếu hàng và chưa chọn phương án.'))
            super(HomestayStockRequest, req).write({'shortage_choice': 'wait', 'state': 'waiting_stock'})
        return True

    def _create_picking(self, line_qty_pairs):
        self.ensure_one()
        if not line_qty_pairs:
            raise UserError(_('Không có hàng hóa khả dụng để tạo phiếu xuất kho.'))
        if self.issue_type == 'consumption':
            location = self._find_dest_location(self.warehouse_id, self.issue_type, self.company_id)
            if not location or location != self.dest_location_id or not location.active or (
                location.company_id != self.company_id or location.usage != 'inventory' or location.scrap_location
            ):
                raise UserError(_('Chọn vị trí Tiêu hao đã cấu hình của kho trên yêu cầu trước khi tạo phiếu xuất.'))
        if self.source_location_id == self.dest_location_id:
            raise UserError(_('Vị trí xuất và vị trí nhận không được trùng nhau. Hãy tạo vị trí Minibar hoặc chọn vị trí đích khác.'))
        if not self.source_location_id.parent_path.startswith(self.warehouse_id.lot_stock_id.parent_path):
            raise UserError(_('Vị trí xuất phải thuộc vị trí tồn kho chính của kho đã chọn.'))
        picking_type = (self.warehouse_id.int_type_id if self.dest_location_id.usage == 'internal'
                        else self.warehouse_id.out_type_id)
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
        picking = self.env['stock.picking'].with_company(self.company_id).with_context(
            _homestay_issue_link=_ISSUE_LINK,
        ).create({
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
        for move in picking.move_ids.filtered(lambda move: move.product_id.is_storable):
            if float_compare(move.quantity, move.product_uom_qty, precision_rounding=move.product_uom.rounding) < 0:
                raise UserError(_('Không còn đủ tồn khả dụng để giữ hàng. Hãy kiểm tra kho lại.'))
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
            if req.state != ('partial' if req.bpmn_controlled else 'shortage'):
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
            req._set_state('waiting_transfer')
        return self.action_view_pickings()

    def action_wait_purchase(self):
        """Nhánh 2 (BPMN 3.7): Tạo yêu cầu mua hàng cho phần thiếu và chuyển sang Chờ nhập hàng."""
        self.ensure_one()
        self._check_warehouse_or_manager()
        self._start_change()
        for req in self:
            if (req.bpmn_controlled and (req.state != 'waiting_stock' or req.shortage_choice != 'wait')) or (
                not req.bpmn_controlled and req.state not in ('shortage', 'partial', 'waiting_stock')
            ):
                raise UserError(_('Chỉ tạo yêu cầu mua hàng khi phiếu đang thiếu hàng hoặc đã xuất một phần.'))
            existing = req.purchase_request_ids.filtered(lambda item: item._has_open_supply())
            if existing:
                req._set_state('waiting_stock')
                return req.action_view_purchase_requests()
            req_lines = []
            for line in req.line_ids:
                shortage = line.qty_shortage
                if shortage > 0:
                    purchase_uom = line.product_id.uom_po_id
                    quantity = line.uom_id._compute_quantity(shortage, purchase_uom, rounding_method='UP')
                    date = fields.Date.context_today(req)
                    seller = line.product_id._homestay_select_supplier(req.company_id, quantity, date, purchase_uom)
                    if seller:
                        vendor_id = seller.partner_id.id
                        price = line.product_id._homestay_supplier_price(seller, req.company_id, date, purchase_uom)
                    else:
                        vendor_id = False
                        price = line.product_id.uom_id._compute_price(line.product_id.standard_price, purchase_uom)
                    req_lines.append((0, 0, {
                        'product_id': line.product_id.id,
                        'qty_requested': quantity,
                        'vendor_id': vendor_id,
                        'estimated_unit_price': price,
                    }))
            if not req_lines:
                raise UserError(_('Không còn sản phẩm nào thiếu để lập yêu cầu mua hàng.'))
            pr = self.env['homestay.purchase.request'].with_company(req.company_id).with_context(
                _homestay_replenish=_REPLENISH,
            ).create({
                'warehouse_id': req.warehouse_id.id,
                'company_id': req.company_id.id,
                'stock_request_id': req.id,
                'needed_date': req.request_date,
                'reason': _('Bổ sung tồn kho từ yêu cầu xuất %s') % req.name,
                'line_ids': req_lines,
            })
            pr.action_submit_for_approval()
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
            if req.bpmn_controlled and req.state in ('shortage', 'partial', 'waiting_stock'):
                req._check_requester()
            elif req.requester_id != self.env.user:
                req._check_warehouse_or_manager()
            if req.state in ('done', 'partial_done', 'cancelled'):
                raise UserError(_('Không thể hủy phiếu đã tạo xuất kho xong hoặc đã hủy.'))
            if req.state in ('shortage', 'partial', 'waiting_stock') and not req.cancel_reason:
                raise UserError(_('Vui lòng nhập lý do hủy khi từ chối/hủy yêu cầu thiếu hàng.'))
            open_pickings = req.sudo().picking_ids.filtered(lambda picking: picking.state not in ('done', 'cancel'))
            if open_pickings.homestay_recipient_id:
                raise UserError(_('Phiếu đã được người nhận xác nhận. Hãy xử lý bàn giao trước khi hủy.'))
            open_pickings.action_cancel()
            vals = {'state': 'cancelled'}
            if req.state in ('shortage', 'partial', 'waiting_stock') or req.shortage_choice:
                vals['shortage_choice'] = 'cancel'
            super(HomestayStockRequest, req).write(vals)
        return True

    @api.depends('effective_requester_id', 'picking_ids.homestay_prepared', 'picking_ids.homestay_recipient_id', 'picking_ids.state')
    @api.depends_context('uid')
    def _compute_handover(self):
        for req in self:
            pickings = req.sudo().picking_ids.filtered(
                lambda p: p.state not in ('done', 'cancel') and p.homestay_prepared
            )
            req.can_receive = req.effective_requester_id == self.env.user and bool(pickings.filtered(lambda p: not p.homestay_recipient_id))
            req.handover_details = '\n'.join(
                '%s · %s: %g %s' % (picking.name, move.product_id.display_name, move.quantity, move.product_uom.name)
                for picking in pickings for move in picking.move_ids if move.quantity > 0
            )

    def action_confirm_handover(self):
        self._start_change()
        self._check_requester()
        for req in self:
            pickings = req.sudo().picking_ids.filtered(
                lambda p: p.state not in ('done', 'cancel') and p.homestay_prepared and not p.homestay_recipient_id
            )
            if req.state != 'waiting_transfer' or not pickings or pickings.filtered(
                lambda p: p.homestay_prepared != p._homestay_issue_snapshot()
            ):
                raise UserError(_('Thủ kho cần xác nhận lại số lượng soạn trước khi bàn giao.'))
            now = fields.Datetime.now()
            pickings.with_context(_homestay_issue_link=_ISSUE_LINK).write({
                'homestay_recipient_id': self.env.uid, 'homestay_received_at': now,
            })
            super(HomestayStockRequest, req).write({'received_by_id': self.env.uid, 'received_at': now})
            req.sudo().with_context(mail_notify_force_send=False).message_post(body=_('Người yêu cầu đã xác nhận hàng thực nhận.'))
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
