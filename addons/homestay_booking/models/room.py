from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError


class HomestayRoom(models.Model):
    _name = 'homestay.room'
    _description = 'Phòng nhà nghỉ'
    _order = 'code'

    _sql_constraints = [
        ('room_code_unique', 'unique(code)', 'Mã phòng phải là duy nhất.'),
    ]

    code = fields.Char(string='Mã phòng', required=True, index=True)
    name = fields.Char(string='Tên phòng', required=True)
    room_type = fields.Selection(
        [
            ('single', 'Phòng đơn'),
            ('double', 'Phòng đôi'),
            ('family', 'Phòng gia đình'),
        ],
        string='Loại phòng',
        required=True,
        default='single',
    )
    price_per_night = fields.Monetary(
        string='Giá qua đêm',
        required=True,
        currency_field='currency_id',
        default=0,
    )
    price_per_hour = fields.Monetary(
        string='Giá theo giờ',
        required=True,
        currency_field='currency_id',
        default=0,
    )
    state = fields.Selection(
        [
            ('available', 'Sẵn sàng'),
            ('reserved', 'Đã đặt'),
            ('occupied', 'Đang có khách'),
            ('cleaning', 'Đang dọn'),
            ('maintenance', 'Bảo trì'),
        ],
        string='Trạng thái phòng',
        required=True,
        default='available',
        index=True,
    )
    price_per_day = fields.Monetary(
        string='Giá theo ngày',
        required=False,
        currency_field='currency_id',
        default=0,
    )
    note = fields.Text(string='Ghi chú')
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        'res.company',
        string='Công ty',
        required=True,
        default=lambda self: self.env.company,
    )
    currency_id = fields.Many2one(
        'res.currency',
        string='Tiền tệ',
        related='company_id.currency_id',
        store=True,
        readonly=True,
    )
    booking_ids = fields.One2many(
        'homestay.booking',
        'room_id',
        string='Lịch sử phiếu thuê',
    )

    @api.constrains('price_per_night', 'price_per_hour', 'price_per_day')
    def _check_prices(self):
        for room in self:
            if room.price_per_night < 0 or room.price_per_hour < 0 or room.price_per_day < 0:
                raise ValidationError(_('Giá thuê không được âm.'))

    def _check_manager(self):
        if not self.env.user.has_group('homestay_booking.group_homestay_manager'):
            raise AccessError(_('Chỉ Quản lý mới được thực hiện thao tác này.'))

    def _check_housekeeping_or_manager(self):
        if not (
            self.env.user.has_group('homestay_booking.group_homestay_housekeeping')
            or self.env.user.has_group('homestay_booking.group_homestay_manager')
        ):
            raise AccessError(_('Bạn không có quyền cập nhật trạng thái phòng.'))

    def _active_checkin_exists(self):
        self.ensure_one()
        return self.env['homestay.booking'].search_count([
            ('room_id', '=', self.id),
            ('state', '=', 'checkin'),
        ])

    def _set_operational_state(self, state):
        if state in ('available', 'cleaning', 'reserved') and any(
            room.state == 'maintenance' for room in self
        ):
            raise ValidationError(_('Phòng bảo trì không thể nhận trạng thái này.'))
        if state == 'maintenance' and any(
            room._active_checkin_exists() for room in self
        ):
            raise ValidationError(_('Không thể bảo trì phòng đang có khách.'))
        return super().write({'state': state})

    def write(self, vals):
        configuration_fields = {
            'code',
            'name',
            'room_type',
            'price_per_night',
            'price_per_hour',
            'price_per_day',
            'company_id',
        }
        if configuration_fields.intersection(vals):
            self._check_manager()
        if 'state' in vals and any(room.state != vals['state'] for room in self):
            raise ValidationError(
                _('Hãy dùng thao tác nghiệp vụ để thay đổi trạng thái phòng.')
            )
        return super().write(vals)

    def action_set_maintenance(self):
        self._check_manager()
        for room in self:
            if room.state == 'maintenance':
                continue
            if room._active_checkin_exists():
                raise ValidationError(_('Không thể bảo trì phòng đang có khách.'))
            room._set_operational_state('maintenance')
        return True

    def action_set_cleaning(self):
        self._check_housekeeping_or_manager()
        for room in self:
            if room._active_checkin_exists():
                raise ValidationError(_('Không thể dọn phòng đang có khách.'))
            if room.state != 'maintenance':
                room._set_operational_state('cleaning')
        return True

    def action_set_available(self):
        self._check_housekeeping_or_manager()
        for room in self:
            if room.state == 'maintenance':
                raise ValidationError(_('Phòng bảo trì không thể chuyển sang sẵn sàng.'))
            if room._active_checkin_exists():
                raise ValidationError(_('Không thể hoàn tất dọn phòng khi vẫn có khách.'))
            room._set_operational_state('available')
            self.env['homestay.booking'].search([
                ('room_id', '=', room.id), ('state', '=', 'checkout'),
                ('housekeeping_done', '=', False),
            ]).sudo().write({'housekeeping_done': True})
        return True

    def unlink(self):
        if not self.env.user.has_group('homestay_booking.group_homestay_manager'):
            raise AccessError(_('Chỉ Quản lý mới được xóa phòng.'))
        for room in self:
            if room.booking_ids:
                raise ValidationError(_('Không thể xóa phòng đã có lịch sử thuê.'))
        return super().unlink()
