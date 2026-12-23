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
    complaint_ids = fields.One2many('homestay.complaint', 'room_id', string='Phiếu khiếu nại')

    def _lock_for_operations(self):
        if self.ids:
            # Update a common row so concurrent booking, cleaning and complaint writes
            # cannot both proceed using an earlier PostgreSQL snapshot.
            self.env.cr.execute(
                'SELECT id FROM homestay_room WHERE id IN %s ORDER BY id FOR NO KEY UPDATE',
                [tuple(self.ids)],
            )
            self.env.cr.execute('UPDATE homestay_room SET id = id WHERE id IN %s', [tuple(self.ids)])
            self.invalidate_recordset(['state'])

    def _has_blocking_complaint(self):
        return bool(self.env['homestay.complaint'].sudo().search_count([
            ('room_id', 'in', self.ids), ('blocks_room', '=', True), ('state', '!=', 'closed'),
        ], limit=1))

    def action_view_complaints(self):
        self.ensure_one()
        self.env['homestay.booking']._check_reception_or_manager()
        self.check_access('read')
        action = self.env['ir.actions.actions']._for_xml_id('homestay_booking.action_homestay_complaints')
        action.update({
            'domain': [('room_id', '=', self.id)],
            'context': {'default_room_id': self.id, 'default_company_id': self.company_id.id},
        })
        return action

    def _check_bookable(self):
        if self.filtered(lambda room: room.state == 'maintenance'):
            raise ValidationError(_('Phòng đang bảo trì.'))
        if self._has_blocking_complaint():
            raise ValidationError(_('Phòng có khiếu nại cần xử lý trước khi mở lại.'))

    def _ready_state(self):
        self.ensure_one()
        has_reservation = self.env['homestay.booking'].sudo().search_count([
            ('room_id', '=', self.id), ('state', '=', 'confirmed'),
            ('planned_checkout_datetime', '>', fields.Datetime.now()),
        ], limit=1)
        return 'reserved' if has_reservation else 'available'

    def _refresh_reservation_state(self):
        for room in self.filtered(lambda room: room.state in ('available', 'reserved')):
            state = room._ready_state()
            if room.state != state:
                room._set_operational_state(state)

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
        self.check_access('write')
        self._lock_for_operations()
        for room in self:
            if room.state == 'maintenance':
                continue
            if room._active_checkin_exists():
                raise ValidationError(_('Không thể bảo trì phòng đang có khách.'))
            room._set_operational_state('maintenance')
        return True

    def action_set_cleaning(self):
        self._check_housekeeping_or_manager()
        self.check_access('write')
        self._lock_for_operations()
        for room in self:
            if room._active_checkin_exists():
                raise ValidationError(_('Không thể dọn phòng đang có khách.'))
            if room.state != 'maintenance':
                room._set_operational_state('cleaning')
        return True

    def action_finish_maintenance(self):
        self._check_manager()
        self.check_access('write')
        self._lock_for_operations()
        if any(room.state != 'maintenance' for room in self):
            raise ValidationError(_('Chỉ phòng đang bảo trì mới được bàn giao cho buồng phòng.'))
        return super().write({'state': 'cleaning'})

    def action_set_available(self):
        self._check_housekeeping_or_manager()
        self.check_access('write')
        self._lock_for_operations()
        for room in self:
            if room.state != 'cleaning':
                raise ValidationError(_('Chỉ phòng đang dọn mới được xác nhận đã dọn.'))
            room._check_bookable()
            if room._active_checkin_exists():
                raise ValidationError(_('Không thể hoàn tất dọn phòng khi vẫn có khách.'))
            pending = self.env['homestay.booking'].search([
                ('room_id', '=', room.id), ('state', '=', 'checkout'),
                ('housekeeping_done', '=', False),
            ], order='actual_checkout_datetime, id', limit=1)
            if pending:
                task = pending.housekeeping_ids or self.env['homestay.housekeeping'].sudo().create({
                    'booking_id': pending.id,
                }).sudo(False)
                task.action_done()
            else:
                room._set_operational_state(room._ready_state())
        return True

    def unlink(self):
        if not self.env.user.has_group('homestay_booking.group_homestay_manager'):
            raise AccessError(_('Chỉ Quản lý mới được xóa phòng.'))
        for room in self:
            if room.booking_ids:
                raise ValidationError(_('Không thể xóa phòng đã có lịch sử thuê.'))
        return super().unlink()
