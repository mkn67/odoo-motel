from datetime import timedelta
import json

from odoo import api, fields, models


_REVENUE_GROUPS = (
    'homestay_booking.group_homestay_manager,'
    'homestay_booking.group_homestay_accountant'
)


class HomestayDashboard(models.TransientModel):
    _name = 'homestay.dashboard'
    _description = 'Tổng quan vận hành nhà nghỉ'

    company_id = fields.Many2one('res.company', default=lambda self: self.env.company)
    currency_id = fields.Many2one('res.currency', compute='_compute_currency')
    room_total = fields.Integer(compute='_compute_kpis')
    room_available = fields.Integer(compute='_compute_kpis')
    room_reserved = fields.Integer(compute='_compute_kpis')
    room_occupied = fields.Integer(compute='_compute_kpis')
    room_to_clean = fields.Integer(compute='_compute_kpis')
    room_cleaning = fields.Integer(compute='_compute_kpis')
    room_maintenance = fields.Integer(compute='_compute_kpis')
    occupancy_rate = fields.Float(compute='_compute_kpis')
    revenue_today = fields.Monetary(currency_field='currency_id', compute='_compute_revenue', groups=_REVENUE_GROUPS)
    revenue_month = fields.Monetary(currency_field='currency_id', compute='_compute_revenue', groups=_REVENUE_GROUPS)
    revenue_1 = fields.Monetary(currency_field='currency_id', compute='_compute_revenue', groups=_REVENUE_GROUPS)
    revenue_2 = fields.Monetary(currency_field='currency_id', compute='_compute_revenue', groups=_REVENUE_GROUPS)
    revenue_3 = fields.Monetary(currency_field='currency_id', compute='_compute_revenue', groups=_REVENUE_GROUPS)
    revenue_4 = fields.Monetary(currency_field='currency_id', compute='_compute_revenue', groups=_REVENUE_GROUPS)
    revenue_5 = fields.Monetary(currency_field='currency_id', compute='_compute_revenue', groups=_REVENUE_GROUPS)
    revenue_6 = fields.Monetary(currency_field='currency_id', compute='_compute_revenue', groups=_REVENUE_GROUPS)
    revenue_7 = fields.Monetary(currency_field='currency_id', compute='_compute_revenue', groups=_REVENUE_GROUPS)
    chart_payload = fields.Text(compute='_compute_kpis')
    queue_checkin = fields.Integer(compute='_compute_queues')
    queue_checkout = fields.Integer(compute='_compute_queues')
    queue_cleaning = fields.Integer(compute='_compute_queues')
    queue_purchase = fields.Integer(compute='_compute_queues')
    queue_stock = fields.Integer(compute='_compute_queues')
    queue_bill = fields.Integer(compute='_compute_queues')
    queue_ticket = fields.Integer(compute='_compute_queues')
    queue_maintenance = fields.Integer(compute='_compute_queues')
    queue_payload = fields.Text(compute='_compute_queues')

    @api.depends('company_id')
    def _compute_display_name(self):
        for dashboard in self:
            dashboard.display_name = 'Tổng quan vận hành'

    @api.depends('company_id')
    def _compute_currency(self):
        for dashboard in self:
            dashboard.currency_id = dashboard.company_id.currency_id

    @api.depends('company_id')
    @api.depends_context('uid', 'company')
    def _compute_kpis(self):
        Room = self.env['homestay.room'].sudo()
        states = ('available', 'reserved', 'occupied', 'to_clean', 'cleaning', 'maintenance')
        revenue_dashboards = self._dashboards_with_revenue()
        for dashboard in self:
            rooms = Room.search([('company_id', '=', dashboard.company_id.id)])
            dashboard.room_total = len(rooms)
            for state in states:
                setattr(dashboard, 'room_%s' % state, len(rooms.filtered(lambda r: r.state == state)))
            dashboard.occupancy_rate = (
                round(100.0 * dashboard.room_occupied / dashboard.room_total, 1) if dashboard.room_total else 0.0
            )
            payload = {'rooms': {state: getattr(dashboard, 'room_%s' % state) for state in states}}
            if dashboard in revenue_dashboards:
                payload['revenues'] = [dashboard[f'revenue_{day}'] for day in range(1, 8)]
            dashboard.chart_payload = json.dumps(payload, ensure_ascii=False)

    def _dashboards_with_revenue(self):
        if not self.env.user.has_groups(_REVENUE_GROUPS):
            return self.browse()
        companies = self.env.companies
        return self.filtered(lambda dashboard: dashboard.company_id in companies)

    @api.depends('company_id')
    @api.depends_context('uid', 'company')
    def _compute_revenue(self):
        allowed_dashboards = self._dashboards_with_revenue()
        for dashboard in self:
            today, month, daily = (
                dashboard._revenue_amounts() if dashboard in allowed_dashboards else (0.0, 0.0, [0.0] * 7)
            )
            dashboard.revenue_today = today
            dashboard.revenue_month = month
            for day, amount in enumerate(daily, start=1):
                dashboard[f'revenue_{day}'] = amount

    def _revenue_amounts(self):
        self.ensure_one()
        today = fields.Date.context_today(self)
        month_start = today.replace(day=1)
        payments = self.env['homestay.payment'].sudo().search([
            ('company_id', '=', self.company_id.id),
            ('payment_datetime', '>=', fields.Datetime.to_datetime(month_start)),
        ], order='payment_datetime')

        def daily_amount(day):
            day_start = fields.Datetime.to_datetime(day)
            return sum(
                -payment.amount if payment.payment_type == 'refund' else payment.amount
                for payment in payments
                if day_start <= payment.payment_datetime < day_start + timedelta(days=1)
            )

        month_amount = sum(
            -payment.amount if payment.payment_type == 'refund' else payment.amount
            for payment in payments
        )
        daily = [daily_amount(today - timedelta(days=offset)) for offset in range(6, -1, -1)]
        return daily[-1], month_amount, daily

    def _queue_domains(self):
        self.ensure_one()
        company = ('company_id', '=', self.company_id.id)
        today = fields.Date.context_today(self)
        day_start = fields.Datetime.to_datetime(today)
        day_end = day_start + timedelta(days=1)
        return {
            'checkin': [('state', 'in', ('confirmed', 'ready_checkin', 'checked_in', 'checkin')),
                        ('planned_checkin_datetime', '>=', day_start),
                        ('planned_checkin_datetime', '<', day_end)],
            'checkout': [('state', 'in', ('checked_in', 'checkin', 'checkout')),
                         ('planned_checkout_datetime', '>=', day_start),
                         ('planned_checkout_datetime', '<', day_end)],
            'cleaning': [('state', 'in', ('todo', 'in_progress'))],
            'purchase': [('state', 'in', ('draft', 'correction', 'warehouse_check', 'to_approve'))],
            'stock': [('state', 'in', ('shortage', 'waiting_stock', 'waiting_transfer'))],
            'bill': [('move_type', '=', 'in_invoice'), ('state', '=', 'posted'),
                     ('payment_state', '=', 'not_paid'),
                     ('homestay_payment_stage', 'in', (False, 'to_match', 'mismatch', 'matched', 'requested'))],
            'ticket': [('ticket_type', '=', 'complaint'), ('state', 'not in', ('resolved', 'closed'))],
            'maintenance': [('ticket_type', '=', 'maintenance'), ('state', 'not in', ('resolved', 'closed'))],
        }

    @api.depends('company_id')
    def _compute_queues(self):
        for dashboard in self:
            domains = dashboard._queue_domains()
            company = dashboard.company_id.id
            specs = (
                ('checkin', 'homestay.booking'),
                ('checkout', 'homestay.booking'),
                ('cleaning', 'homestay.housekeeping'),
                ('purchase', 'homestay.purchase.request'),
                ('stock', 'homestay.stock.request'),
                ('bill', 'account.move'),
                ('ticket', 'homestay.complaint'),
                ('maintenance', 'homestay.complaint'),
            )
            for key, model in specs:
                model_cls = self.env[model].sudo()
                extra = [('company_id', '=', company)] if 'company_id' in model_cls._fields else []
                setattr(dashboard, 'queue_%s' % key, model_cls.search_count(extra + domains[key]))
            dashboard.queue_payload = json.dumps({
                key: getattr(dashboard, 'queue_%s' % key)
                for key in ('checkin', 'checkout', 'cleaning', 'purchase', 'stock', 'bill', 'ticket', 'maintenance')
            }, ensure_ascii=False)

    def _open_queue(self, key, name, model):
        self.ensure_one()
        self.check_access('read')
        model_cls = self.env[model]
        extra = [('company_id', '=', self.company_id.id)] if 'company_id' in model_cls._fields else []
        return {
            'name': name,
            'type': 'ir.actions.act_window',
            'res_model': model,
            'view_mode': 'list,form',
            'domain': extra + self._queue_domains()[key],
            'context': {'create': False},
        }

    def action_view_checkin(self):
        return self._open_queue('checkin', 'Check-in hôm nay', 'homestay.booking')

    def action_view_checkout(self):
        return self._open_queue('checkout', 'Trả phòng hôm nay', 'homestay.booking')

    def action_view_cleaning(self):
        return self._open_queue('cleaning', 'Công việc dọn phòng chờ làm', 'homestay.housekeeping')

    def action_view_purchase(self):
        return self._open_queue('purchase', 'Yêu cầu mua hàng chờ xử lý', 'homestay.purchase.request')

    def action_view_stock(self):
        return self._open_queue('stock', 'YCXK thiếu hàng / chờ bàn giao', 'homestay.stock.request')

    def action_view_bill(self):
        self.env['account.move'].check_access('read')
        return self._open_queue('bill', 'Hóa đơn NCC chờ duyệt chi', 'account.move')

    def action_view_ticket(self):
        return self._open_queue('ticket', 'Khiếu nại đang mở', 'homestay.complaint')

    def action_view_maintenance(self):
        return self._open_queue('maintenance', 'Bảo trì đang xử lý', 'homestay.complaint')

    def action_new_booking(self):
        self.ensure_one()
        return {
            'name': 'Tạo phiếu thuê mới',
            'type': 'ir.actions.act_window',
            'res_model': 'homestay.booking',
            'view_mode': 'form',
            'target': 'current',
            'context': {'default_company_id': self.company_id.id},
        }

    def action_open_rooms(self):
        self.ensure_one()
        return self.env['ir.actions.actions']._for_xml_id('homestay_booking.action_homestay_room')

    def action_open_qr_scanner(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_url',
            'url': '/homestay/qr-scan',
            'target': 'self',
        }
