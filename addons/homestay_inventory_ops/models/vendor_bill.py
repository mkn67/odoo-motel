from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import float_compare


_PAYMENT = object()
_BILL_FIELDS = {'homestay_payment_stage', 'homestay_match_data', 'homestay_payment_requested_by',
                'homestay_payment_approved_by', 'homestay_payment_amount', 'homestay_payment_approved_at',
                'homestay_bill_controlled'}


class AccountMove(models.Model):
    _inherit = 'account.move'

    homestay_bill_controlled = fields.Boolean(readonly=True, copy=False)
    homestay_payment_stage = fields.Selection([
        ('mismatch', 'Chờ nhà cung cấp sửa'), ('matched', 'Đã khớp chứng từ'),
        ('requested', 'Chờ duyệt đề nghị chi'), ('approved', 'Đã duyệt đề nghị chi'),
        ('rejected', 'Từ chối đề nghị chi'), ('paid', 'Đã ghi nhận thanh toán'),
    ], string='Đối chiếu và duyệt chi', readonly=True, copy=False, tracking=True)
    homestay_match_data = fields.Json(readonly=True, copy=False)
    homestay_payment_note = fields.Text(string='Ghi chú đối chiếu / phản hồi', copy=False)
    homestay_payment_requested_by = fields.Many2one('res.users', string='Người đề nghị chi', readonly=True, copy=False)
    homestay_payment_approved_by = fields.Many2one('res.users', string='Người duyệt chi', readonly=True, copy=False)
    homestay_payment_approved_at = fields.Datetime(string='Duyệt chi lúc', readonly=True, copy=False)
    homestay_payment_amount = fields.Monetary(string='Số tiền đề nghị chi', readonly=True, copy=False)
    homestay_can_register = fields.Boolean(compute='_compute_homestay_can_register')

    @api.depends_context('uid')
    def _compute_homestay_can_register(self):
        self.homestay_can_register = self.env.user.has_group('homestay_booking.group_homestay_accountant')

    def _homestay_set_payment_stage(self, **vals):
        return super().write(vals)

    @api.model_create_multi
    def create(self, vals_list):
        if any(_BILL_FIELDS & vals.keys() for vals in vals_list) or any(
            'default_' + field in self.env.context for field in _BILL_FIELDS
        ):
            raise AccessError(_('Hãy xử lý đối chiếu và duyệt chi trên hóa đơn nhà cung cấp.'))
        return super().create(vals_list)

    def write(self, vals):
        if _BILL_FIELDS & vals.keys():
            raise AccessError(_('Hãy xử lý đối chiếu và duyệt chi trên hóa đơn nhà cung cấp.'))
        if 'matched_payment_ids' in vals and self.env.context.get('_homestay_payment') is not _PAYMENT:
            if self._homestay_controlled_bills():
                raise UserError(_('Hãy thanh toán hóa đơn qua đề nghị chi đã được duyệt.'))
        return super().write(vals)

    def _homestay_controlled_bills(self):
        return self.filtered(lambda bill: bill.move_type == 'in_invoice' and (
            bill.homestay_bill_controlled
            or any(bill.sudo().invoice_line_ids.purchase_line_id.order_id.mapped('homestay_controlled'))
        ))

    def _homestay_lock_payment(self):
        if self.ids:
            self.flush_recordset()
            self.env.cr.execute('UPDATE account_move SET id = id WHERE id IN %s', [tuple(sorted(self.ids))])
            self.invalidate_recordset()

    def _homestay_check_accountant(self):
        if not self.env.user.has_group('homestay_booking.group_homestay_accountant'):
            raise AccessError(_('Chỉ Kế toán được đối chiếu hoặc chi trả hóa đơn này.'))

    def _homestay_compare_bill(self):
        self.ensure_one()
        bill = self.sudo()
        lines = bill.invoice_line_ids.filtered(lambda line: line.display_type == 'product')
        orders = lines.purchase_line_id.order_id
        errors = []
        if not bill.ref or not lines or not orders or not all(orders.mapped('homestay_controlled')):
            errors.append(_('Thiếu số hóa đơn NCC, dòng hàng hoặc PO thuộc quy trình mua.'))
        quantities = defaultdict(float)
        snapshots = []
        receipts = self.env['stock.picking'].sudo()
        for line in lines.sorted('id'):
            po_line = line.purchase_line_id
            if not po_line or not po_line.order_id.homestay_controlled or po_line.product_id != line.product_id:
                errors.append(_('Dòng %s chưa khớp với mặt hàng trên PO.') % line.name)
                continue
            order = po_line.order_id
            if (order.state not in ('purchase', 'done') or order.currency_id != bill.currency_id
                or order.company_id != bill.company_id or order.partner_id.commercial_partner_id != bill.commercial_partner_id):
                errors.append(_('PO %s chưa xác nhận hoặc khác công ty, nhà cung cấp, tiền tệ.') % order.name)
            if not line.product_uom_id or line.product_uom_id.category_id != po_line.product_uom.category_id or line.quantity <= 0:
                errors.append(_('Số lượng hoặc đơn vị của dòng %s không hợp lệ.') % line.name)
                continue
            qty = line.product_uom_id._compute_quantity(line.quantity, po_line.product_uom, round=False)
            price = po_line.product_uom._compute_price(po_line.price_unit, line.product_uom_id)
            if (float_compare(line.price_unit, price, precision_digits=self.env['decimal.precision'].precision_get('Product Price'))
                or float_compare(line.discount, po_line.discount, precision_digits=2) or line.tax_ids != po_line.taxes_id):
                errors.append(_('Đơn giá, chiết khấu hoặc thuế của %s khác PO.') % line.product_id.display_name)
            quantities[po_line.id] += qty
            snapshots.append([line.id, po_line.id, qty, line.price_unit, line.discount, sorted(line.tax_ids.ids), line.price_total])
        for po_line in self.env['purchase.order.line'].sudo().browse(list(quantities)):
            moves = po_line.move_ids.filtered(lambda move: move.state == 'done' and move.location_id.usage == 'supplier'
                and move.picking_id.homestay_inspection_result in ('accepted', 'partial'))
            receipts |= moves.picking_id
            accepted = sum(move.product_uom._compute_quantity(move.quantity, po_line.product_uom, round=False) for move in moves)
            other_lines = po_line.invoice_lines.filtered(lambda line: line.move_id != bill and line.move_id.state == 'posted')
            already_billed = sum(
                line.product_uom_id._compute_quantity(line.quantity, po_line.product_uom, round=False)
                * (-1 if line.move_id.move_type == 'in_refund' else 1) for line in other_lines
            )
            available = min(accepted, po_line.qty_received, po_line.product_qty) - already_billed
            if float_compare(quantities[po_line.id], available, precision_rounding=po_line.product_uom.rounding) > 0:
                errors.append(_('SL hóa đơn của %s vượt số nhập đạt còn được lập hóa đơn (%g).') %
                              (po_line.product_id.display_name, max(0, available)))
        if not bill.currency_id or bill.currency_id.compare_amounts(bill.amount_total, 0) <= 0:
            errors.append(_('Tổng tiền hóa đơn phải lớn hơn 0.'))
        return errors, {
            'ref': bill.ref, 'partner': bill.commercial_partner_id.id, 'currency': bill.currency_id.id,
            'total': bill.amount_total, 'lines': snapshots, 'orders': sorted(orders.ids),
            'receipts': sorted(receipts.ids),
        }

    def action_homestay_view_receipts(self):
        self.ensure_one()
        self.check_access('read')
        if not self._homestay_controlled_bills():
            raise UserError(_('Hóa đơn không có hồ sơ nhận hàng thuộc quy trình.'))
        pickings = self.sudo().invoice_line_ids.purchase_line_id.order_id.picking_ids.filtered('homestay_inspection_required')
        self.env['stock.picking'].browse(pickings.ids).check_access('read')
        return {'name': _('Phiếu nhập và biên bản kiểm hàng'), 'type': 'ir.actions.act_window',
                'res_model': 'stock.picking', 'view_mode': 'list,form',
                'views': [(False, 'list'), (self.env.ref('homestay_inventory_ops.view_homestay_receipt_accounting').id, 'form')],
                'context': {'create': False, 'edit': False, 'delete': False},
                'domain': [('id', 'in', pickings.ids)]}

    def action_homestay_match_bill(self):
        self.ensure_one()
        self.check_access('write')
        self._homestay_check_accountant()
        self._homestay_lock_payment()
        if not self._homestay_controlled_bills() or self.state == 'cancel' or self.homestay_payment_stage in ('requested', 'approved', 'paid'):
            raise UserError(_('Hóa đơn này không ở bước đối chiếu.'))
        if self.homestay_payment_stage == 'mismatch' and not self.homestay_payment_note:
            raise UserError(_('Hãy ghi phản hồi hoặc chứng từ nhà cung cấp đã sửa.'))
        errors, data = self._homestay_compare_bill()
        self._homestay_set_payment_stage(
            homestay_bill_controlled=True, homestay_payment_stage='mismatch' if errors else 'matched',
            homestay_match_data=data if not errors else False,
        )
        self.sudo().with_context(mail_notify_force_send=False).message_post(body=_('Đối chiếu: %s\n%s') % (
            '\n'.join(errors) if errors else _('PO, phiếu nhập đã xác thực và hóa đơn khớp.'), self.homestay_payment_note or '',
        ))
        return True

    def _homestay_check_matching_snapshot(self):
        self.ensure_one()
        errors, current = self._homestay_compare_bill()
        saved = self.homestay_match_data or {}
        # Additional inspected receipts do not invalidate the quantities already matched.
        if set(saved.get('receipts', [])).issubset(current['receipts']):
            current['receipts'] = saved.get('receipts', [])
        if errors or current != saved:
            raise UserError(_('Chứng từ đã thay đổi. Hãy mở lại và đối chiếu trước khi duyệt hoặc chi.'))

    def action_homestay_request_payment(self):
        self.ensure_one()
        self.check_access('write')
        self._homestay_check_accountant()
        self._homestay_lock_payment()
        if self.homestay_payment_stage != 'matched' or self.state != 'posted' or self.payment_state != 'not_paid':
            raise UserError(_('Chỉ lập đề nghị chi cho hóa đơn đã vào sổ, khớp và chưa thanh toán.'))
        self._homestay_check_matching_snapshot()
        threshold = self._homestay_ap_threshold()
        auto_approve = threshold > 0 and self.currency_id.compare_amounts(self.amount_residual, threshold) <= 0
        self._homestay_set_payment_stage(
            homestay_payment_stage='approved' if auto_approve else 'requested',
            homestay_payment_amount=self.amount_residual,
            homestay_payment_requested_by=self.env.uid,
            homestay_payment_approved_at=fields.Datetime.now() if auto_approve else False,
            homestay_payment_approved_by=self.env.uid if auto_approve else False,
        )
        if auto_approve:
            self.sudo().with_context(mail_notify_force_send=False).message_post(body=_(
                'Hóa đơn %.2f ≤ hạn mức phê duyệt %.2f nên được duyệt chi tự động (3 chứng từ đã khớp).'
            ) % (self.amount_residual, threshold))
        return True

    def _homestay_ap_threshold(self):
        company = self.company_id or self.env.company
        value = self.env['ir.config_parameter'].sudo().get_param('homestay.ap_approval_threshold')
        try:
            return float(value or 0)
        except ValueError:
            return 0.0

    def action_homestay_approve_payment(self):
        return self._homestay_decide_payment(approve=True)

    def action_homestay_reject_payment(self):
        return self._homestay_decide_payment(approve=False)

    def _homestay_decide_payment(self, approve):
        self.ensure_one()
        self.check_access('write')
        if not self.env.user.has_group('homestay_booking.group_homestay_manager'):
            raise AccessError(_('Chỉ Quản lý được duyệt hoặc từ chối đề nghị chi.'))
        self._homestay_lock_payment()
        if self.homestay_payment_stage != 'requested' or self.homestay_payment_requested_by == self.env.user:
            raise UserError(_('Đề nghị phải chờ duyệt và do người khác lập.'))
        if approve:
            self._homestay_check_matching_snapshot()
            if self.state != 'posted' or self.currency_id.compare_amounts(self.amount_residual, self.homestay_payment_amount):
                raise UserError(_('Số dư phải trả đã thay đổi, cần lập lại đề nghị.'))
        elif not self.homestay_payment_note:
            raise UserError(_('Hãy nhập lý do từ chối đề nghị chi.'))
        self._homestay_set_payment_stage(homestay_payment_stage='approved' if approve else 'rejected',
            homestay_payment_approved_by=self.env.uid, homestay_payment_approved_at=fields.Datetime.now())
        self.sudo().with_context(mail_notify_force_send=False).message_post(body=_('Quản lý đã xử lý đề nghị chi. %s') % (self.homestay_payment_note or ''))
        return True

    def action_homestay_reopen_matching(self):
        self.ensure_one()
        self.check_access('write')
        self._homestay_check_accountant()
        self._homestay_lock_payment()
        if not self._homestay_controlled_bills() or self.homestay_payment_stage in (False, 'paid') or not self.homestay_payment_note:
            raise UserError(_('Hãy ghi lý do mở lại đối chiếu của hóa đơn chưa ghi nhận thanh toán.'))
        self.sudo().with_context(mail_notify_force_send=False).message_post(body=_('Mở lại đối chiếu: %s') % self.homestay_payment_note)
        return self._homestay_set_payment_stage(homestay_payment_stage='mismatch', homestay_match_data=False,
                                                homestay_payment_approved_by=False, homestay_payment_approved_at=False)

    def _homestay_check_payment_ready(self):
        self._homestay_check_accountant()
        self._homestay_lock_payment()
        for bill in self:
            if bill.homestay_payment_stage != 'approved' or bill.state != 'posted' or bill.payment_state != 'not_paid':
                raise UserError(_('Phải được quản lý duyệt đề nghị chi trước khi thanh toán.'))
            bill._homestay_check_matching_snapshot()
            if bill.currency_id.compare_amounts(bill.homestay_payment_amount, bill.amount_residual):
                raise UserError(_('Số tiền phải trả đã thay đổi sau khi duyệt.'))

    def action_register_payment(self):
        bills = self._homestay_controlled_bills()
        if bills:
            bills._homestay_check_payment_ready()
        return super().action_register_payment()


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    def _mark_homestay_bills(self):
        self.move_id._homestay_controlled_bills().filtered(
            lambda bill: not bill.homestay_bill_controlled
        )._homestay_set_payment_stage(homestay_bill_controlled=True)

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines.filtered('purchase_line_id')._mark_homestay_bills()
        return lines

    def write(self, vals):
        if {'purchase_line_id', 'move_id'} & vals.keys():
            self.filtered('purchase_line_id')._mark_homestay_bills()
        result = super().write(vals)
        if {'purchase_line_id', 'move_id'} & vals.keys():
            self.filtered('purchase_line_id')._mark_homestay_bills()
        return result

    def unlink(self):
        self.filtered('purchase_line_id')._mark_homestay_bills()
        return super().unlink()


class AccountPaymentRegister(models.TransientModel):
    _inherit = 'account.payment.register'

    def _create_payments(self):
        self.ensure_one()
        bills = self.line_ids.move_id._homestay_controlled_bills()
        if not bills:
            return super()._create_payments()
        bills._homestay_check_payment_ready()
        if (len(bills) != 1 or self.line_ids.move_id != bills or self.currency_id != bills.currency_id
            or self.currency_id.compare_amounts(self.amount, bills.homestay_payment_amount)):
            raise UserError(_('Đề nghị chi áp dụng cho một hóa đơn, đúng tiền tệ và toàn bộ số tiền được duyệt.'))
        payments = super(AccountPaymentRegister, self.with_context(_homestay_payment=_PAYMENT))._create_payments()
        if not payments:
            raise UserError(_('Odoo chưa ghi nhận được thanh toán.'))
        bills._homestay_set_payment_stage(homestay_payment_stage='paid')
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
            bills = self.env['account.move.line'].sudo().browse(line_ids).move_id._homestay_controlled_bills()
            if bills:
                raise UserError(_('Đối soát công nợ hóa đơn này qua thanh toán của đề nghị chi đã duyệt.'))
        return super().create(vals_list)


class AccountPayment(models.Model):
    _inherit = 'account.payment'

    def _check_homestay_bill_link(self):
        if self.env.context.get('_homestay_payment') is not _PAYMENT and self.invoice_ids._homestay_controlled_bills():
            raise UserError(_('Không thể gắn thanh toán trực tiếp vào hóa đơn có đề nghị chi.'))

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
