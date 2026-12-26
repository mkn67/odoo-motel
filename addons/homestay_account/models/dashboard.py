from datetime import timedelta
import json

from odoo import api, fields, models


class HomestayDashboard(models.TransientModel):
    _inherit = 'homestay.dashboard'

    @api.depends('company_id')
    def _compute_kpis(self):
        super()._compute_kpis()
        AccountPayment = self.env['account.payment'].sudo()
        HomestayPayment = self.env['homestay.payment'].sudo()
        states = ('available', 'reserved', 'occupied', 'cleaning', 'maintenance')
        for dashboard in self:
            today = fields.Date.context_today(dashboard)
            month_start = today.replace(day=1)
            seven_start = today - timedelta(days=6)
            earliest_date = min(month_start, seven_start)
            earliest_dt = fields.Datetime.to_datetime(earliest_date)

            # Nguồn chuẩn FI-AR: mọi khoản thu/hoàn trên account.payment (in_process / paid)
            # cộng các khoản homestay.payment chưa gắn account_payment_id (tránh đếm trùng).
            acct_payments = AccountPayment.search([
                ('company_id', '=', dashboard.company_id.id),
                ('state', 'in', ('in_process', 'paid')),
                ('date', '>=', earliest_date),
                ('partner_type', '=', 'customer'),
            ])
            unlinked_hp = HomestayPayment.search([
                ('company_id', '=', dashboard.company_id.id),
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

            dashboard.revenue_today = _daily_amount(today)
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
            dashboard.revenue_month = month_ap + month_hp

            revenues = []
            for offset in range(7):
                day = today - timedelta(days=6 - offset)
                rev = _daily_amount(day)
                setattr(dashboard, 'revenue_%d' % (offset + 1), rev)
                revenues.append(rev)
            dashboard.chart_payload = json.dumps({
                'rooms': {state: getattr(dashboard, 'room_%s' % state) for state in states},
                'revenues': revenues,
            }, ensure_ascii=False)
