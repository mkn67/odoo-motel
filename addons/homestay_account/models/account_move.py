from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError


_INTERNAL_PAYMENT_CTX = '_homestay_reception_payment'


def is_pure_reception(env):
    """True nếu user là Lễ tân thuần (không đồng thời là Kế toán, Quản lý hay superuser)."""
    if env.su:
        return False
    user = env.user
    return (
        user.has_group('homestay_booking.group_homestay_reception')
        and not user.has_group('homestay_booking.group_homestay_accountant')
        and not user.has_group('homestay_booking.group_homestay_manager')
    )


class AccountMove(models.Model):
    _inherit = 'account.move'

    homestay_is_pure_reception = fields.Boolean(compute='_compute_homestay_is_pure_reception')

    @api.depends_context('uid')
    def _compute_homestay_is_pure_reception(self):
        flag = is_pure_reception(self.env)
        for move in self:
            move.homestay_is_pure_reception = flag

    def _check_reception_move_scope(self, operation='thao tác'):
        if not is_pure_reception(self.env) or self.env.context.get(_INTERNAL_PAYMENT_CTX):
            return
        forbidden = self.filtered(lambda m: m.move_type != 'out_invoice')
        if forbidden:
            raise AccessError(_('Lễ tân chỉ được %s trên Hóa đơn bán (out_invoice).') % operation)

    @api.model_create_multi
    def create(self, vals_list):
        if is_pure_reception(self.env) and not self.env.context.get(_INTERNAL_PAYMENT_CTX):
            for vals in vals_list:
                move_type = vals.get('move_type', self.env.context.get('default_move_type', 'entry'))
                if move_type != 'out_invoice':
                    raise AccessError(_('Lễ tân không được tạo chứng từ kế toán loại %s.') % move_type)
        return super().create(vals_list)

    def write(self, vals):
        self._check_reception_move_scope('chỉnh sửa')
        result = super().write(vals)
        if 'state' in vals:
            self._homestay_try_auto_done()
        return result

    def _homestay_try_auto_done(self):
        if self.env.context.get('_homestay_skip_auto_done'):
            return True
        if 'homestay_booking_id' in self._fields:
            bookings = self.mapped('homestay_booking_id').sudo()
            bookings._try_notify_housekeeping_cleaning()
            bookings._try_auto_done()
        return True

    def unlink(self):
        if is_pure_reception(self.env):
            raise AccessError(_('Lễ tân không được xóa hóa đơn hoặc bút toán kế toán.'))
        return super().unlink()

    def action_post(self):
        if is_pure_reception(self.env):
            self._check_reception_move_scope('xác nhận (Confirm)')
            self.check_access('write')
            # Odoo core _post() kiểm tra cứng account.group_account_invoice;
            # sau khi đã kiểm tra chặt scope out_invoice + quyền write, gọi sudo() (giữ nguyên env.uid).
            res = super(AccountMove, self.sudo()).action_post()
        else:
            res = super().action_post()
        # Tự động đối trừ các khoản thu trước qua Portal/Wizard (chưa gắn account.payment)
        # ngay khi Hóa đơn bán được Confirm để tránh thu trùng tiền lần 2.
        if not self.env.context.get('_homestay_skip_auto_sync'):
            out_invs = self.filtered(
                lambda m: m.move_type == 'out_invoice' and m.state == 'posted' and m.homestay_booking_id
            )
            for inv in out_invs:
                booking = inv.homestay_booking_id.sudo()
                pending = booking._receipts_to_reconcile().filtered(lambda p: not p.account_payment_id)
                if pending and inv.currency_id.compare_amounts(sum(pending.mapped('amount')), inv.amount_residual) <= 0:
                    booking.with_context(_homestay_skip_auto_sync=True).action_sync_receipts()
        self._homestay_try_auto_done()
        return res

    def button_draft(self):
        if is_pure_reception(self.env):
            raise AccessError(_('Chỉ Kế toán hoặc Quản lý được đặt lại hóa đơn về Nháp.'))
        return super().button_draft()

    def button_cancel(self):
        if is_pure_reception(self.env):
            forbidden = self.filtered(lambda m: m.move_type != 'out_invoice' or m.state != 'draft')
            if forbidden:
                raise AccessError(_('Lễ tân chỉ được hủy Hóa đơn bán đang ở trạng thái Nháp.'))
        return super().button_cancel()

    def action_reverse(self):
        if is_pure_reception(self.env):
            raise AccessError(_('Chỉ Kế toán hoặc Quản lý được lập Hóa đơn điều chỉnh / giảm trừ.'))
        return super().action_reverse()

    @api.model
    def _get_invoice_in_payment_state(self):
        """Bật trạng thái chuẩn 'in_payment' trên Odoo 18 Community (giống account_accountant)
        để tách rõ 'in_payment' (treo TK trung gian 1131/1132) và 'paid' (đã đối soát quỹ/NH)."""
        return 'in_payment'


class AccountPaymentRegister(models.TransientModel):
    _inherit = 'account.payment.register'

    def _create_payments(self):
        self.ensure_one()
        if is_pure_reception(self.env):
            if self.payment_type != 'inbound':
                raise AccessError(_('Lễ tân chỉ được ghi nhận Phiếu thu từ khách hàng.'))
            moves = self.line_ids.move_id
            if not moves or any(m.move_type != 'out_invoice' for m in moves):
                raise AccessError(_('Lễ tân chỉ được thu tiền cho Hóa đơn bán (out_invoice).'))
            checkout_invoices = moves.filtered('homestay_booking_id')
            if checkout_invoices:
                if len(checkout_invoices) != 1 or len(moves) != 1:
                    raise UserError(_('Hãy thu tiền từng hóa đơn trả phòng một.'))
                invoice = checkout_invoices[0]
                if self.currency_id != invoice.currency_id or self.currency_id.compare_amounts(
                    self.amount, invoice.amount_residual
                ) != 0:
                    raise UserError(_('Thanh toán trả phòng phải thu đủ 100%% số tiền còn lại trên hóa đơn (%s %s).') % (
                        f'{invoice.amount_residual:,.0f}', invoice.currency_id.symbol or invoice.currency_id.name
                    ))
            return super(
                AccountPaymentRegister,
                self.sudo().with_context(**{_INTERNAL_PAYMENT_CTX: True}),
            )._create_payments()
        return super()._create_payments()


class AccountPayment(models.Model):
    _inherit = 'account.payment'

    homestay_handover_id = fields.Many2one(
        'homestay.cash.handover', string='Bảng kê nộp quỹ', copy=False, readonly=True, index=True,
    )
    homestay_reconcile_statement_line_id = fields.Many2one(
        'account.bank.statement.line', string='Dòng sao kê đối soát', copy=False, readonly=True,
    )

    @api.model_create_multi
    def create(self, vals_list):
        if is_pure_reception(self.env):
            for vals in vals_list:
                ptype = vals.get('payment_type', self.env.context.get('default_payment_type', 'inbound'))
                if ptype != 'inbound':
                    raise AccessError(_('Lễ tân chỉ được tạo Phiếu thu tiền khách hàng (inbound).'))
        return super().create(vals_list)

    def write(self, vals):
        if is_pure_reception(self.env) and not self.env.context.get(_INTERNAL_PAYMENT_CTX):
            if any(p.payment_type != 'inbound' for p in self) or (
                'payment_type' in vals and vals['payment_type'] != 'inbound'
            ):
                raise AccessError(_('Lễ tân chỉ được thao tác Phiếu thu khách hàng (inbound).'))
        result = super().write(vals)
        if (
            set(vals) & {'state', 'is_matched', 'is_reconciled', 'invoice_ids'}
            and not self.env.context.get('_homestay_skip_auto_done')
        ):
            self.reconciled_invoice_ids.mapped('homestay_booking_id').sudo()._try_auto_done()
        return result

    def _homestay_check_reconcile_permission(self):
        if self.env.su:
            return
        if not self.env.user.has_group('homestay_booking.group_homestay_accountant'):
            raise AccessError(_('Chỉ Kế toán mới được thực hiện đối soát quỹ / ngân hàng.'))

    def _homestay_reconcile_with_statement(self, statement_date, reference, statement=False):
        """Đối soát payment đang treo ở TK trung gian (1131/1132) bằng dòng sao kê NH/Quỹ."""
        self._homestay_check_reconcile_permission()
        StatementLine = self.env['account.bank.statement.line']
        for payment in self:
            if payment.state != 'in_process' or payment.is_matched:
                raise UserError(_('Khoản thanh toán %s không ở trạng thái chờ đối soát (in_process).') % payment.display_name)
            if not payment.move_id or payment.move_id.state != 'posted':
                raise UserError(_('Bút toán thanh toán %s chưa được ghi sổ.') % payment.display_name)
            liquidity_lines, _counterpart, _writeoff = payment._seek_for_lines()
            outstanding_lines = liquidity_lines.filtered(lambda l: l.account_id.reconcile and not l.reconciled)
            if len(outstanding_lines) != 1:
                raise UserError(_(
                    'Khoản thanh toán %s chưa có đúng một dòng tài khoản trung gian (1131/1132) để đối soát. '
                    'Kiểm tra cấu hình phương thức thanh toán trên sổ %s.'
                ) % (payment.display_name, payment.journal_id.display_name))
            outstanding_line = outstanding_lines[0]
            journal = payment.journal_id
            if not journal.suspense_account_id:
                raise UserError(_('Sổ %s chưa cấu hình tài khoản treo (Bank Suspense Account).') % journal.display_name)
            signed_amount = payment.amount if payment.payment_type == 'inbound' else -payment.amount
            ref_text = reference or payment.name
            st_line_vals = {
                'date': statement_date,
                'payment_ref': ref_text,
                'partner_id': payment.partner_id.id,
                'amount': signed_amount,
                'journal_id': journal.id,
            }
            if statement:
                st_line_vals['statement_id'] = statement.id
            receipt = self.env['homestay.payment'].sudo().search([('account_payment_id', '=', payment.id)], limit=1)
            previous_line = receipt._homestay_reference_statement_line() if receipt else StatementLine
            if previous_line:
                st_line = StatementLine.browse(previous_line.id)
                st_line.check_access('write')
                if (st_line.is_reconciled or st_line.journal_id != journal or st_line.move_id.state != 'posted'
                        or st_line.currency_id != payment.currency_id
                        or payment.currency_id.compare_amounts(st_line.amount, signed_amount)):
                    raise UserError(_('Dòng sao kê đã xác minh không còn khớp khoản thanh toán.'))
                ref_text = st_line.payment_ref
            else:
                st_line = StatementLine.with_company(payment.company_id).create(st_line_vals)
            st_move = st_line.move_id.with_context(skip_account_move_synchronization=True)
            suspense_line = st_move.line_ids.filtered(lambda l: l.account_id == journal.suspense_account_id)
            if len(suspense_line) != 1:
                raise UserError(_('Không tìm thấy dòng tài khoản treo trên bút toán sao kê %s.') % st_move.display_name)
            st_move.button_draft()
            suspense_line.write({
                'account_id': outstanding_line.account_id.id,
                'partner_id': payment.partner_id.id,
                'name': ref_text,
            })
            st_move.action_post()
            counterpart_line = st_move.line_ids.filtered(
                lambda l: l.account_id == outstanding_line.account_id and not l.reconciled
            )
            if len(counterpart_line) != 1:
                raise UserError(_('Không tìm thấy dòng đối ứng tài khoản trung gian sau khi ghi sổ sao kê.'))
            (counterpart_line + outstanding_line).reconcile()
            payment.write({'homestay_reconcile_statement_line_id': st_line.id})

            # Làm mới trạng thái thanh toán & hóa đơn/bill liên quan
            payment.invalidate_recordset(['is_matched', 'is_reconciled', 'state'])
            payment.flush_recordset()
            linked_invoices = payment.reconciled_invoice_ids | payment.reconciled_bill_ids
            linked_invoices.invalidate_recordset(['payment_state', 'amount_residual'])
            linked_invoices._compute_payment_state()
            if not payment.is_matched or payment.state != 'paid':
                raise UserError(_('Đối soát sao kê chưa chuyển được thanh toán %s sang Paid.') % payment.display_name)
            linked_invoices.mapped('homestay_booking_id').sudo()._try_auto_done()
            # Cập nhật stage trên Vendor Bill (nếu homestay_inventory_ops đã cài)
            if 'homestay_payment_stage' in linked_invoices._fields:
                paid_bills = payment.reconciled_bill_ids.filtered(
                    lambda b: b.payment_state == 'paid' and b.homestay_payment_stage == 'in_payment'
                )
                if paid_bills:
                    paid_bills._homestay_set_payment_stage(homestay_payment_stage='paid')
        return True

    def action_open_homestay_reconcile_wizard(self):
        self._homestay_check_reconcile_permission()
        pending = self.filtered(lambda p: p.state == 'in_process' and not p.is_matched)
        if not pending:
            raise UserError(_('Không có khoản thanh toán nào ở trạng thái chờ đối soát (in_process).'))
        if len(pending.journal_id) != 1:
            raise UserError(_('Hãy chọn các khoản thanh toán thuộc cùng một sổ quỹ / ngân hàng.'))
        return {
            'name': _('Đối soát sao kê Ngân hàng / Quỹ'),
            'type': 'ir.actions.act_window',
            'res_model': 'homestay.reconciliation.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_payment_ids': [(6, 0, pending.ids)],
                'default_journal_id': pending.journal_id.id,
            },
        }


class AccountPartialReconcile(models.Model):
    _inherit = 'account.partial.reconcile'

    @api.model_create_multi
    def create(self, vals_list):
        reconciles = super().create(vals_list)
        line_ids = {
            vals[key]
            for vals in vals_list
            for key in ('debit_move_id', 'credit_move_id')
            if vals.get(key)
        }
        moves = self.env['account.move.line'].sudo().browse(sorted(line_ids)).move_id
        if not self.env.context.get('_homestay_skip_auto_done'):
            moves._homestay_try_auto_done()
        return reconciles

    def unlink(self):
        moves = (self.debit_move_id.move_id | self.credit_move_id.move_id).sudo()
        result = super().unlink()
        if not self.env.context.get('_homestay_skip_auto_done'):
            moves._homestay_try_auto_done()
        return result
