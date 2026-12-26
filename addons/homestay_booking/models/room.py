from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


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
            ('to_clean', 'Chờ dọn'),
            ('cleaning', 'Đang dọn'),
            ('maintenance', 'Bảo trì'),
        ],
        string='Trạng thái phòng',
        required=True,
        default='available',
        index=True,
    )
    floor = fields.Integer(string='Tầng', default=1)
    capacity = fields.Integer(string='Sức chứa (khách)', default=2)
    image_1920 = fields.Image(string='Ảnh đại diện phòng', max_width=1920, max_height=1920)
    image_url = fields.Char(string='Đường dẫn ảnh chính')
    gallery_urls = fields.Text(string='Ảnh bộ sưu tập (mỗi dòng 1 đường dẫn)')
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
    complaint_ids = fields.One2many('homestay.complaint', 'room_id', string='Phiếu khiếu nại & bảo trì')
    current_booking_id = fields.Many2one(
        'homestay.booking',
        string='Phiếu đang lưu trú',
        compute='_compute_current_stay',
    )
    current_guest_name = fields.Char(
        string='Khách đang ở',
        compute='_compute_current_stay',
    )
    next_booking_id = fields.Many2one(
        'homestay.booking',
        string='Phiếu đặt sắp nhận',
        compute='_compute_current_stay',
    )
    next_guest_name = fields.Char(
        string='Khách sắp nhận',
        compute='_compute_current_stay',
    )
    open_housekeeping_count = fields.Integer(
        string='Việc dọn đang mở',
        compute='_compute_open_housekeeping_count',
    )
    open_ticket_count = fields.Integer(
        string='Sự cố đang mở',
        compute='_compute_open_ticket_count',
    )
    booking_count = fields.Integer(compute='_compute_ticket_counts', string='Số lượt thuê')
    maintenance_count = fields.Integer(compute='_compute_ticket_counts', string='Số phiếu bảo trì')
    complaint_count = fields.Integer(compute='_compute_ticket_counts', string='Số phiếu khiếu nại')

    @api.depends('booking_ids', 'complaint_ids')
    def _compute_ticket_counts(self):
        for room in self:
            room.booking_count = len(room.booking_ids)
            room.maintenance_count = len(room.complaint_ids.filtered(lambda t: t.ticket_type == 'maintenance'))
            room.complaint_count = len(room.complaint_ids.filtered(lambda t: t.ticket_type == 'complaint'))

    def action_view_room_bookings(self):
        self.ensure_one()
        self.check_access('read')
        return {
            'name': _('Lượt thuê của phòng'), 'type': 'ir.actions.act_window',
            'res_model': 'homestay.booking', 'view_mode': 'list,form',
            'domain': [('id', 'in', self.booking_ids.ids)], 'context': {'create': False},
        }

    def _compute_current_stay(self):
        Booking = self.env['homestay.booking'].sudo()
        now = fields.Datetime.now()
        for room in self:
            active = Booking.search([
                ('room_id', '=', room.id),
                ('state', 'in', ('checked_in', 'checkin')),
            ], order='actual_checkin_datetime desc, id desc', limit=1)
            upcoming = Booking.search([
                ('room_id', '=', room.id),
                ('state', 'in', ('confirmed', 'ready_checkin')),
                ('planned_checkout_datetime', '>', now),
            ], order='planned_checkin_datetime asc, id asc', limit=1)
            room.current_booking_id = active
            room.current_guest_name = active.guest_name if active else False
            room.next_booking_id = upcoming
            room.next_guest_name = upcoming.guest_name if upcoming else False

    def _compute_open_housekeeping_count(self):
        Housekeeping = self.env['homestay.housekeeping'].sudo()
        for room in self:
            room.open_housekeeping_count = Housekeeping.search_count([
                ('room_id', '=', room.id),
                ('state', 'in', ('todo', 'in_progress')),
            ])

    def action_open_housekeeping(self):
        self.ensure_one()
        self.check_access('read')
        self._check_housekeeping_or_manager()
        Housekeeping = self.env['homestay.housekeeping']
        open_tasks = Housekeeping.search([
            ('room_id', '=', self.id),
            ('state', 'in', ('todo', 'in_progress')),
        ], order='id desc')
        if len(open_tasks) == 1:
            return {
                'name': _('Công việc dọn phòng'),
                'type': 'ir.actions.act_window',
                'res_model': 'homestay.housekeeping',
                'res_id': open_tasks.id,
                'view_mode': 'form',
                'target': 'current',
            }
        return {
            'name': _('Công việc dọn phòng'),
            'type': 'ir.actions.act_window',
            'res_model': 'homestay.housekeeping',
            'view_mode': 'list,form',
            'domain': [('room_id', '=', self.id)],
            'context': {'create': False},
        }

    def action_view_next_booking(self):
        self.ensure_one()
        self.check_access('read')
        booking = self.next_booking_id
        if not booking:
            return {
                'type': 'ir.actions.act_window',
                'res_model': 'homestay.booking',
                'name': _('Phiếu đặt sắp nhận'),
                'view_mode': 'list,form',
                'domain': [('room_id', '=', self.id), ('state', 'in', ('confirmed', 'ready_checkin'))],
                'context': {'create': False},
            }
        booking.check_access('read')
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'homestay.booking',
            'res_id': booking.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def _compute_open_ticket_count(self):
        Complaint = self.env['homestay.complaint'].sudo()
        for room in self:
            room.open_ticket_count = Complaint.search_count([
                ('room_id', '=', room.id),
                ('state', 'not in', ('resolved', 'closed')),
            ])

    def get_cover_image_url(self):
        self.ensure_one()
        if self.image_1920:
            return f'/web/image/homestay.room/{self.id}/image_1920'
        if self.image_url and self.image_url.strip():
            return self.image_url.strip()
        return '/homestay_website_booking/static/src/img/booking-room.png'

    def get_kanban_image_url(self):
        self.ensure_one()
        base = self.get_cover_image_url()
        if base.startswith('/web/image/'):
            return base.replace('/image_1920', '/image_1920/256x256')
        return base

    def action_create_booking(self):
        self.ensure_one()
        self.check_access('read')
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'homestay.booking',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_room_id': self.id,
                'default_company_id': self.company_id.id,
            },
        }

    def action_view_current_stay(self):
        self.ensure_one()
        self.check_access('read')
        booking = self.current_booking_id
        if not booking:
            return {
                'type': 'ir.actions.act_window',
                'res_model': 'homestay.booking',
                'name': _('Phiếu đang ở'),
                'view_mode': 'list,form',
                'domain': [('room_id', '=', self.id), ('state', 'in', ('checked_in', 'checkin'))],
                'context': {'create': False},
            }
        booking.check_access('read')
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'homestay.booking',
            'res_id': booking.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_report_broken(self):
        self.ensure_one()
        self.check_access('read')
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'homestay.complaint',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_ticket_type': 'maintenance',
                'default_room_id': self.id,
                'default_company_id': self.company_id.id,
                'default_category': 'equipment',
                'default_department': 'maintenance',
                'default_severity': 'high',
                'default_priority': '1',
                'default_blocks_room': True,
                'default_description': _('Phát hiện hỏng hóc khi kiểm tra phòng; vui lòng mô tả tình trạng.'),
            },
        }

    def get_gallery_image_urls(self):
        self.ensure_one()
        cover = self.get_cover_image_url()
        urls = [cover]
        for line in (self.gallery_urls or '').splitlines():
            clean = line.strip()
            if clean and clean not in urls:
                urls.append(clean)
        return urls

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
            ('room_id', 'in', self.ids), ('blocks_room', '=', True), ('state', 'not in', ('resolved', 'closed')),
        ], limit=1))

    def action_view_complaints(self):
        self.ensure_one()
        self.env['homestay.booking']._check_reception_or_manager()
        self.check_access('read')
        action = self.env['ir.actions.actions']._for_xml_id('homestay_booking.action_homestay_complaints')
        action.update({
            'domain': [('room_id', '=', self.id), ('ticket_type', '=', 'complaint')],
            'context': {
                'default_room_id': self.id,
                'default_company_id': self.company_id.id,
                'default_ticket_type': 'complaint',
            },
        })
        return action

    def action_view_maintenance(self):
        self.ensure_one()
        self.check_access('read')
        action = self.env['ir.actions.actions']._for_xml_id('homestay_booking.action_homestay_maintenance')
        action.update({
            'domain': [('room_id', '=', self.id), ('ticket_type', '=', 'maintenance')],
            'context': {
                'default_room_id': self.id,
                'default_company_id': self.company_id.id,
                'default_ticket_type': 'maintenance',
                'default_department': 'maintenance',
                'default_category': 'equipment',
            },
        })
        return action

    def _check_bookable(self):
        if self.filtered(lambda room: room.state == 'maintenance'):
            raise ValidationError(_('Phòng đang bảo trì.'))
        if self.filtered(lambda room: room.state in ('to_clean', 'cleaning')):
            raise ValidationError(_('Phòng đang chờ dọn hoặc đang được dọn, chưa thể đặt/nhận khách.'))
        if self._has_blocking_complaint():
            raise ValidationError(_('Phòng có khiếu nại cần xử lý trước khi mở lại.'))

    def _ready_state(self):
        self.ensure_one()
        has_reservation = self.env['homestay.booking'].sudo().search_count([
            ('room_id', '=', self.id), ('state', 'in', ('confirmed', 'ready_checkin')),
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

    @api.constrains('capacity')
    def _check_capacity(self):
        for room in self:
            if room.capacity < 1:
                raise ValidationError(_('Sức chứa phòng phải lớn hơn hoặc bằng 1.'))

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
            ('state', 'in', ('checked_in', 'checkin')),
        ])

    def _set_operational_state(self, state):
        if state in ('available', 'to_clean', 'cleaning', 'reserved'):
            for room in self:
                if room.state == 'maintenance':
                    in_progress_task = self.env['homestay.housekeeping'].sudo().search_count([
                        ('room_id', '=', room.id), ('state', '=', 'in_progress'),
                    ], limit=1)
                    allowed_recovery_state = state == 'to_clean' or (state == 'cleaning' and in_progress_task)
                    if not allowed_recovery_state or room._has_blocking_complaint() or room._active_checkin_exists():
                        raise ValidationError(_('Phòng bảo trì chỉ được chuyển sang Chờ dọn/Đang dọn sau khi xử lý xong sự cố.'))
                if state in ('to_clean', 'cleaning') and room._active_checkin_exists():
                    raise ValidationError(_('Không thể chuyển phòng sang trạng thái dọn khi vẫn có khách.'))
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
            'floor',
            'capacity',
            'image_1920',
            'image_url',
            'gallery_urls',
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
            if room.state == 'to_clean' and self.env['homestay.housekeeping'].sudo().search_count([
                ('room_id', '=', room.id), ('state', 'in', ('todo', 'in_progress')),
            ], limit=1):
                raise UserError(_('Hãy bắt đầu công việc dọn phòng từ danh sách công việc để đồng bộ trạng thái.'))
            if room.state != 'maintenance':
                room._set_operational_state('cleaning')
        return True

    def action_finish_maintenance(self):
        self._check_manager()
        self.check_access('write')
        self._lock_for_operations()
        if any(room.state != 'maintenance' for room in self):
            raise ValidationError(_('Chỉ phòng đang bảo trì mới được bàn giao cho buồng phòng.'))
        if any(room._has_blocking_complaint() for room in self):
            raise ValidationError(_('QT-06: Phòng vẫn còn phiếu bảo trì/sự cố mức Ngừng khai thác chưa xử lý xong, không thể mở lại phòng!'))
        Housekeeping = self.env['homestay.housekeeping'].sudo()
        for room in self:
            has_in_progress_task = Housekeeping.search_count([
                ('room_id', '=', room.id), ('state', '=', 'in_progress'),
            ], limit=1)
            room._set_operational_state('cleaning' if has_in_progress_task else 'to_clean')
        for room in self:
            if not Housekeeping.search_count([('room_id', '=', room.id), ('state', 'in', ('todo', 'in_progress'))], limit=1):
                Housekeeping.create({
                    'room_id': room.id,
                    'company_id': room.company_id.id,
                    'task_type': 'maintenance',
                    'note': _('Dọn phòng sau bảo trì/sửa chữa.'),
                })
        return True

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
            pending_tasks = self.env['homestay.housekeeping'].sudo().search_count([
                ('room_id', '=', room.id),
                ('state', 'in', ('todo', 'in_progress')),
            ], limit=1)
            pending_booking = self.env['homestay.booking'].sudo().search_count([
                ('room_id', '=', room.id), ('state', '=', 'checkout'),
                ('housekeeping_done', '=', False),
            ], limit=1)
            if pending_tasks or pending_booking:
                raise UserError(_('Hãy hoàn thành công việc dọn phòng và checklist trước khi mở lại phòng.'))
            room._set_operational_state(room._ready_state())
        return True

    def unlink(self):
        if not self.env.user.has_group('homestay_booking.group_homestay_manager'):
            raise AccessError(_('Chỉ Quản lý mới được xóa phòng.'))
        for room in self:
            if room.booking_ids:
                raise ValidationError(_('Không thể xóa phòng đã có lịch sử thuê.'))
        return super().unlink()
