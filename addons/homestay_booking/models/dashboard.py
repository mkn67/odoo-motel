from datetime import timedelta

from odoo import api, fields, models


class HomestayDashboard(models.TransientModel):
    _name = 'homestay.dashboard'
    _description = 'Tổng quan vận hành nhà nghỉ'

    company_id = fields.Many2one('res.company', default=lambda self: self.env.company)
    currency_id = fields.Many2one('res.currency', compute='_compute_currency')
    room_total = fields.Integer(compute='_compute_kpis')
    room_available = fields.Integer(compute='_compute_kpis')
    room_reserved = fields.Integer(compute='_compute_kpis')
    room_occupied = fields.Integer(compute='_compute_kpis')
    room_cleaning = fields.Integer(compute='_compute_kpis')
    room_maintenance = fields.Integer(compute='_compute_kpis')
    occupancy_rate = fields.Float(compute='_compute_kpis')
    revenue_today = fields.Monetary(currency_field='currency_id', compute='_compute_kpis')
    revenue_month = fields.Monetary(currency_field='currency_id', compute='_compute_kpis')
    queue_checkin = fields.Integer(compute='_compute_queues')
    queue_checkout = fields.Integer(compute='_compute_queues')
    queue_cleaning = fields.Integer(compute='_compute_queues')
    queue_purchase = fields.Integer(compute='_compute_queues')
    queue_stock = fields.Integer(compute='_compute_queues')
    queue_bill = fields.Integer(compute='_compute_queues')
    queue_ticket = fields.Integer(compute='_compute_queues')
    queue_maintenance = fields.Integer(compute='_compute_queues')

    def _compute_currency(self):
        for dashboard in self:
            dashboard.currency_id = dashboard.company_id.currency_id

    def _compute_kpis(self):
        Room = self.env['homestay.room'].sudo()
        states = ('available', 'reserved', 'occupied', 'cleaning', 'maintenance')
        for dashboard in self:
            rooms = Room.search([('company_id', '=', dashboard.company_id.id)])
            dashboard.room_total = len(rooms)
            for state in states:
                setattr(dashboard, 'room_%s' % state, len(rooms.filtered(lambda r: r.state == state)))
            dashboard.occupancy_rate = (
                round(100.0 * dashboard.room_occupied / dashboard.room_total, 1) if dashboard.room_total else 0.0
            )
            today = fields.Date.context_today(dashboard)
            month_start = today.replace(day=1)
            Payment = self.env['homestay.payment'].sudo()
            for field, domain in (
                ('revenue_today', [('payment_datetime', '>=', fields.Datetime.to_datetime(today))]),
                ('revenue_month', [('payment_datetime', '>=', fields.Datetime.to_datetime(month_start))]),
            ):
                amounts = Payment.read_group(
                    [('company_id', '=', dashboard.company_id.id)] + domain, ['amount:sum'], [],
                )
                setattr(dashboard, field, amounts[0]['amount'] or 0.0)

    def _queue_domains(self):
        self.ensure_one()
        company = ('company_id', '=', self.company_id.id)
        today = fields.Date.context_today(self)
        day_start = fields.Datetime.to_datetime(today)
        day_end = day_start + timedelta(days=1)
        return {
            'checkin': [('state', 'in', ('confirmed', 'checkin')),
                        ('planned_checkin_datetime', '>=', day_start),
                        ('planned_checkin_datetime', '<', day_end)],
            'checkout': [('state', 'in', ('checkin', 'checkout')),
                         ('planned_checkout_datetime', '>=', day_start),
                         ('planned_checkout_datetime', '<', day_end)],
            'cleaning': [('state', 'in', ('todo', 'in_progress'))],
            'purchase': [('state', 'in', ('draft', 'correction', 'warehouse_check', 'to_approve'))],
            'stock': [('state', 'in', ('shortage', 'waiting_stock', 'waiting_transfer'))],
            'bill': [('move_type', '=', 'in_invoice'), ('state', '=', 'posted'),
                     ('homestay_payment_stage', 'in', ('matched', 'requested'))],
            'ticket': [('ticket_type', '=', 'complaint'), ('state', 'not in', ('resolved', 'closed'))],
            'maintenance': [('ticket_type', '=', 'maintenance'), ('state', 'not in', ('resolved', 'closed'))],
        }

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
