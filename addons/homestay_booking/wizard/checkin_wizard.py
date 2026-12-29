import unicodedata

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
    qr_cccd = fields.Char(string='Quét nhanh QR CCCD gắn chip')
    qr_guest_name = fields.Char(string='Họ tên trong QR CCCD', readonly=True)
    id_card_verified = fields.Boolean(
        string='Đã kiểm tra CCCD / Hộ chiếu bản gốc',
        default=False,
    )

    @api.model
    def default_get(self, fields_list):
        vals = super().default_get(fields_list)
        booking_id = vals.get('booking_id') or self.env.context.get('default_booking_id')
        if booking_id:
            booking = self.env['homestay.booking'].browse(booking_id).exists()
            if booking:
                id_card = (booking.guest_id_card or '').strip()
                partner = booking.partner_id
                if not id_card and partner:
                    id_card = (partner.homestay_id_card or '').strip()
                if not id_card:
                    previous_domain = [
                        ('id', '!=', booking.id),
                        ('guest_id_card', '!=', False),
                        ('actual_checkin_datetime', '!=', False),
                    ]
                    if partner:
                        previous_domain.append(('partner_id', '=', partner.id))
                    else:
                        previous_domain.append(('guest_name', '=', booking.guest_name))
                        if booking.guest_phone:
                            previous_domain.append(('guest_phone', '=', booking.guest_phone))
                    previous_booking = self.env['homestay.booking'].search(
                        previous_domain,
                        order='actual_checkin_datetime desc, id desc',
                        limit=1,
                    )
                    id_card = (previous_booking.guest_id_card or '').strip()
                if id_card:
                    vals['guest_id_card'] = id_card
                    if booking.id_card_verified:
                        vals['id_card_verified'] = True
        return vals

    @api.onchange('qr_cccd')
    def _onchange_qr_cccd(self):
        qr_value = (self.qr_cccd or '').strip()
        if not qr_value:
            self.qr_guest_name = False
            return
        parts = qr_value.split('|')
        if len(parts) != 7 or not parts[0].strip() or not parts[2].strip():
            self.qr_guest_name = False
            return {
                'warning': {
                    'title': _('QR CCCD không hợp lệ'),
                    'message': _('Chuỗi QR phải có đủ 7 trường phân cách bằng dấu |.'),
                },
            }
        self.guest_id_card = parts[0].strip()
        self.qr_guest_name = ' '.join(parts[2].strip().split())
        if self.booking_id and self._normalize_name(self.qr_guest_name) != self._normalize_name(
            self.booking_id.guest_name
        ):
            return {
                'warning': {
                    'title': _('Tên trên QR không khớp'),
                    'message': _('Họ tên trên QR CCCD không khớp với khách trên phiếu thuê.'),
                },
            }

    @api.model
    def _normalize_name(self, value):
        return ' '.join(unicodedata.normalize('NFC', (value or '').strip()).casefold().split())

    def action_confirm_checkin(self):
        self.ensure_one()
        if not (
            self.env.user.has_group('homestay_booking.group_homestay_reception')
            or self.env.user.has_group('homestay_booking.group_homestay_manager')
        ):
            raise AccessError(_('Bạn không có quyền thực hiện Check-in.'))
        id_card = (self.guest_id_card or '').strip()
        if self.qr_cccd:
            parts = self.qr_cccd.strip().split('|')
            if len(parts) != 7 or not parts[0].strip() or not parts[2].strip():
                raise ValidationError(_('QR CCCD không hợp lệ: cần đủ 7 trường, gồm số CCCD và họ tên.'))
            if self._normalize_name(parts[2]) != self._normalize_name(self.booking_id.guest_name):
                raise ValidationError(_('QT-04: Họ tên trên QR CCCD không khớp với khách trên phiếu thuê.'))
            id_card = parts[0].strip()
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
