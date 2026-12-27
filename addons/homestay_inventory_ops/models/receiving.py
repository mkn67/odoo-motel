import math

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import float_compare

from .stock_request import _ISSUE_LINK


_TRANSFER = object()
_INSPECTION_FIELDS = {'homestay_delivered_qty', 'homestay_accepted_qty', 'homestay_inspection_note'}


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    homestay_inspection_required = fields.Boolean(compute='_compute_homestay_inspection_required')
    homestay_delivery_ref = fields.Char(string='Số phiếu giao hàng NCC', copy=False)
    homestay_delivery_date = fields.Date(string='Ngày giao hàng thực tế', copy=False)
    homestay_supplier_followup = fields.Text(string='Xử lý với nhà cung cấp', copy=False)
    homestay_discrepancy_state = fields.Selection([
        ('none', 'Không có chênh lệch'), ('open', 'Chờ xử lý chênh lệch'),
        ('resolved', 'Đã xử lý chênh lệch'), ('closed', 'Đã đóng phiếu'),
    ], string='Trạng thái xử lý chênh lệch', compute='_compute_homestay_discrepancy_state', store=True, copy=False)
    homestay_inspection_result = fields.Selection([
        ('accepted', 'Nhận đủ'), ('partial', 'Nhận một phần'), ('rejected', 'Chưa nhận hàng'),
    ], string='Kết quả kiểm hàng', readonly=True, copy=False, tracking=True)
    homestay_inspected_by_id = fields.Many2one('res.users', string='Người kiểm hàng', readonly=True, copy=False)
    homestay_inspected_at = fields.Datetime(string='Kiểm hàng lúc', readonly=True, copy=False)
    homestay_inspection_data = fields.Json(string='Biên bản kiểm hàng', readonly=True, copy=False)
    homestay_inspection_summary = fields.Text(string='Chi tiết biên bản đã lập', compute='_compute_homestay_inspection_summary')
    homestay_transfer_snapshot = fields.Json(readonly=True, copy=False)

    @api.depends('move_ids.purchase_line_id.order_id.homestay_controlled', 'location_id.usage',
                 'picking_type_id.warehouse_id.homestay_supplier_inspection', 'state', 'homestay_inspection_result')
    def _compute_homestay_inspection_required(self):
        for picking in self:
            picking.homestay_inspection_required = (
                picking.location_id.usage == 'supplier'
                and (
                    any(picking.sudo().move_ids.purchase_line_id.order_id.mapped('homestay_controlled'))
                    or picking.homestay_inspection_result
                    or (picking.state not in ('done', 'cancel')
                        and picking.picking_type_id.code == 'incoming'
                        and picking.picking_type_id.warehouse_id.sudo().homestay_supplier_inspection)
                )
            )

    def _homestay_check_keeper(self):
        if not any(self.env.user.has_group(group) for group in (
            'homestay_booking.group_homestay_warehouse_keeper', 'homestay_booking.group_homestay_manager',
        )):
            raise AccessError(_('Chỉ Thủ kho hoặc Quản lý được xử lý điều chuyển này.'))

    def _message_compute_author(self, author_id=None, email_from=None, raise_on_email=True):
        if self.env.context.get('_homestay_transfer') is _TRANSFER and self.filtered('homestay_inspection_required'):
            # Backorder creation logs warehouse operations even for users without a sender email.
            raise_on_email = False
        return super()._message_compute_author(author_id, email_from, raise_on_email)

    def _homestay_lock(self):
        if self.ids:
            self.flush_recordset()
            self.env.cr.execute('UPDATE stock_picking SET id = id WHERE id IN %s', [tuple(sorted(self.ids))])
            self.invalidate_recordset()

    @api.depends('homestay_inspection_data', 'homestay_supplier_followup', 'state')
    def _compute_homestay_discrepancy_state(self):
        for picking in self:
            lines = (picking.homestay_inspection_data or {}).get('lines', [])
            has_gap = any(line[3] != line[4] or line[4] != line[5] for line in lines)
            if picking.state in ('done', 'cancel'):
                state = 'closed'
            elif has_gap:
                state = 'resolved' if picking.homestay_supplier_followup else 'open'
            else:
                state = 'none'
            picking.homestay_discrepancy_state = state

    def _homestay_receipt_report(self):
        self.ensure_one()
        return {
            'reference': self.homestay_delivery_ref,
            'date': fields.Date.to_string(self.homestay_delivery_date),
            'followup': self.homestay_supplier_followup,
            'lines': [[move.id, move.product_id.display_name, move.product_uom.name, move.product_uom_qty,
                       move.homestay_delivered_qty, move.homestay_accepted_qty, move.homestay_inspection_note]
                      for move in self.move_ids.sorted('id') if move.state != 'cancel'],
        }

    def _format_homestay_inspection(self, rows):
        return '\n'.join(
            self.env._(
                '%(product)s: dự kiến %(planned)g, giao %(delivered)g, đạt %(accepted)g, '
                'loại %(rejected)g, chưa giao %(missing)g %(uom)s. %(note)s',
                product=line[1], uom=line[2], planned=line[3], delivered=line[4], accepted=line[5],
                rejected=line[4] - line[5], missing=line[3] - line[4], note=line[6] or '',
            )
            for line in rows
        )

    @api.depends('homestay_inspection_data')
    def _compute_homestay_inspection_summary(self):
        for picking in self:
            picking.homestay_inspection_summary = picking._format_homestay_inspection(
                (picking.homestay_inspection_data or {}).get('lines', [])
            )

    def action_homestay_inspect(self):
        self.ensure_one()
        self.check_access('write')
        self._homestay_check_keeper()
        self._homestay_lock()
        if not self.homestay_inspection_required or self.state in ('draft', 'done', 'cancel'):
            raise UserError(_('Chỉ kiểm hàng trên phiếu nhập đang mở từ PO của yêu cầu mua.'))
        if not self.homestay_delivery_ref or not self.homestay_delivery_date:
            raise UserError(_('Hãy nhập số phiếu giao và ngày giao hàng.'))
        has_accepted = False
        has_discrepancy = False
        for move in self.move_ids.filtered(lambda m: m.state != 'cancel'):
            delivered, accepted = move.homestay_delivered_qty, move.homestay_accepted_qty
            if not all(math.isfinite(qty) for qty in (delivered, accepted)) or not (
                0 <= accepted <= delivered <= move.product_uom_qty
            ):
                raise UserError(_('Số đạt phải từ 0 đến số giao. Số giao không được vượt nhu cầu đang mở.'))
            if accepted < delivered and not move.homestay_inspection_note:
                raise UserError(_('Hãy ghi lỗi chất lượng cho dòng có hàng không đạt.'))
            has_accepted |= accepted > 0
            has_discrepancy |= accepted < move.product_uom_qty
            if move.product_id.tracking == 'none':
                move.quantity = accepted
            elif float_compare(move.quantity, accepted, precision_rounding=move.product_uom.rounding):
                raise UserError(_('Hãy nhập số lô hoặc số sê-ri và số đạt trong Chi tiết hoạt động.'))
        if has_discrepancy and not self.homestay_supplier_followup:
            raise UserError(_('Hãy ghi cách xử lý hàng thiếu hoặc không đạt với nhà cung cấp.'))
        result = 'partial' if has_accepted and has_discrepancy else 'accepted' if has_accepted else 'rejected'
        report = self._homestay_receipt_report()
        super().write({
            'homestay_inspected_by_id': self.env.uid,
            'homestay_inspected_at': fields.Datetime.now(),
            'homestay_inspection_result': result,
            'homestay_inspection_data': report,
            'homestay_transfer_snapshot': self._homestay_issue_snapshot(),
        })
        self.sudo().with_context(mail_notify_force_send=False).message_post(body=_(
            'Biên bản %(ref)s (%(date)s)\n%(lines)s\nXử lý: %(followup)s',
            ref=report['reference'], date=report['date'], followup=report['followup'] or '—',
            lines=self._format_homestay_inspection(report['lines']),
        ))
        return True

    def action_homestay_prepare_issue(self):
        self.ensure_one()
        self.check_access('write')
        self._homestay_check_keeper()
        request = self.homestay_stock_request_id
        request._lock_for_update()
        self._homestay_lock()
        if not request.bpmn_controlled or request.state != 'waiting_transfer' or self.state in ('draft', 'done', 'cancel'):
            raise UserError(_('Chỉ soạn hàng cho phiếu xuất đang chờ bàn giao.'))
        if not any(move.quantity > 0 for move in self.move_ids):
            raise UserError(_('Hãy nhập số lượng thực tế đã soạn trước khi bàn giao.'))
        self._check_homestay_issue_quantities()
        for move in self.move_ids.filtered(lambda m: m.state != 'cancel'):
            if move.quantity < 0 or move.quantity > move.product_uom_qty:
                raise UserError(_('Số soạn phải nằm trong số được duyệt.'))
            if move.product_id.is_storable and move.quantity:
                # Odoo reservations already exclude stock allocated to competing operations.
                if move.state not in ('assigned', 'partially_available'):
                    raise UserError(_('Hàng đã soạn phải có đặt trước tại vị trí xuất.'))
        self.with_context(_homestay_issue_link=_ISSUE_LINK).write({
            'homestay_prepared': self._homestay_issue_snapshot(),
            'homestay_recipient_id': False,
            'homestay_received_at': False,
        })
        request.sudo().with_context(mail_notify_force_send=False).message_post(body=_('Thủ kho đã soạn hàng. Vui lòng kiểm tra và xác nhận thực nhận.'),
                                    partner_ids=request.requester_id.partner_id.ids)
        return True

    def _homestay_check_receipt(self):
        for picking in self.filtered(lambda p: p.homestay_inspection_required and p.state not in ('done', 'cancel')):
            picking._homestay_check_keeper()
            if picking.homestay_inspection_result not in ('accepted', 'partial'):
                raise UserError(_('Phải lập biên bản kiểm hàng có số đạt dương trước khi nhập kho.'))
            if (picking.homestay_transfer_snapshot != picking._homestay_issue_snapshot()
                or picking.homestay_inspection_data != picking._homestay_receipt_report()):
                raise UserError(_('Thông tin giao hàng đã thay đổi. Hãy xác nhận lại biên bản kiểm hàng.'))
            if picking.homestay_inspection_result == 'partial' and picking.picking_type_id.create_backorder == 'never':
                raise UserError(_('Loại phiếu nhập này phải cho phép tạo phiếu nhập còn lại.'))

    def button_validate(self):
        self._homestay_check_receipt()
        self._check_homestay_handover()
        # Keep the unreceived balance on the original PO, including when validating through a wizard.
        partial = self.filtered(lambda p: p.homestay_inspection_required and p.homestay_inspection_result == 'partial')
        if partial and set(partial.ids) & set(self.env.context.get('picking_ids_not_to_backorder', [])):
            raise UserError(_('Phải tạo phiếu nhập còn lại cho hàng chưa nhận.'))
        return super().button_validate()

    def _action_done(self):
        receipts = self.filtered(lambda p: p.homestay_inspection_required and p.state not in ('done', 'cancel'))
        receipts._homestay_lock()
        receipts._homestay_check_receipt()
        if self.env.context.get('cancel_backorder') and receipts.filtered(
            lambda p: p.homestay_inspection_result == 'partial'
        ):
            raise UserError(_('Phải giữ phiếu nhập còn lại cho hàng chưa nhận.'))
        orders = self.sudo().move_ids.purchase_line_id.order_id
        result = super(StockPicking, self.with_context(_homestay_transfer=_TRANSFER))._action_done()
        if self.filtered(lambda p: p.state == 'done' and p.picking_type_code == 'incoming'):
            orders.homestay_purchase_request_id.stock_request_id._recheck_after_receipt()
        return result

    def _create_backorder(self, backorder_moves=None):
        backorders = super()._create_backorder(backorder_moves)
        backorders.filtered('homestay_inspection_required').move_ids.write({
            'homestay_delivered_qty': 0, 'homestay_accepted_qty': 0, 'homestay_inspection_note': False,
        })
        return backorders

    @api.model_create_multi
    def create(self, vals_list):
        protected = {'homestay_inspected_by_id', 'homestay_inspected_at', 'homestay_inspection_result',
                     'homestay_inspection_data', 'homestay_transfer_snapshot'}
        for vals in vals_list:
            if protected & vals.keys() or any('default_' + key in self.env.context for key in protected):
                raise AccessError(_('Biên bản do Thủ kho xác nhận bằng nút Kiểm hàng.'))
        return super().create(vals_list)

    def write(self, vals):
        if {'homestay_inspected_by_id', 'homestay_inspected_at', 'homestay_inspection_result',
            'homestay_inspection_data', 'homestay_transfer_snapshot'} & vals.keys():
            raise AccessError(_('Biên bản do Thủ kho xác nhận bằng nút Kiểm hàng.'))
        if {'homestay_delivery_ref', 'homestay_delivery_date', 'homestay_supplier_followup'} & vals.keys():
            self._homestay_check_keeper()
            if self.filtered(lambda p: p.state in ('done', 'cancel')):
                raise UserError(_('Thông tin giao hàng đã được khóa.'))
        return super().write(vals)


class StockMove(models.Model):
    _inherit = 'stock.move'

    homestay_delivered_qty = fields.Float(string='SL giao', copy=False, digits='Product Unit of Measure')
    homestay_accepted_qty = fields.Float(string='SL đạt', copy=False, digits='Product Unit of Measure')
    homestay_inspection_note = fields.Char(string='Lỗi chất lượng / ghi chú', copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.context.get('_homestay_transfer') is not _TRANSFER and self.env.context.get('_homestay_issue_link') is not _ISSUE_LINK:
            pickings = self.env['stock.picking'].sudo().browse([
                picking_id for vals in vals_list
                if (picking_id := vals.get('picking_id') or self.env.context.get('default_picking_id'))
            ])
            if pickings.homestay_stock_request_id.filtered('bpmn_controlled'):
                raise AccessError(_('Danh mục trên phiếu xuất được lập từ yêu cầu xuất kho.'))
        return super().create(vals_list)

    def _action_done(self, cancel_backorder=False):
        if self.env.context.get('_homestay_transfer') is not _TRANSFER:
            if self.picking_id.filtered('homestay_inspection_required') or self.picking_id.homestay_stock_request_id.filtered('bpmn_controlled'):
                raise UserError(_('Hãy xác thực phiếu kho để kiểm tra biên bản và bàn giao.'))
        return super()._action_done(cancel_backorder=cancel_backorder)

    def write(self, vals):
        if _INSPECTION_FIELDS & vals.keys() and self.env.context.get('_homestay_transfer') is not _TRANSFER:
            self.picking_id._homestay_check_keeper()
            if self.filtered(lambda move: move.state in ('done', 'cancel')):
                raise UserError(_('Kết quả kiểm hàng đã được khóa.'))
        if 'product_uom_qty' in vals and self.env.context.get('_homestay_transfer') is not _TRANSFER:
            if self.picking_id.homestay_stock_request_id.filtered('bpmn_controlled'):
                raise AccessError(_('Số được duyệt nằm trên phiếu xuất, hãy nhập số thực soạn ở số lượng thực tế.'))
        if {'picking_id', 'purchase_line_id', 'product_id', 'location_id', 'location_dest_id'} & vals.keys():
            if self.env.context.get('_homestay_transfer') is not _TRANSFER and self.filtered(
                lambda m: m.picking_id.homestay_inspection_required or m.picking_id.homestay_stock_request_id.bpmn_controlled
            ):
                for move in self:
                    if (('picking_id' in vals and vals['picking_id'] != move.picking_id.id)
                        or ('purchase_line_id' in vals and vals['purchase_line_id'] != move.purchase_line_id.id)
                        or ('product_id' in vals and vals['product_id'] != move.product_id.id)):
                        raise AccessError(_('Không thể chuyển hoặc đổi mặt hàng của chứng từ kho có kiểm soát.'))
        return super().write(vals)
