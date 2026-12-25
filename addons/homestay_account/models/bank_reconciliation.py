from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError


class HomestayReconciliationWizard(models.TransientModel):
    _name = 'homestay.reconciliation.wizard'
    _description = 'Wizard đối soát sao kê Ngân hàng / Quỹ'

    payment_ids = fields.Many2many(
        'account.payment', string='Các khoản thanh toán cần đối soát', required=True,
        domain="[('state', '=', 'in_process'), ('is_matched', '=', False)]",
    )
    journal_id = fields.Many2one(
        'account.journal', string='Sổ quỹ / Ngân hàng', required=True, readonly=True,
    )
    company_id = fields.Many2one(related='journal_id.company_id', readonly=True)
    currency_id = fields.Many2one(related='journal_id.company_id.currency_id', readonly=True)
    statement_date = fields.Date(
        string='Ngày sao kê / đối soát', required=True, default=fields.Date.context_today,
    )
    statement_ref = fields.Char(
        string='Số sao kê / Mã giao dịch ngân hàng', required=True,
    )
    total_amount = fields.Monetary(
        string='Tổng giá trị đối soát', compute='_compute_total_amount', currency_field='currency_id',
    )

    @api.depends('payment_ids.amount', 'payment_ids.payment_type')
    def _compute_total_amount(self):
        for wiz in self:
            wiz.total_amount = sum(
                p.amount if p.payment_type == 'inbound' else -p.amount
                for p in wiz.payment_ids
            )

    @api.model
    def default_get(self, fields_list):
        vals = super().default_get(fields_list)
        if not vals.get('payment_ids') and self.env.context.get('active_model') == 'account.payment':
            active_ids = self.env.context.get('active_ids') or []
            payments = self.env['account.payment'].browse(active_ids).filtered(
                lambda p: p.state == 'in_process' and not p.is_matched
            )
            if payments:
                vals['payment_ids'] = [(6, 0, payments.ids)]
                if len(payments.journal_id) == 1:
                    vals['journal_id'] = payments.journal_id.id
        return vals

    def action_confirm_reconcile(self):
        self.ensure_one()
        if not self.env.user.has_group('homestay_booking.group_homestay_accountant'):
            raise AccessError(_('Chỉ Kế toán mới được thực hiện đối soát sao kê ngân hàng / quỹ.'))
        if not self.payment_ids:
            raise UserError(_('Hãy chọn ít nhất một khoản thanh toán để đối soát.'))
        if len(self.payment_ids.journal_id) != 1:
            raise UserError(_('Tất cả khoản thanh toán phải thuộc cùng một sổ quỹ / ngân hàng.'))
        statement = self.env['account.bank.statement'].with_company(self.journal_id.company_id).create({
            'name': self.statement_ref,
            'journal_id': self.journal_id.id,
            'date': self.statement_date,
        })
        for payment in self.payment_ids:
            payment._homestay_reconcile_with_statement(
                self.statement_date,
                f'{self.statement_ref} - {payment.name}',
                statement=statement,
            )
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Đối soát hoàn tất'),
                'message': _('Đã đối soát %d khoản thanh toán theo sao kê %s.') % (
                    len(self.payment_ids), self.statement_ref
                ),
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }
