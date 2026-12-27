from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import float_compare


_PAYMENT = object()
_BILL_FIELDS = {
    'homestay_payment_stage', 'homestay_match_data', 'homestay_payment_requested_by',
    'homestay_payment_approved_by', 'homestay_payment_amount', 'homestay_payment_approved_at',
    'homestay_bill_controlled',
}
_DRAFT_RESET_MOVE_FIELDS = {'ref', 'partner_id', 'commercial_partner_id', 'currency_id', 'invoice_line_ids', 'line_ids'}
_DRAFT_RESET_LINE_FIELDS = {'product_id', 'quantity', 'price_unit', 'discount', 'tax_ids', 'product_uom_id', 'purchase_line_id'}


class AccountMove(models.Model):
    _inherit = 'account.move'

    homestay_bill_controlled = fields.Boolean(readonly=True, copy=False)
    homestay_payment_stage = fields.Selection([
        ('to_match', 'Chờ đối chiếu 3 chiều'),
        ('mismatch', 'Sai lệch - Chờ NCC xử lý'),
        ('matched', 'Đã khớp 3 chiều'),
        ('requested', 'Chờ Quản lý duyệt chi'),
        ('approved', 'Đã duyệt chi'),
        ('rejected', 'Từ chối đề nghị chi'),
        ('in_payment', 'Đã chi - Chờ đối soát NH/Quỹ'),
        ('paid', 'Đã thanh toán & đối soát'),
    ], string='Đối chiếu và thanh toán', readonly=True, copy=False, tracking=True)
    homestay_match_data = fields.Json(readonly=True, copy=False)
    homestay_payment_note = fields.Text(string='Ghi chú đối chiếu / phản hồi', copy=False)
    homestay_payment_requested_by = fields.Many2one('res.users', string='Người đề nghị chi', readonly=True, copy=False)
    homestay_payment_approved_by = fields.Many2one('res.users', string='Người duyệt chi', readonly=True, copy=False)
    homestay_payment_approved_at = fields.Datetime(string='Duyệt chi lúc', readonly=True, copy=False)
    homestay_payment_amount = fields.Monetary(string='Số tiền đề nghị chi', readonly=True, copy=False)
    homestay_can_register = fields.Boolean(compute='_compute_homestay_can_register')

    @api.depends_context('uid')
    def _compute_homestay_can_register(self):
        is_acct = self.env.user.has_group('homestay_booking.group_homestay_accountant')
        for bill in self:
            bill.homestay_can_register = is_acct

    def _compute_payment_state(self):
        super()._compute_payment_state()
        payment_stages = ('in_payment', 'paid')
        bills_to_sync = self.filtered(
            lambda bill: bill.move_type == 'in_invoice'
            and bill.homestay_payment_stage in payment_stages
            and bill.payment_state in payment_stages
            and bill.homestay_payment_stage != bill.payment_state
        )
        for stage, bills in bills_to_sync.grouped('payment_state').items():
            bills._homestay_set_payment_stage(homestay_payment_stage=stage)

    def _homestay_set_payment_stage(self, **vals):
        return super(AccountMove, self.sudo()).write(vals)

    def _homestay_ap_bills(self):
        """Toàn bộ Hóa đơn NCC (in_invoice) đều chịu kiểm soát 3-Way Matching & SoD Duyệt chi."""
        return self.filtered(lambda bill: bill.move_type == 'in_invoice')

    def _homestay_controlled_bills(self):
        return self._homestay_ap_bills()

    @api.model_create_multi
    def create(self, vals_list):
        if any(_BILL_FIELDS & vals.keys() for vals in vals_list) or any(
            'default_' + field in self.env.context for field in _BILL_FIELDS
        ):
            raise AccessError(_('Hãy xử lý đối chiếu và duyệt chi trên hóa đơn nhà cung cấp.'))
        moves = super().create(vals_list)
        ap_drafts = moves.filtered(lambda m: m.move_type == 'in_invoice' and not m.homestay_payment_stage)
        if ap_drafts:
            ap_drafts._homestay_set_payment_stage(homestay_bill_controlled=True, homestay_payment_stage='to_match')
        return moves

    def write(self, vals):
        if _BILL_FIELDS & vals.keys():
            raise AccessError(_('Hãy xử lý đối chiếu và duyệt chi trên hóa đơn nhà cung cấp.'))
        if 'matched_payment_ids' in vals and self.env.context.get('_homestay_payment') is not _PAYMENT:
            if self._homestay_ap_bills():
                raise UserError(_('Hãy ghi chi từ hóa đơn nhà cung cấp đã đối chiếu khớp.'))
        reset_candidates = self.env['account.move']
        if _DRAFT_RESET_MOVE_FIELDS & vals.keys():
            reset_candidates = self.filtered(
                lambda m: m.move_type == 'in_invoice' and m.state == 'draft'
                and m.homestay_payment_stage in ('matched', 'mismatch')
            )
        result = super().write(vals)
        if reset_candidates:
            reset_candidates._homestay_set_payment_stage(
                homestay_payment_stage='to_match',
                homestay_match_data=False,
            )
        return result

    def _homestay_lock_payment(self):
        if self.ids:
            self.flush_recordset()
            self.env.cr.execute('UPDATE account_move SET id = id WHERE id IN %s', [tuple(sorted(self.ids))])
            self.invalidate_recordset()

    def _homestay_check_accountant(self):
        if not self.env.user.has_group('homestay_booking.group_homestay_accountant'):
            raise AccessError(_('Chỉ Kế toán được đối chiếu hoặc chi trả hóa đơn NCC này.'))

    def _homestay_compare_bill(self):
        self.ensure_one()
        bill = self.sudo()
        lines = bill.invoice_line_ids.filtered(lambda line: line.display_type == 'product')
        orders = lines.purchase_line_id.order_id
        errors = []
        if not bill.ref:
            errors.append(_('Thiếu số hóa đơn nhà cung cấp (Bill Reference).'))
        if not lines:
            errors.append(_('Hóa đơn NCC chưa có dòng hàng hóa / dịch vụ.'))
        if not orders or any(not line.purchase_line_id for line in lines):
            errors.append(_('Hóa đơn NCC phải liên kết đơn mua hàng (PO) trên từng dòng hàng để đối chiếu 3 chiều.'))
        quantities = defaultdict(float)
        snapshots = []
        receipts = self.env['stock.picking'].sudo()
        price_precision = self.env['decimal.precision'].precision_get('Product Price')
        for line in lines.sorted('id'):
            po_line = line.purchase_line_id
            if not po_line:
                continue
            if po_line.product_id != line.product_id:
                errors.append(_('Dòng %s chưa khớp mặt hàng trên PO %s.') % (line.name, po_line.order_id.name))
                continue
            order = po_line.order_id
            if (
                order.state not in ('purchase', 'done')
                or order.currency_id != bill.currency_id
                or order.company_id != bill.company_id
                or order.partner_id.commercial_partner_id != bill.commercial_partner_id
            ):
                errors.append(_('PO %s chưa xác nhận hoặc khác công ty, nhà cung cấp, tiền tệ.') % order.name)
            if (
                not line.product_uom_id
                or line.product_uom_id.category_id != po_line.product_uom.category_id
                or line.quantity <= 0
            ):
                errors.append(_('Số lượng hoặc đơn vị tính của dòng %s không hợp lệ.') % line.name)
                continue
            qty = line.product_uom_id._compute_quantity(line.quantity, po_line.product_uom, round=False)
            price = po_line.product_uom._compute_price(po_line.price_unit, line.product_uom_id)
            if (
                float_compare(line.price_unit, price, precision_digits=price_precision)
                or float_compare(line.discount, po_line.discount, precision_digits=2)
                or line.tax_ids != po_line.taxes_id
            ):
                errors.append(_('Đơn giá, chiết khấu hoặc thuế của %s khác PO %s.') % (
                    line.product_id.display_name, order.name
                ))
            quantities[po_line.id] += qty
            snapshots.append([
                line.id, po_line.id, qty, line.price_unit, line.discount,
                sorted(line.tax_ids.ids), line.price_total,
            ])

        for po_line in self.env['purchase.order.line'].sudo().browse(list(quantities)):
            order = po_line.order_id
            other_lines = po_line.invoice_lines.filtered(
                lambda l: l.move_id != bill and l.move_id.state == 'posted'
            )
            already_billed = sum(
                l.product_uom_id._compute_quantity(l.quantity, po_line.product_uom, round=False)
                * (-1 if l.move_id.move_type == 'in_refund' else 1)
                for l in other_lines
            )
            if order.homestay_controlled:
                moves = po_line.move_ids.filtered(
                    lambda move: move.state == 'done' and move.location_id.usage == 'supplier'
                    and move.picking_id.homestay_inspection_result in ('accepted', 'partial')
                )
                receipts |= moves.picking_id
                accepted = sum(
                    move.product_uom._compute_quantity(move.quantity, po_line.product_uom, round=False)
                    for move in moves
                )
                available = min(accepted, po_line.qty_received, po_line.product_qty) - already_billed
            else:
                moves = po_line.move_ids.filtered(
                    lambda move: move.state == 'done' and move.location_id.usage == 'supplier'
                )
                receipts |= moves.picking_id
                if po_line.product_id.type == 'service' and not moves:
                    base_qty = po_line.product_qty if po_line.product_id.purchase_method == 'purchase' else po_line.qty_received
                else:
                    received_from_moves = sum(
                        move.product_uom._compute_quantity(move.quantity, po_line.product_uom, round=False)
                        for move in moves
                    )
                    base_qty = min(received_from_moves, po_line.qty_received, po_line.product_qty)
                available = base_qty - already_billed

            if float_compare(quantities[po_line.id], available, precision_rounding=po_line.product_uom.rounding) > 0:
                errors.append(_(
                    'SL hóa đơn của %s (%g) vượt SL đã nhập kho / được phép lập hóa đơn (%g).'
                ) % (po_line.product_id.display_name, quantities[po_line.id], max(0, available)))

        if not bill.currency_id or bill.currency_id.compare_amounts(bill.amount_total, 0) <= 0:
            errors.append(_('Tổng tiền hóa đơn NCC phải lớn hơn 0.'))
        return errors, {
            'ref': bill.ref,
            'partner': bill.commercial_partner_id.id,
            'currency': bill.currency_id.id,
            'total': bill.amount_total,
            'lines': snapshots,
            'orders': sorted(orders.ids),
            'receipts': sorted(receipts.ids),
        }

    def action_homestay_view_receipts(self):
        self.ensure_one()
        self.check_access('read')
        if not self._homestay_ap_bills():
            raise UserError(_('Chỉ áp dụng cho hóa đơn nhà cung cấp.'))
        pickings = self.sudo().invoice_line_ids.purchase_line_id.order_id.picking_ids.filtered(
            lambda p: p.location_id.usage == 'supplier'
        )
        if not pickings:
            raise UserError(_('Đơn mua hàng liên kết chưa có phiếu nhập kho.'))
        self.env['stock.picking'].browse(pickings.ids).check_access('read')
        return {
            'name': _('Phiếu nhập và biên bản kiểm hàng'),
            'type': 'ir.actions.act_window',
            'res_model': 'stock.picking',
            'view_mode': 'list,form',
            'views': [(False, 'list'), (self.env.ref('homestay_inventory_ops.view_homestay_receipt_accounting').id, 'form')],
            'context': {'create': False, 'edit': False, 'delete': False},
            'domain': [('id', 'in', pickings.ids)],
        }

    def action_homestay_match_bill(self):
        self.ensure_one()
        self.check_access('write')
        self._homestay_check_accountant()
        self._homestay_lock_payment()
        if not self._homestay_ap_bills() or self.state == 'cancel' or self.homestay_payment_stage in ('requested', 'approved', 'in_payment', 'paid'):
            raise UserError(_('Hóa đơn NCC này không ở bước đối chiếu 3 chiều.'))
        errors, data = self._homestay_compare_bill()
        self._homestay_set_payment_stage(
            homestay_bill_controlled=True,
            homestay_payment_stage='mismatch' if errors else 'matched',
            homestay_match_data=data if not errors else False,
        )
        self.sudo().with_context(mail_notify_force_send=False).message_post(
            body=_('Kết quả đối chiếu 3 chiều (PO – Receipt – Bill): %s\n%s') % (
                '\n'.join(errors) if errors else _('KHỚP (PO, Phiếu nhập kho và Hóa đơn đều hợp lệ).'),
                self.homestay_payment_note or '',
            )
        )
        return True

    def _homestay_check_matching_snapshot(self):
        self.ensure_one()
        errors, current = self._homestay_compare_bill()
        saved = self.homestay_match_data or {}
        if set(saved.get('receipts', [])).issubset(current['receipts']):
            current['receipts'] = saved.get('receipts', [])
        if errors or current != saved:
            detail = '\n'.join(errors) if errors else _('Dữ liệu chứng từ đã thay đổi sau lần đối chiếu trước.')
            raise UserError(_('Đối chiếu 3 chiều không hợp lệ. Vui lòng chạy lại "Đối chiếu ba chứng từ".\n%s') % detail)

    def action_post(self):
        ap_bills = self._homestay_ap_bills()
        for bill in ap_bills:
            if bill.homestay_payment_stage != 'matched':
                raise UserError(_(
                    'Hóa đơn NCC %s chưa khớp đối chiếu 3 chiều (PO – Phiếu nhập kho – Hóa đơn). '
                    'Vui lòng bấm "Đối chiếu ba chứng từ" và xử lý sai lệch trước khi Confirm.'
                ) % (bill.ref or bill.display_name))
            bill._homestay_check_matching_snapshot()
        return super().action_post()

    def button_cancel(self):
        result = super().button_cancel()
        ap_bills = self._homestay_ap_bills()
        if ap_bills:
            ap_bills._homestay_set_payment_stage(homestay_match_data=False)
        return result

    def action_homestay_request_payment(self):
        self.ensure_one()
        self.check_access('write')
        self._homestay_check_accountant()
        self._homestay_lock_payment()
        if self.homestay_payment_stage not in ('matched', 'rejected') or self.state != 'posted' or self.payment_state != 'not_paid':
            raise UserError(_('Chỉ lập đề nghị chi cho hóa đơn NCC đã vào sổ (posted), đã khớp 3 chiều (hoặc bị trả lại) và chưa thanh toán.'))
        self._homestay_check_matching_snapshot()
        # SoD: KHÔNG cho phép tự động duyệt chi; mọi đề nghị chi phải do Quản lý phê duyệt.
        self._homestay_set_payment_stage(
            homestay_payment_stage='requested',
            homestay_payment_amount=self.amount_residual,
            homestay_payment_requested_by=self.env.uid,
            homestay_payment_approved_at=False,
            homestay_payment_approved_by=False,
        )
        self.sudo().with_context(mail_notify_force_send=False).message_post(
            body=_('Kế toán đã gửi đề nghị phê duyệt chi số tiền %s (hạn thanh toán: %s).') % (
                f'{self.amount_residual:,.0f}',
                fields.Date.to_string(self.invoice_date_due) if self.invoice_date_due else '—',
            )
        )
        return True

    def action_homestay_approve_payment(self):
        return self._homestay_decide_payment(approve=True)

    def action_homestay_reject_payment(self):
        return self._homestay_decide_payment(approve=False)

    def _homestay_decide_payment(self, approve):
        self.ensure_one()
        self.check_access('write')
        if not self.env.user.has_group('homestay_booking.group_homestay_manager'):
            raise AccessError(_('Chỉ Quản lý mới được duyệt hoặc từ chối đề nghị chi.'))
        self._homestay_lock_payment()
        if self.homestay_payment_stage != 'requested':
            raise UserError(_('Chỉ xử lý được đề nghị chi đang ở trạng thái chờ duyệt.'))
        if self.homestay_payment_requested_by == self.env.user:
            raise UserError(_('Kiểm soát nội bộ (SoD): Người lập đề nghị chi không được tự phê duyệt.'))
        if approve:
            self._homestay_check_matching_snapshot()
            if self.state != 'posted' or self.currency_id.compare_amounts(self.amount_residual, self.homestay_payment_amount):
                raise UserError(_('Số dư phải trả đã thay đổi, cần lập lại đề nghị chi.'))
        elif not (self.homestay_payment_note or '').strip():
            raise UserError(_('Bắt buộc nhập lý do từ chối trong ô "Ghi chú đối chiếu / phản hồi".'))
        self._homestay_set_payment_stage(
            homestay_payment_stage='approved' if approve else 'rejected',
            homestay_payment_approved_by=self.env.uid,
            homestay_payment_approved_at=fields.Datetime.now(),
        )
        label = _('PHÊ DUYỆT') if approve else _('TỪ CHỐI')
        self.sudo().with_context(mail_notify_force_send=False).message_post(
            body=_('Quản lý đã %s đề nghị chi. %s') % (label, self.homestay_payment_note or '')
        )
        return True

    def action_homestay_reopen_matching(self):
        self.ensure_one()
        self.check_access('write')
        self._homestay_check_accountant()
        self._homestay_lock_payment()
        if not self._homestay_ap_bills() or self.homestay_payment_stage in (False, 'in_payment', 'paid') or not (self.homestay_payment_note or '').strip():
            raise UserError(_('Hãy ghi lý do mở lại đối chiếu của hóa đơn chưa thanh toán.'))
        self.sudo().with_context(mail_notify_force_send=False).message_post(
            body=_('Mở lại đối chiếu: %s') % self.homestay_payment_note
        )
        return self._homestay_set_payment_stage(
            homestay_payment_stage='to_match',
            homestay_match_data=False,
            homestay_payment_approved_by=False,
            homestay_payment_approved_at=False,
        )

    def _homestay_check_payment_ready(self):
        self._homestay_check_accountant()
        self.check_access('write')
        self._homestay_lock_payment()
        for bill in self:
            if bill.homestay_payment_stage != 'approved' or bill.state != 'posted' or bill.payment_state != 'not_paid':
                raise UserError(_(
                    'Chặn kiểm soát nội bộ (SoD): Hóa đơn NCC %s chưa được Quản lý phê duyệt chi. '
                    'Không thể thực hiện Register Payment.'
                ) % (bill.ref or bill.display_name))
            bill._homestay_check_matching_snapshot()
            if bill.currency_id.compare_amounts(bill.homestay_payment_amount, bill.amount_residual):
                raise UserError(_('Số tiền phải trả đã thay đổi sau khi duyệt chi.'))

    def action_register_payment(self):
        bills = self._homestay_ap_bills()
        if bills:
            bills._homestay_check_payment_ready()
        return super().action_register_payment()


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    def _mark_and_reset_homestay_bills(self):
        ap_drafts = self.move_id.filtered(lambda b: b.move_type == 'in_invoice')
        to_mark = ap_drafts.filtered(lambda b: not b.homestay_bill_controlled)
        if to_mark:
            to_mark._homestay_set_payment_stage(homestay_bill_controlled=True)
        to_reset = ap_drafts.filtered(
            lambda b: b.state == 'draft' and b.homestay_payment_stage in ('matched', 'mismatch')
        )
        if to_reset:
            to_reset._homestay_set_payment_stage(
                homestay_payment_stage='to_match',
                homestay_match_data=False,
            )

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._mark_and_reset_homestay_bills()
        return lines

    def write(self, vals):
        should_reset = bool(_DRAFT_RESET_LINE_FIELDS & vals.keys())
        if should_reset:
            self._mark_and_reset_homestay_bills()
        result = super().write(vals)
        if should_reset or 'move_id' in vals:
            self._mark_and_reset_homestay_bills()
        return result

    def unlink(self):
        self._mark_and_reset_homestay_bills()
        return super().unlink()


class AccountPaymentRegister(models.TransientModel):
    _inherit = 'account.payment.register'

    def _create_payments(self):
        self.ensure_one()
        bills = self.line_ids.move_id._homestay_ap_bills()
        if not bills:
            return super()._create_payments()
        bills._homestay_check_payment_ready()
        if (
            len(bills) != 1
            or self.line_ids.move_id != bills
            or self.currency_id != bills.currency_id
            or self.currency_id.compare_amounts(self.amount, bills.homestay_payment_amount)
        ):
            raise UserError(_('Đề nghị chi áp dụng cho một hóa đơn NCC, đúng tiền tệ và toàn bộ số tiền được duyệt.'))
        payments = super(AccountPaymentRegister, self.with_context(_homestay_payment=_PAYMENT))._create_payments()
        if not payments:
            raise UserError(_('Odoo chưa ghi nhận được thanh toán.'))
        bills.invalidate_recordset(['payment_state', 'amount_residual'])
        bills._compute_payment_state()
        for bill in bills:
            new_stage = 'in_payment' if bill.payment_state == 'in_payment' else 'paid'
            bill._homestay_set_payment_stage(homestay_payment_stage=new_stage)
        return payments

    def _reconcile_payments(self, to_process, edit_mode=False):
        if self.env.context.get('_homestay_payment') is _PAYMENT:
            to_process = [
                {**vals, 'to_reconcile': vals['to_reconcile'].with_context(_homestay_payment=_PAYMENT)}
                for vals in to_process
            ]
        return super()._reconcile_payments(to_process, edit_mode=edit_mode)


class AccountPartialReconcile(models.Model):
    _inherit = 'account.partial.reconcile'

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.context.get('_homestay_payment') is not _PAYMENT:
            line_ids = {vals[key] for vals in vals_list for key in ('debit_move_id', 'credit_move_id') if vals.get(key)}
            bills = self.env['account.move.line'].sudo().browse(line_ids).move_id._homestay_ap_bills()
            if bills:
                raise UserError(_('Đối soát công nợ qua khoản chi ghi nhận từ hóa đơn đã đối chiếu.'))
        return super().create(vals_list)


class AccountPayment(models.Model):
    _inherit = 'account.payment'

    def _check_homestay_bill_link(self):
        if self.env.context.get('_homestay_payment') is not _PAYMENT and self.invoice_ids._homestay_ap_bills():
            raise UserError(_('Hãy ghi chi từ hóa đơn nhà cung cấp đã đối chiếu khớp.'))

    @api.model_create_multi
    def create(self, vals_list):
        payments = super().create(vals_list)
        payments._check_homestay_bill_link()
        return payments

    def write(self, vals):
        result = super().write(vals)
        if 'invoice_ids' in vals:
            self._check_homestay_bill_link()
        return result
