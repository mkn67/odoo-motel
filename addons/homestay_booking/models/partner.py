from odoo import _, api, fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    homestay_id_card = fields.Char(string='Số CCCD/Hộ chiếu', copy=False, tracking=True)
    homestay_booking_count = fields.Integer(compute='_compute_homestay_booking_count', string='Số lượt lưu trú')

    def _compute_homestay_booking_count(self):
        Booking = self.env['homestay.booking'].sudo().with_context(active_test=False)
        counts = Booking.read_group([('partner_id', 'in', self.ids)], ['partner_id'], ['partner_id'])
        found = {group['partner_id'][0]: group['partner_id_count'] for group in counts}
        for partner in self:
            partner.homestay_booking_count = found.get(partner.id, 0)

    def action_view_stay_history(self):
        self.ensure_one()
        self.check_access('read')
        self.env['homestay.booking'].check_access('read')
        return {
            'name': _('Lịch sử lưu trú'), 'type': 'ir.actions.act_window',
            'res_model': 'homestay.booking', 'view_mode': 'list,form',
            'domain': [('partner_id', '=', self.id)], 'context': {'create': False},
        }
