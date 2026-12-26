from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


class HomestayHousekeeping(models.Model):
    _name = 'homestay.housekeeping'
    _description = 'Công việc dọn phòng'
    _rec_name = 'room_id'
    _order = 'id desc'

    _sql_constraints = [
        ('unique_booking', 'unique(booking_id)', 'Mỗi phiếu thuê chỉ có một công việc dọn phòng.'),
    ]

    booking_id = fields.Many2one('homestay.booking', string='Phiếu thuê', required=False, ondelete='restrict', index=True)
    room_id = fields.Many2one('homestay.room', string='Phòng', required=True, index=True, ondelete='restrict')
    company_id = fields.Many2one('res.company', string='Công ty', required=True, index=True, default=lambda self: self.env.company)
    task_type = fields.Selection([
        ('checkout', 'Dọn sau trả phòng'),
        ('maintenance', 'Dọn sau bảo trì'),
    ], string='Loại công việc', required=True, default='checkout')

    @api.model_create_multi
    def create(self, vals_list):
        Booking = self.env['homestay.booking'].sudo()
        Room = self.env['homestay.room'].sudo()
        values = []
        for incoming in vals_list:
            vals = dict(incoming)
            if vals.get('booking_id'):
                booking = Booking.browse(vals['booking_id']).exists()
                if booking:
                    vals.setdefault('room_id', booking.room_id.id)
                    vals.setdefault('company_id', booking.company_id.id)
                    vals.setdefault('task_type', 'checkout')
            elif vals.get('room_id'):
                room = Room.browse(vals['room_id']).exists()
                if room:
                    vals.setdefault('company_id', room.company_id.id)
                    vals.setdefault('task_type', 'maintenance')
            values.append(vals)
        return super().create(values)
    assigned_user_id = fields.Many2one('res.users', string='Người phụ trách')
    state = fields.Selection([
        ('todo', 'Chờ dọn'), ('in_progress', 'Đang dọn'), ('done', 'Đã dọn'),
    ], required=True, default='todo', string='Trạng thái')
    note = fields.Text(string='Ghi chú vệ sinh và kiểm tra')
    started_at = fields.Datetime(string='Bắt đầu lúc', readonly=True)
    checklist_bed = fields.Boolean(string='Thay ga gối & dọn giường')
    checklist_bathroom = fields.Boolean(string='Vệ sinh nhà tắm & khử mùi')
    checklist_amenities = fields.Boolean(string='Bổ sung đồ dùng & minibar')
    checklist_equipment = fields.Boolean(string='Kiểm tra điện, nước, điều hòa')
    completed_at = fields.Datetime(string='Hoàn thành lúc', readonly=True)
    completed_by = fields.Many2one('res.users', string='Người xác nhận', readonly=True)
    checklist_progress = fields.Integer(compute='_compute_checklist_progress', string='Tiến độ checklist')

    @api.depends('checklist_bed', 'checklist_bathroom', 'checklist_amenities', 'checklist_equipment')
    def _compute_checklist_progress(self):
        for task in self:
            done = sum(1 for flag in (task.checklist_bed, task.checklist_bathroom, task.checklist_amenities, task.checklist_equipment) if flag)
            task.checklist_progress = int(round(100.0 * done / 4))

    @api.constrains('assigned_user_id', 'booking_id')
    def _check_assignee(self):
        for task in self.filtered('assigned_user_id'):
            user = task.assigned_user_id.sudo()
            if not user.active or task.company_id not in user.company_ids or not user.has_group(
                'homestay_booking.group_homestay_housekeeping',
            ):
                raise ValidationError(_('Hãy chọn nhân viên buồng phòng thuộc công ty của phiếu thuê.'))

    def write(self, vals):
        self.check_access('write')
        if set(vals) & {'booking_id', 'state', 'started_at', 'completed_at', 'completed_by'}:
            raise AccessError(_('Hãy cập nhật công việc dọn phòng qua nút nghiệp vụ.'))
        if 'assigned_user_id' in vals:
            self.room_id._check_manager()
        elif vals:
            self._check_operator()
        self.room_id._lock_for_operations()
        if any(task.state == 'done' for task in self):
            raise UserError(_('Công việc dọn phòng đã hoàn thành.'))
        return super().write(vals)

    def _check_operator(self):
        self.check_access('write')
        self.room_id._check_housekeeping_or_manager()
        if not self.env.user.has_group('homestay_booking.group_homestay_manager') and any(
            task.assigned_user_id and task.assigned_user_id != self.env.user for task in self
        ):
            raise AccessError(_('Công việc đã được giao cho nhân viên khác.'))

    def action_start(self):
        self._check_operator()
        self.room_id._lock_for_operations()
        for task in self:
            if task.state != 'todo':
                raise UserError(_('Chỉ công việc đang chờ dọn mới được bắt đầu.'))
            if task.room_id._has_blocking_complaint():
                raise UserError(_('Phòng còn sự cố/bảo trì chặn nhận khách; hãy xử lý phiếu trước khi dọn.'))
            if task.room_id.state == 'to_clean':
                task.room_id._set_operational_state('cleaning')
            elif task.room_id.state != 'cleaning':
                raise UserError(_('Phòng phải ở trạng thái Chờ dọn hoặc Đang dọn mới có thể bắt đầu công việc.'))
            values = {'state': 'in_progress', 'started_at': fields.Datetime.now()}
            if not task.assigned_user_id and self.env.user.has_group('homestay_booking.group_homestay_housekeeping'):
                values['assigned_user_id'] = self.env.uid
            super(HomestayHousekeeping, task).write(values)
        return True

    def action_report_maintenance(self):
        self.ensure_one()
        self._check_operator()
        if self.state == 'done':
            raise UserError(_('Không thể báo sự cố từ công việc đã hoàn thành.'))
        action = self.room_id.action_report_broken()
        context = dict(action.get('context', {}))
        context.update({
            'default_booking_id': self.booking_id.id or False,
            'default_description': _('Phát hiện trong lúc dọn phòng; vui lòng mô tả hiện trạng.'),
        })
        action['context'] = context
        return action

    def action_done(self):
        self._check_operator()
        self.room_id._lock_for_operations()
        for task in self:
            if task.state == 'done':
                raise UserError(_('Công việc dọn phòng đã hoàn thành.'))
            if task.state != 'in_progress':
                raise UserError(_('Hãy bấm Bắt đầu dọn trước khi xác nhận hoàn thành.'))
            if task.booking_id and (task.booking_id.state != 'checkout' or task.room_id._active_checkin_exists()):
                raise UserError(_('Chỉ xác nhận đã dọn sau khi khách trả phòng.'))
            if not task.booking_id and task.room_id._active_checkin_exists():
                raise UserError(_('Không thể xác nhận đã dọn khi phòng đang có khách.'))
            missing = [
                label for field_name, label in (
                    ('checklist_bed', _('Thay ga gối & dọn giường')),
                    ('checklist_bathroom', _('Vệ sinh nhà tắm & khử mùi')),
                    ('checklist_amenities', _('Bổ sung đồ dùng & minibar')),
                    ('checklist_equipment', _('Kiểm tra điện, nước, điều hòa')),
                )
                if not task[field_name]
            ]
            if missing:
                raise UserError(_('Hoàn thành checklist trước khi xác nhận: %s') % ', '.join(missing))
            super(HomestayHousekeeping, task).write({
                'state': 'done', 'completed_at': fields.Datetime.now(), 'completed_by': self.env.uid,
            })
            if task.booking_id:
                task.booking_id._mark_housekeeping_done()
            room = task.room_id
            has_pending_task = self.env['homestay.housekeeping'].sudo().search_count([
                ('room_id', '=', room.id), ('state', 'in', ('todo', 'in_progress')),
            ], limit=1)
            has_pending_checkout = self.env['homestay.booking'].sudo().search_count([
                ('room_id', '=', room.id), ('state', '=', 'checkout'), ('housekeeping_done', '=', False),
            ], limit=1)
            if (
                room.state == 'cleaning'
                and not has_pending_task
                and not has_pending_checkout
                and not room._has_blocking_complaint()
            ):
                room._set_operational_state(room._ready_state())
            if task.booking_id:
                task.booking_id._try_auto_done()
        return True
