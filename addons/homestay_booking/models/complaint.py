from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


class HomestayComplaint(models.Model):
    _name = 'homestay.complaint'
    _description = 'Phiếu khiếu nại'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'
    _check_company_auto = True

    _department_groups = {
        'reception': 'group_homestay_reception',
        'housekeeping': 'group_homestay_housekeeping',
        'maintenance': 'group_homestay_maintenance',
        'warehouse': 'group_homestay_warehouse_keeper',
        'accounting': 'group_homestay_accountant',
    }
    _category_departments = {
        'cleanliness': 'housekeeping', 'equipment': 'maintenance', 'billing': 'accounting',
        'amenities': 'warehouse', 'service': 'reception', 'other': 'reception',
    }

    name = fields.Char(string='Mã khiếu nại', required=True, readonly=True, copy=False, index=True, default='Mới')
    company_id = fields.Many2one('res.company', string='Công ty', required=True, default=lambda self: self.env.company)
    booking_id = fields.Many2one('homestay.booking', string='Phiếu thuê', check_company=True, ondelete='restrict', index=True)
    partner_id = fields.Many2one('res.partner', string='Khách hàng', required=True, check_company=True, ondelete='restrict')
    room_id = fields.Many2one('homestay.room', string='Phòng', check_company=True, ondelete='restrict', index=True)
    category = fields.Selection([
        ('cleanliness', 'Vệ sinh phòng'), ('equipment', 'Hỏng thiết bị'), ('billing', 'Tính phí sai'),
        ('amenities', 'Thiếu tiện nghi'), ('service', 'Phục vụ'), ('other', 'Khác'),
    ], string='Loại khiếu nại', required=True, tracking=True)
    description = fields.Text(string='Nội dung', required=True)
    priority = fields.Selection([
        ('0', 'Thông thường'), ('1', 'Cao'), ('2', 'Khẩn'),
    ], string='Mức ưu tiên', required=True, default='0', tracking=True)
    department = fields.Selection([
        ('reception', 'Lễ tân'), ('housekeeping', 'Buồng phòng'), ('maintenance', 'Kỹ thuật'),
        ('warehouse', 'Kho'), ('accounting', 'Kế toán'),
    ], string='Bộ phận xử lý', required=True, default='reception', tracking=True)
    assigned_user_id = fields.Many2one('res.users', string='Người xử lý', tracking=True)
    blocks_room = fields.Boolean(string='Chặn nhận khách cho phòng', tracking=True)
    state = fields.Selection([
        ('new', 'Mới'), ('assigned', 'Đã phân công'), ('in_progress', 'Đang xử lý'),
        ('resolved', 'Đã giải quyết'), ('closed', 'Đã đóng'),
    ], string='Trạng thái', required=True, default='new', tracking=True, index=True, copy=False)
    resolution = fields.Text(string='Kết quả xử lý', copy=False)
    resolved_at = fields.Datetime(string='Giải quyết lúc', readonly=True, copy=False)
    closed_at = fields.Datetime(string='Đóng phiếu lúc', readonly=True, copy=False)
    can_manage = fields.Boolean(compute='_compute_can_manage')

    @api.depends_context('uid')
    def _compute_can_manage(self):
        self.can_manage = self.env.user.has_group('homestay_booking.group_homestay_manager')

    @api.onchange('booking_id')
    def _onchange_booking_id(self):
        if self.booking_id:
            self.company_id = self.booking_id.company_id
            self.partner_id = self.booking_id.partner_id
            self.room_id = self.booking_id.room_id

    @api.onchange('category')
    def _onchange_category(self):
        if self.category:
            self.department = self._category_departments[self.category]

    @api.onchange('department')
    def _onchange_department(self):
        self.assigned_user_id = False

    @api.constrains('booking_id', 'room_id', 'partner_id', 'blocks_room', 'description')
    def _check_complaint_details(self):
        for complaint in self:
            if not (complaint.description or '').strip():
                raise ValidationError(_('Vui lòng nhập nội dung khiếu nại.'))
            if complaint.blocks_room and not complaint.room_id:
                raise ValidationError(_('Cần chọn phòng khi đánh dấu chặn nhận khách.'))
            booking = complaint.booking_id
            if booking and (complaint.room_id != booking.room_id or (
                booking.partner_id and complaint.partner_id != booking.partner_id
            )):
                raise ValidationError(_('Phòng và khách hàng phải khớp với phiếu thuê.'))

    @api.constrains('assigned_user_id', 'department', 'company_id')
    def _check_assignee(self):
        for complaint in self.filtered('assigned_user_id'):
            user = complaint.assigned_user_id.sudo()
            group = self._department_groups[complaint.department]
            if not user.active or complaint.company_id not in user.company_ids or not user.has_group(f'homestay_booking.{group}'):
                raise ValidationError(_('Người xử lý phải thuộc đúng bộ phận và công ty của phiếu.'))

    def _check_reception(self):
        self.env['homestay.booking']._check_reception_or_manager()

    @api.model_create_multi
    def create(self, vals_list):
        self._check_reception()
        values = []
        rooms = self.env['homestay.room']
        defaults = self.default_get(['booking_id', 'room_id', 'company_id', 'category', 'blocks_room'])
        for incoming in vals_list:
            vals = dict(defaults, **incoming)
            if vals.get('state', 'new') != 'new' or vals.get('resolved_at') or vals.get('closed_at'):
                raise ValidationError(_('Phiếu mới phải bắt đầu ở trạng thái Mới.'))
            vals.update(state='new', resolved_at=False, closed_at=False, resolution=False)
            booking = self.env['homestay.booking'].browse(vals.get('booking_id'))
            if booking:
                booking.check_access('read')
                if not vals.get('room_id'):
                    vals['room_id'] = booking.room_id.id
                if 'company_id' not in incoming and not self.env.context.get('default_company_id'):
                    vals['company_id'] = booking.company_id.id
                if not vals.get('partner_id'):
                    vals['partner_id'] = booking.partner_id.id
            if vals.get('category') in self._category_departments:
                vals.setdefault('department', self._category_departments[vals['category']])
            company = self.env['res.company'].browse(vals.get('company_id', self.env.company.id))
            if company not in self.env.companies:
                raise AccessError(_('Bạn không có quyền lập phiếu cho công ty này.'))
            vals['name'] = self.env['ir.sequence'].with_company(company).next_by_code('homestay.complaint')
            rooms |= self.env['homestay.room'].browse(vals.get('room_id'))
            values.append(vals)
        if rooms:
            rooms.check_access('read')
            rooms._lock_for_operations()
        return super().create(values)

    def write(self, vals):
        self.check_access('write')
        if {'name', 'state', 'resolved_at', 'closed_at'} & vals.keys():
            raise AccessError(_('Hãy dùng nút nghiệp vụ để cập nhật trạng thái khiếu nại.'))
        intake_fields = {
            'booking_id', 'partner_id', 'room_id', 'company_id', 'category', 'description',
            'priority', 'department', 'assigned_user_id', 'blocks_room',
        }
        changes_intake = bool(intake_fields.intersection(vals))
        if changes_intake:
            self._check_reception()
            new_room = self.env['homestay.room'].browse(vals.get('room_id'))
            if new_room:
                new_room.check_access('read')
            (self.room_id | new_room)._lock_for_operations()
            if any(complaint.state != 'new' for complaint in self):
                raise UserError(_('Chỉ sửa thông tin tiếp nhận khi phiếu còn mới.'))
        if 'resolution' in vals:
            self._check_processor()
            if any(complaint.state != 'in_progress' for complaint in self):
                raise UserError(_('Chỉ ghi kết quả khi phiếu đang xử lý.'))
        return super().write(vals)

    def _check_processor(self):
        self.check_access('write')
        if not self.env.user.has_group('homestay_booking.group_homestay_manager') and any(
            complaint.assigned_user_id != self.env.user for complaint in self
        ):
            raise AccessError(_('Chỉ người được giao hoặc quản lý mới được xử lý phiếu.'))

    def _change_state(self, source, target, **values):
        self.ensure_one()
        self.check_access('write')
        self.room_id._lock_for_operations()
        if self.state != source:
            raise UserError(_('Không thể chuyển phiếu khiếu nại từ trạng thái hiện tại.'))
        return super().write(dict(values, state=target))

    def action_assign(self):
        self.ensure_one()
        self._check_reception()
        if not self.assigned_user_id:
            raise UserError(_('Hãy chọn người xử lý trước khi phân công.'))
        self._check_assignee()
        self._change_state('new', 'assigned')
        self.activity_schedule('homestay_booking.activity_type_homestay_complaint', user_id=self.assigned_user_id.id)
        return True

    def action_start(self):
        self._check_processor()
        return self._change_state('assigned', 'in_progress')

    def action_resolve(self):
        self._check_processor()
        if not (self.resolution or '').strip():
            raise UserError(_('Vui lòng ghi kết quả xử lý.'))
        self._change_state('in_progress', 'resolved', resolved_at=fields.Datetime.now())
        self.activity_feedback(['homestay_booking.activity_type_homestay_complaint'], feedback=self.resolution)
        return True

    def action_close(self):
        self._check_reception()
        return self._change_state('resolved', 'closed', closed_at=fields.Datetime.now())

    def action_reopen(self):
        self.ensure_one()
        self._check_reception()
        self._check_assignee()
        self._change_state('resolved', 'assigned', resolved_at=False, resolution=False)
        self.activity_schedule('homestay_booking.activity_type_homestay_complaint', user_id=self.assigned_user_id.id)
        return True

    def unlink(self):
        self.check_access('unlink')
        self.room_id._lock_for_operations()
        if any(complaint.state != 'new' for complaint in self):
            raise UserError(_('Chỉ xóa được phiếu khiếu nại chưa phân công.'))
        return super().unlink()
