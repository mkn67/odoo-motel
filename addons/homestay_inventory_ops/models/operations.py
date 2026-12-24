from odoo import _, api, fields, models
from odoo.exceptions import UserError


class HomestayComplaint(models.Model):
    _inherit = 'homestay.complaint'

    stock_request_ids = fields.One2many('homestay.stock.request', 'complaint_id', string='Yêu cầu vật tư')

    def action_resolve(self):
        self.ensure_one()
        self._check_processor()
        self.room_id._lock_for_operations()
        requests = self.sudo().stock_request_ids
        requests._lock_for_update()
        if requests.filtered(lambda request: request.state not in ('done', 'partial_done', 'cancelled')):
            raise UserError(_('Hãy hoàn tất bàn giao hoặc hủy yêu cầu vật tư còn mở trước khi giải quyết khiếu nại.'))
        return super().action_resolve()

    def action_view_stock_requests(self):
        self.ensure_one()
        self.check_access('read')
        self.env['homestay.stock.request'].check_access('read')
        action = self.env['ir.actions.actions']._for_xml_id('homestay_inventory_ops.action_homestay_stock_request')
        action.update({
            'domain': [('complaint_id', '=', self.id)],
            'context': {
                'default_complaint_id': self.id, 'default_room_id': self.room_id.id,
                'default_booking_id': self.sudo().booking_id.id, 'default_company_id': self.company_id.id,
                'default_department': self.department if self.department in ('maintenance', 'reception', 'housekeeping') else 'other',
            },
        })
        return action


class HomestayHousekeeping(models.Model):
    _inherit = 'homestay.housekeeping'

    def action_view_stock_requests(self):
        self.ensure_one()
        self.check_access('read')
        self.env['homestay.stock.request'].check_access('read')
        action = self.env['ir.actions.actions']._for_xml_id('homestay_inventory_ops.action_homestay_stock_request')
        action.update({
            'domain': [('housekeeping_id', '=', self.id)],
            'context': {
                'default_housekeeping_id': self.id, 'default_room_id': self.room_id.id,
                'default_booking_id': self.booking_id.id, 'default_company_id': self.company_id.id,
                'default_department': 'housekeeping',
            },
        })
        return action


class HomestayBooking(models.Model):
    _inherit = 'homestay.booking'

    stock_request_ids = fields.One2many('homestay.stock.request', 'booking_id', string='Yêu cầu xuất kho')
    stock_request_count = fields.Integer(compute='_compute_stock_request_count')

    @api.depends('stock_request_ids')
    def _compute_stock_request_count(self):
        for booking in self:
            booking.stock_request_count = len(booking.stock_request_ids)

    def action_view_stock_requests(self):
        self.ensure_one()
        self._check_reception_or_manager()
        self.check_access('read')
        self.env['homestay.stock.request'].check_access('read')
        action = self.env['ir.actions.actions']._for_xml_id('homestay_inventory_ops.action_homestay_stock_request')
        action.update({
            'domain': [('booking_id', '=', self.id)],
            'context': {
                'default_booking_id': self.id, 'default_room_id': self.room_id.id,
                'default_company_id': self.company_id.id, 'default_department': 'reception',
            },
        })
        return action
