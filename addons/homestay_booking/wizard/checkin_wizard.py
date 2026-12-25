from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError


class HomestayCheckinWizard(models.TransientModel):
    _name = 'homestay.checkin.wizard'
    _description = 'Wizard nhập CCCD khi Check-in'

    booking_id = fields.Many2one(
        'homestay.booking',
        string='Phiếu thuê',
        required=True,
        readonly=True,
    )
    room_id = fields.Many2one(
        'homestay.room',
        related='booking_id.room_id',
        string='Phòng',
        readonly=True,
    )
    guest_name = fields.Char(
        related='booking_id.guest_name',
        string='Khách lưu trú',
        readonly=True,
    )
    guest_phone = fields.Char(
        related='booking_id.guest_phone',
        string='Số điện thoại',
        readonly=True,
    )
    guest_id_card = fields.Char(
        string='Số CCCD / Hộ chiếu',
        required=True,
    )
    id_card_verified = fields.Boolean(
        string='Đã kiểm tra CCCD / Hộ chiếu bản gốc',
        default=True,
    )

    @api.model
    def default_get(self, fields_list):
        vals = super().default_get(fields_list)
        booking_id = vals.get('booking_id') or self.env.context.get('default_booking_id')
        if booking_id:
            booking = self.env['homestay.booking'].browse(booking_id).exists()
            if booking and (booking.guest_id_card or '').strip():
                vals['guest_id_card'] = booking.guest_id_card.strip()
        return vals

    def action_confirm_checkin(self):
        self.ensure_one()
        if not (
            self.env.user.has_group('homestay_booking.group_homestay_reception')
            or self.env.user.has_group('homestay_booking.group_homestay_manager')
        ):
            raise AccessError(_('Bạn không có quyền thực hiện Check-in.'))
        id_card = (self.guest_id_card or '').strip()
        if not id_card:
            raise ValidationError(_('QT-04: Bắt buộc nhập số CCCD/Hộ chiếu của khách trước khi Check-in.'))
        if not self.id_card_verified:
            raise ValidationError(_('QT-04: Vui lòng xác nhận đã kiểm tra CCCD/Hộ chiếu bản gốc của khách.'))
        self.booking_id.write({
            'guest_id_card': id_card,
            'id_card_verified': True,
        })
        if self.booking_id.partner_id and not (self.booking_id.partner_id.homestay_id_card or '').strip():
            self.booking_id.partner_id.sudo().write({'homestay_id_card': id_card})
        self.booking_id.action_checkin()
        return {'type': 'ir.actions.act_window_close'}
