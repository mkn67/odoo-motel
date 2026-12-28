from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

class HomestayComplaint(models.Model):
    _name = 'homestay.complaint'
    _description = 'Phiếu khiếu nại & bảo trì'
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

    name = fields.Char(string='Mã phiếu', required=True, readonly=True, copy=False, index=True, default='Mới')
    ticket_type = fields.Selection([
        ('complaint', 'Khiếu nại khách hàng'),
        ('maintenance', 'Bảo trì & Sửa chữa'),
    ], string='Loại phiếu', required=True, default='complaint', tracking=True, index=True)
    company_id = fields.Many2one('res.company', string='Công ty', required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one('res.currency', string='Tiền tệ', related='company_id.currency_id', store=True, readonly=True)
    booking_id = fields.Many2one('homestay.booking', string='Phiếu thuê', check_company=True, ondelete='restrict', index=True)
    partner_id = fields.Many2one('res.partner', string='Khách hàng', required=False, check_company=True, ondelete='restrict')
    room_id = fields.Many2one('homestay.room', string='Phòng', check_company=True, ondelete='restrict', index=True)
    room_type = fields.Selection(related='room_id.room_type', store=True, string='Loại phòng')
    category = fields.Selection([
        ('cleanliness', 'Vệ sinh phòng'), ('equipment', 'Hỏng thiết bị'), ('billing', 'Tính phí sai'),
        ('amenities', 'Thiếu tiện nghi'), ('service', 'Phục vụ'), ('other', 'Khác'),
    ], string='Loại sự cố / khiếu nại', required=True, default='equipment', tracking=True)
    description = fields.Text(string='Nội dung', required=True)
    priority = fields.Selection([
        ('0', 'Thông thường'), ('1', 'Cao'), ('2', 'Khẩn'),
    ], string='Mức ưu tiên', required=True, default='0', tracking=True)
    severity = fields.Selection([
        ('low', 'Thấp (không khóa phòng)'),
        ('high', 'Nghiêm trọng (khóa phòng)'),
    ], string='Mức độ sự cố', required=True, default='low', tracking=True)
    department = fields.Selection([
        ('reception', 'Lễ tân'), ('housekeeping', 'Buồng phòng'), ('maintenance', 'Kỹ thuật'),
        ('warehouse', 'Kho'), ('accounting', 'Kế toán'),
    ], string='Bộ phận xử lý', required=True, default='reception', tracking=True)
    assigned_user_id = fields.Many2one('res.users', string='Người xử lý', tracking=True)
    blocks_room = fields.Boolean(string='Chặn nhận khách cho phòng', tracking=True)
    desired_action = fields.Selection([
        ('change_room', 'Đổi phòng'),
        ('urgent_repair', 'Hỗ trợ kỹ thuật gấp'),
        ('refund_discount', 'Hoàn / giảm phí'),
        ('callback', 'Gọi lại tư vấn'),
    ], string='Hướng xử lý mong muốn', tracking=True)
    deadline = fields.Datetime(string='Hạn xử lý', tracking=True)
    cost_amount = fields.Monetary(string='Chi phí sửa chữa / Bồi hoàn', currency_field='currency_id', default=0.0, tracking=True)
    attachment_ids = fields.Many2many(
        'ir.attachment',
        'homestay_complaint_attachment_rel',
        'complaint_id',
        'attachment_id',
        string='Bằng chứng đính kèm',
    )
    state = fields.Selection([
        ('new', 'Mới'), ('assigned', 'Đã phân công'), ('in_progress', 'Đang xử lý'),
        ('acceptance', 'Chờ nghiệm thu'),
        ('resolved', 'Đã giải quyết'), ('closed', 'Đã đóng'),
    ], string='Trạng thái', required=True, default='new', tracking=True, index=True, copy=False)
    resolution = fields.Text(string='Kết quả xử lý', copy=False)
    acceptance_note = fields.Text(string='Ý kiến nghiệm thu', copy=False)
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

    @api.onchange('ticket_type')
    def _onchange_ticket_type(self):
        if self.ticket_type == 'maintenance':
            self.department = 'maintenance'
            if not self.category:
                self.category = 'equipment'

    @api.onchange('severity')
    def _onchange_severity(self):
        if self.severity == 'high':
            self.blocks_room = True
        elif self.severity == 'low':
            self.blocks_room = False

    @api.onchange('department')
    def _onchange_department(self):
        self.assigned_user_id = False

    @api.constrains('ticket_type', 'booking_id', 'room_id', 'partner_id', 'blocks_room', 'severity', 'description', 'cost_amount')
    def _check_complaint_details(self):
        for complaint in self:
            if not (complaint.description or '').strip():
                raise ValidationError(_('Vui lòng nhập nội dung phiếu.'))
            if complaint.cost_amount < 0:
                raise ValidationError(_('Chi phí / Bồi hoàn không được âm.'))
            if complaint.ticket_type == 'complaint' and not complaint.partner_id:
                raise ValidationError(_('QT-06: Phiếu khiếu nại khách hàng bắt buộc chọn Khách hàng.'))
            if complaint.ticket_type == 'maintenance' and not complaint.room_id:
                raise ValidationError(_('QT-06: Phiếu bảo trì/sửa chữa bắt buộc chọn Phòng.'))
            if (complaint.blocks_room or complaint.severity == 'high') and not complaint.room_id:
                raise ValidationError(_('Cần chọn phòng khi đánh dấu sự cố nghiêm trọng / chặn nhận khách.'))
            booking = complaint.booking_id
            if booking and (complaint.room_id != booking.room_id or (
                booking.partner_id and complaint.partner_id and complaint.partner_id != booking.partner_id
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

    def _check_can_create(self, ticket_type):
        user = self.env.user
        if user.has_group('homestay_booking.group_homestay_manager') or user.has_group('homestay_booking.group_homestay_reception'):
            return
        if ticket_type == 'maintenance' and (
            user.has_group('homestay_booking.group_homestay_housekeeping')
            or user.has_group('homestay_booking.group_homestay_maintenance')
        ):
            return
        raise AccessError(_('Bạn không có quyền tạo loại phiếu này.'))

    def _sync_room_maintenance_state(self):
        """Automation E (QT-06): lock room to maintenance or warn Chatter if occupied."""
        for ticket in self:
            if not ticket.room_id:
                continue
            is_blocking = ticket.blocks_room or ticket.severity == 'high'
            if is_blocking and ticket.state not in ('resolved', 'closed'):
                room = ticket.room_id.sudo()
                if room.state == 'occupied':
                    ticket.message_post(
                        body=_('Cảnh báo: Phòng %s đang có khách sử dụng, Quản lý cần điều chuyển phòng trước khi bảo trì.') % room.display_name,
                    )
                elif room.state != 'maintenance':
                    room._set_operational_state('maintenance')

    def _release_room_if_clear(self):
        """Automation E: return a repaired room to its pending housekeeping state."""
        Housekeeping = self.env['homestay.housekeeping'].sudo()
        for ticket in self:
            room = ticket.room_id.sudo()
            if room and room.state == 'maintenance' and not room._has_blocking_complaint():
                active_task = Housekeeping.search([
                    ('room_id', '=', room.id), ('state', '=', 'in_progress'),
                ], limit=1)
                room._set_operational_state('cleaning' if active_task else 'to_clean')
                if not Housekeeping.search_count([('room_id', '=', room.id), ('state', 'in', ('todo', 'in_progress'))], limit=1):
                    Housekeeping.create({
                        'room_id': room.id,
                        'company_id': room.company_id.id,
                        'task_type': 'maintenance',
                        'note': _('Dọn phòng sau khi đóng phiếu bảo trì %s.') % ticket.name,
                    })

    @api.model_create_multi
    def create(self, vals_list):
        values = []
        rooms = self.env['homestay.room']
        defaults = self.default_get(['ticket_type', 'booking_id', 'room_id', 'company_id', 'category', 'blocks_room', 'severity', 'department'])
        for incoming in vals_list:
            vals = dict(defaults, **incoming)
            ticket_type = vals.get('ticket_type') or 'complaint'
            self._check_can_create(ticket_type)
            if vals.get('state', 'new') != 'new' or vals.get('resolved_at') or vals.get('closed_at'):
                raise ValidationError(_('Phiếu mới phải bắt đầu ở trạng thái Mới.'))
            vals.update(state='new', resolved_at=False, closed_at=False, resolution=False)
            if vals.get('severity') == 'high':
                vals['blocks_room'] = True
            booking = self.env['homestay.booking'].sudo().browse(vals.get('booking_id'))
            if booking:
                if not vals.get('room_id'):
                    vals['room_id'] = booking.room_id.id
                if 'company_id' not in incoming and not self.env.context.get('default_company_id'):
                    vals['company_id'] = booking.company_id.id
                if not vals.get('partner_id'):
                    vals['partner_id'] = booking.partner_id.id
            if ticket_type == 'maintenance' and 'department' not in incoming:
                vals['department'] = 'maintenance'
            elif vals.get('category') in self._category_departments and not vals.get('department'):
                vals['department'] = self._category_departments[vals['category']]
            company = self.env['res.company'].browse(vals.get('company_id', self.env.company.id))
            if company not in self.env.companies:
                raise AccessError(_('Bạn không có quyền lập phiếu cho công ty này.'))
            vals['name'] = self.env['ir.sequence'].with_company(company).next_by_code('homestay.complaint')
            rooms |= self.env['homestay.room'].browse(vals.get('room_id'))
            values.append(vals)
        if rooms:
            rooms.check_access('read')
            rooms._lock_for_operations()
        records = super().create(values)
        records._sync_room_maintenance_state()
        records._bind_attachments()
        return records

    def _bind_attachments(self):
        for complaint in self:
            unbound = complaint.sudo().attachment_ids.filtered(
                lambda att: not att.res_id or att.res_model != 'homestay.complaint'
            )
            if unbound:
                unbound.write({
                    'res_model': 'homestay.complaint',
                    'res_id': complaint.id,
                })

    def write(self, vals):
        self.check_access('write')
        if 'acceptance_note' in vals:
            if not self.env.user.has_group('homestay_booking.group_homestay_manager'):
                raise AccessError(_('Chỉ Quản lý được ghi ý kiến nghiệm thu.'))
            if self.filtered(lambda ticket: ticket.ticket_type != 'maintenance' or ticket.state != 'acceptance'):
                raise UserError(_('Chỉ ghi ý kiến cho phiếu bảo trì chờ nghiệm thu.'))
        if {'name', 'state', 'resolved_at', 'closed_at'} & vals.keys():
            raise AccessError(_('Hãy dùng nút nghiệp vụ để cập nhật trạng thái phiếu.'))
        if 'severity' in vals and 'blocks_room' not in vals:
            vals = dict(vals, blocks_room=(vals['severity'] == 'high'))
        intake_fields = {
            'ticket_type', 'booking_id', 'partner_id', 'room_id', 'company_id', 'category', 'description',
            'priority', 'severity', 'department', 'assigned_user_id', 'blocks_room',
        }
        processing_fields = {'resolution', 'cost_amount', 'attachment_ids', 'deadline', 'desired_action'}
        changes_intake = bool(intake_fields.intersection(vals))
        changes_processing = bool(processing_fields.intersection(vals))
        if changes_intake:
            for record in self:
                target_type = vals.get('ticket_type', record.ticket_type)
                self._check_can_create(target_type)
            new_room = self.env['homestay.room'].browse(vals.get('room_id'))
            if new_room:
                new_room.check_access('read')
            (self.room_id | new_room)._lock_for_operations()
            if any(complaint.state != 'new' for complaint in self):
                raise UserError(_('Chỉ sửa thông tin tiếp nhận khi phiếu còn mới.'))
        if changes_processing:
            if 'resolution' in vals:
                self._check_processor()
                if any(complaint.state != 'in_progress' for complaint in self):
                    raise UserError(_('Chỉ ghi kết quả khi phiếu đang xử lý.'))
            else:
                if any(complaint.state not in ('new', 'assigned', 'in_progress') for complaint in self):
                    raise UserError(_('Không thể cập nhật thông tin này khi phiếu đã giải quyết hoặc đã đóng.'))
                if any(complaint.state != 'new' for complaint in self):
                    self._check_processor()
        res = super().write(vals)
        if 'attachment_ids' in vals:
            self._bind_attachments()
        if {'severity', 'blocks_room', 'room_id'}.intersection(vals):
            self._sync_room_maintenance_state()
        return res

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
            raise UserError(_('Không thể chuyển phiếu từ trạng thái hiện tại.'))
        return super().write(dict(values, state=target))

    def action_assign(self):
        self.ensure_one()
        self._check_can_create(self.ticket_type)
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
            raise UserError(_('QT-06: Vui lòng ghi kết quả xử lý trước khi hoàn tất.'))
        target = 'acceptance' if self.ticket_type == 'maintenance' else 'resolved'
        self._change_state('in_progress', target, resolved_at=fields.Datetime.now(), acceptance_note=False)
        self.activity_feedback(['homestay_booking.activity_type_homestay_complaint'], feedback=self.resolution)
        if self.ticket_type != 'maintenance':
            self._release_room_if_clear()
        return True

    def action_close(self):
        self.ensure_one()
        user = self.env.user
        is_manager = user.has_group('homestay_booking.group_homestay_manager')
        if self.cost_amount > 0 and not is_manager:
            raise AccessError(_('QT-06: Chỉ Quản lý mới được phép chốt đóng phiếu có Chi phí / Bồi hoàn > 0.'))
        if self.ticket_type == 'maintenance':
            if not is_manager:
                raise AccessError(_('Chỉ Quản lý được nghiệm thu và đóng phiếu bảo trì.'))
            self._change_state('acceptance', 'closed', closed_at=fields.Datetime.now())
            self.message_post(body=_('Quản lý đã nghiệm thu đạt.'))
        else:
            self._check_reception()
            self._change_state('resolved', 'closed', closed_at=fields.Datetime.now())
        self._release_room_if_clear()
        return True

    def action_reopen(self):
        self.ensure_one()
        self._check_can_create(self.ticket_type)
        self._check_assignee()
        if self.ticket_type == 'maintenance':
            if not self.env.user.has_group('homestay_booking.group_homestay_manager'):
                raise AccessError(_('Chỉ Quản lý được trả phiếu bảo trì chưa đạt nghiệm thu.'))
            reason = (self.acceptance_note or '').strip()
            if not reason:
                raise UserError(_('Cần ghi lý do chưa đạt nghiệm thu.'))
            self._change_state('acceptance', 'assigned', resolved_at=False, resolution=False)
            self.message_post(body=_('Nghiệm thu chưa đạt: %s') % reason)
        else:
            self._change_state('resolved', 'assigned', resolved_at=False, resolution=False)
        self.activity_schedule('homestay_booking.activity_type_homestay_complaint', user_id=self.assigned_user_id.id)
        self._sync_room_maintenance_state()
        return True

    def unlink(self):
        self.check_access('unlink')
        self.room_id._lock_for_operations()
        if any(complaint.state != 'new' for complaint in self):
            raise UserError(_('Chỉ xóa được phiếu chưa phân công.'))
        return super().unlink()
