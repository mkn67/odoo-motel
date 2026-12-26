from datetime import timedelta

from odoo import fields, models


class HomestayDashboard(models.TransientModel):
    _inherit = 'homestay.dashboard'

    def _revenue_amounts(self):
        self.ensure_one()
        AccountPayment = self.env['account.payment'].sudo()
        HomestayPayment = self.env['homestay.payment'].sudo()
        today = fields.Date.context_today(self)
        month_start = today.replace(day=1)
        seven_start = today - timedelta(days=6)
        earliest_date = min(month_start, seven_start)
        earliest_dt = fields.Datetime.to_datetime(earliest_date)

        # Đối chiếu account.payment với khoản thu chưa liên kết để không đếm trùng.
        acct_payments = AccountPayment.search([
            ('company_id', '=', self.company_id.id),
            ('state', 'in', ('in_process', 'paid')),
            ('date', '>=', earliest_date),
            ('partner_type', '=', 'customer'),
        ])
        unlinked_hp = HomestayPayment.search([
            ('company_id', '=', self.company_id.id),
            ('account_payment_id', '=', False),
            ('payment_datetime', '>=', earliest_dt),
        ])

        def _daily_amount(target_date):
            ap_sum = sum(
                p.amount if p.payment_type == 'inbound' else -p.amount
                for p in acct_payments
                if p.date == target_date
            )
            d_start = fields.Datetime.to_datetime(target_date)
            d_end = d_start + timedelta(days=1)
            hp_sum = sum(
                -hp.amount if hp.payment_type == 'refund' else hp.amount
                for hp in unlinked_hp
                if d_start <= hp.payment_datetime < d_end
            )
            return ap_sum + hp_sum

        month_ap = sum(
            p.amount if p.payment_type == 'inbound' else -p.amount
            for p in acct_payments
            if p.date >= month_start
        )
        month_start_dt = fields.Datetime.to_datetime(month_start)
        month_hp = sum(
            -hp.amount if hp.payment_type == 'refund' else hp.amount
            for hp in unlinked_hp
            if hp.payment_datetime >= month_start_dt
        )
        revenues = [_daily_amount(today - timedelta(days=offset)) for offset in range(6, -1, -1)]
        return revenues[-1], month_ap + month_hp, revenues
