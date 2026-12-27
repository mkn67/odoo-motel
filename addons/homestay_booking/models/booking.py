import math
import secrets
from datetime import timedelta

from markupsafe import Markup

from odoo import SUPERUSER_ID, _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import html_escape


class HomestayBooking(models.Model):
    _name = 'homestay.booking'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Phiếu thuê phòng nhà nghỉ'
    _order = 'planned_checkin_datetime desc, id desc'

    _holding_states = ('confirmed', 'ready_checkin', 'checked_in', 'checkin')

    name = fields.Char(
        string='Mã phiếu thuê',
        required=True,
        copy=False,
        readonly=True,
        default='New',
        index=True,
    )
    partner_id = fields.Many2one('res.partner', string='Khách hàng')
    qr_token = fields.Char(copy=False, readonly=True, index=True, groups='homestay_booking.group_homestay_reception,homestay_booking.group_homestay_manager')
    checkin_token = fields.Char(copy=False, readonly=True, index=True)
    guest_name = fields.Char(string='Tên khách lưu trú', required=True)
    guest_phone = fields.Char(string='Số điện thoại')
    guest_id_card = fields.Char(string='Số CCCD/Hộ chiếu')
    id_card_verified = fields.Boolean(string='Đã xác minh CCCD', tracking=True)
    cancel_reason = fields.Text(string='Lý do hủy', tracking=True)
    room_id = fields.Many2one(
        'homestay.room',
        string='Phòng thuê',
        required=True,
        ondelete='restrict',
        index=True,
    )
    @api.model
    def _default_planned_checkin(self):
        return fields.Datetime.now().replace(second=0, microsecond=0)

    @api.model
    def _default_planned_checkout(self):
        return fields.Datetime.now().replace(second=0, microsecond=0) + timedelta(hours=18)

    planned_checkin_datetime = fields.Datetime(
        string='Nhận phòng dự kiến',
        required=True,
        default=lambda self: self._default_planned_checkin(),
    )
    planned_checkout_datetime = fields.Datetime(
        string='Trả phòng dự kiến',
        required=True,
        default=lambda self: self._default_planned_checkout(),
    )
    actual_checkin_datetime = fields.Datetime(
        string='Nhận phòng thực tế',
        readonly=True,
        copy=False,
    )
    actual_checkout_datetime = fields.Datetime(
        string='Trả phòng thực tế',
        readonly=True,
        copy=False,
    )
    occupied_from = fields.Datetime(compute='_compute_occupied_from', store=True, index=True)
    pricing_type = fields.Selection(
        [
            ('hourly', 'Theo giờ'),
            ('overnight', 'Qua đêm'),
            ('daily', 'Theo ngày'),
        ],
        string='Hình thức thuê',
        required=True,
        default='overnight',
    )
    room_rate = fields.Monetary(
        string='Đơn giá áp dụng',
        required=True,
        readonly=True,
        currency_field='currency_id',
    )
    billing_units = fields.Float(
        string='Số giờ/đêm/ngày tính tiền',
        compute='_compute_amounts',
        store=True,
    )
    room_amount = fields.Monetary(
        string='Tiền phòng',
        compute='_compute_amounts',
        store=True,
        currency_field='currency_id',
    )
    service_line_ids = fields.One2many(
        'homestay.service.line',
        'booking_id',
        string='Dịch vụ/phụ thu',
    )
    service_amount = fields.Monetary(
        string='Tiền dịch vụ/phụ thu',
        compute='_compute_amounts',
        store=True,
        currency_field='currency_id',
    )
    payment_ids = fields.One2many(
        'homestay.payment',
        'booking_id',
        string='Các khoản thanh toán',
    )
    deposit = fields.Monetary(
        string='Tiền cọc',
        compute='_compute_payment_totals',
        store=True,
        currency_field='currency_id',
    )
    amount_paid = fields.Monetary(
        string='Tổng đã thanh toán',
        compute='_compute_payment_totals',
        store=True,
        currency_field='currency_id',
    )
    total_amount = fields.Monetary(
        string='Tổng phải thanh toán',
        compute='_compute_amounts',
        store=True,
        currency_field='currency_id',
    )
    balance_due = fields.Monetary(
        string='Còn thiếu (+)/tiền thừa (-)',
        compute='_compute_amounts',
        store=True,
        currency_field='currency_id',
    )
    state = fields.Selection(
        [
            ('draft', 'Nháp (tương thích dữ liệu cũ)'),
            ('pending', 'Chờ xác nhận'),
            ('confirmed', 'Đã xác nhận'),
            ('ready_checkin', 'Đã thanh toán – Chờ Check-in'),
            ('checked_in', 'Đang lưu trú'),
            ('checkin', 'Đang lưu trú (tương thích dữ liệu cũ)'),
            ('checkout', 'Đã trả phòng'),
            ('done', 'Hoàn tất'),
            ('cancelled', 'Đã hủy'),
        ],
        string='Trạng thái',
        required=True,
        default='pending',
        index=True,
    )
    payment_status = fields.Selection(
        [
            ('unpaid', 'Chưa thanh toán'),
            ('deposit_paid', 'Đã đặt cọc'),
            ('paid', 'Đã thanh toán'),
        ],
        string='Trạng thái thanh toán',
        compute='_compute_payment_status',
        store=False,
    )
    housekeeping_done = fields.Boolean(string='Đã xác nhận dọn phòng', copy=False, readonly=True)
    housekeeping_notified = fields.Boolean(string='Đã thông báo dọn phòng', copy=False, readonly=True, default=False)
    housekeeping_ids = fields.One2many('homestay.housekeeping', 'booking_id', string='Công việc dọn phòng')
    complaint_ids = fields.One2many('homestay.complaint', 'booking_id', string='Phiếu khiếu nại')
    payment_count = fields.Integer(compute='_compute_related_counts')
    complaint_count = fields.Integer(compute='_compute_related_counts')
    housekeeping_count = fields.Integer(compute='_compute_related_counts')
    id_card_missing = fields.Boolean(compute='_compute_id_card_missing')

    @api.depends('payment_ids', 'complaint_ids', 'housekeeping_ids')
    def _compute_related_counts(self):
        for booking in self:
            booking.payment_count = len(booking.payment_ids)
            booking.complaint_count = len(booking.complaint_ids)
            booking.housekeeping_count = len(booking.housekeeping_ids)

    @api.depends('guest_id_card', 'state')
    def _compute_id_card_missing(self):
        for booking in self:
            booking.id_card_missing = booking.state in ('draft', 'pending', 'confirmed', 'ready_checkin') and not (booking.guest_id_card or '').strip()
    has_late_fee = fields.Boolean(string='Tách thời gian trả trễ khỏi tiền phòng', copy=False, readonly=True, default=False)
    note = fields.Text(string='Ghi chú')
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

    @api.model_create_multi
    def create(self, vals_list):
        sequence = self.env['ir.sequence']
        room_model = self.env['homestay.room']
        for vals in vals_list:
            vals['qr_token'] = secrets.token_urlsafe(32)
            vals['checkin_token'] = False if vals.get('website_request') else secrets.token_urlsafe(32)
            if vals.get('name', 'New') == 'New':
                vals['name'] = sequence.next_by_code('homestay.booking') or 'New'
            if vals.get('state', 'pending') not in ('draft', 'pending'):
                raise ValidationError(_('Phiếu thuê mới phải bắt đầu ở trạng thái Chờ xác nhận.'))
            vals.update(state='pending', actual_checkin_datetime=False, actual_checkout_datetime=False,
                        housekeeping_done=False, has_late_fee=False)
            if vals.get('room_id') and not vals.get('room_rate'):
                room = room_model.browse(vals['room_id']).exists()
                if room:
                    vals['room_rate'] = self._rate_for(
                        room,
                        vals.get('pricing_type', 'overnight'),
                    )
            if not vals.get('partner_id') and (vals.get('guest_name') or '').strip():
                company_id = vals.get('company_id') or self.env.company.id
                guest_name = vals['guest_name'].strip()
                guest_phone = (vals.get('guest_phone') or '').strip()
                guest_id_card = (vals.get('guest_id_card') or '').strip()
                Partner = self.env['res.partner'].sudo().with_company(company_id)
                partner = Partner
                if guest_id_card:
                    partner = Partner.search([('homestay_id_card', '=', guest_id_card)], limit=1)
                if not partner and guest_phone:
                    partner = Partner.search([
                        '|', ('phone', '=', guest_phone), ('mobile', '=', guest_phone),
                    ], limit=1)
                if partner:
                    if guest_id_card and not (partner.homestay_id_card or '').strip():
                        partner.write({'homestay_id_card': guest_id_card})
                else:
                    partner = Partner.create({
                        'name': guest_name,
                        'phone': guest_phone or False,
                        'homestay_id_card': guest_id_card or False,
                        'company_id': company_id,
                    })
                vals['partner_id'] = partner.id
        return super().create(vals_list)

    def action_print_confirmation(self):
        self.ensure_one()
        self._check_reception_or_manager()
        if self.state == 'draft':
            raise UserError(_('Hãy xác nhận phiếu thuê trước khi in.'))
        if not self.qr_token:
            self.write({'qr_token': secrets.token_urlsafe(32)})
        return self.env.ref('homestay_booking.action_report_booking_confirmation').report_action(self)

    def action_view_complaints(self):
        self.ensure_one()
        self._check_reception_or_manager()
        self.check_access('read')
        action = self.env['ir.actions.actions']._for_xml_id('homestay_booking.action_homestay_complaints')
        action.update({
            'domain': [('booking_id', '=', self.id)],
            'context': {'default_booking_id': self.id, 'default_room_id': self.room_id.id,
                        'default_partner_id': self.partner_id.id, 'default_company_id': self.company_id.id},
        })
        return action

    def action_view_housekeeping(self):
        self.ensure_one()
        self.check_access('read')
        task = self.housekeeping_ids[:1]
        if task:
            task.check_access('read')
            return {
                'type': 'ir.actions.act_window', 'res_model': 'homestay.housekeeping',
                'res_id': task.id, 'view_mode': 'form', 'target': 'current',
            }
        return {
            'type': 'ir.actions.act_window', 'res_model': 'homestay.housekeeping',
            'name': _('Công việc dọn phòng'), 'view_mode': 'list,form',
            'domain': [('booking_id', '=', self.id)], 'context': {'create': False},
        }

    def action_print_receipt(self):
        self.ensure_one()
        self._check_reception_or_manager()
        if self.state == 'draft':
            raise UserError(_('Hãy xác nhận phiếu thuê trước khi in phiếu thanh toán.'))
        return self.env.ref('homestay_booking.action_report_booking_receipt').report_action(self)

    def action_open_payment_wizard(self):
        self.ensure_one()
        self._check_reception_or_manager()
        if self.state in ('done', 'cancelled'):
            raise UserError(_('Không thể ghi nhận thanh toán cho phiếu đã hoàn tất hoặc đã hủy.'))
        return {
            'name': _('Ghi nhận thanh toán / Tiền cọc'),
            'type': 'ir.actions.act_window',
            'res_model': 'homestay.payment.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_booking_id': self.id},
        }

    def get_bank_details(self):
        return self.env['ir.config_parameter'].sudo().get_param(
            'homestay_website_booking.bank_details', ''
        )

    def write(self, vals):
        operational_fields = {
            'actual_checkin_datetime', 'actual_checkout_datetime', 'has_late_fee',
            'housekeeping_done', 'housekeeping_notified',
        }
        if operational_fields.intersection(vals):
            raise AccessError(_('Hãy dùng nút nghiệp vụ để ghi nhận giờ lưu trú hoặc kết quả dọn phòng.'))
        if 'state' in vals and any(booking.state != vals['state'] for booking in self):
            raise ValidationError(_('Hãy dùng nút nghiệp vụ để chuyển trạng thái phiếu thuê.'))
        protected = {
            'room_id',
            'planned_checkin_datetime',
            'planned_checkout_datetime',
            'pricing_type',
            'room_rate',
            'guest_name',
            'guest_phone',
            'guest_id_card',
            'partner_id',
        }
        for booking in self:
            changed_protected = protected.intersection(vals)
            if 'room_id' in vals and vals['room_id'] != booking.room_id.id and booking.complaint_ids:
                raise UserError(_('Phiếu thuê đã có khiếu nại theo phòng. Hãy xử lý bàn giao trước khi đổi phòng.'))
            if 'partner_id' in vals and booking.complaint_ids.filtered(lambda item: item.partner_id.id != vals['partner_id']):
                raise UserError(_('Khách hàng mới không khớp với phiếu khiếu nại của lượt thuê.'))
            if booking.state in ('done', 'cancelled') and changed_protected:
                raise UserError(_('Phiếu đã hoàn tất hoặc đã hủy không thể sửa thông tin thuê.'))
            if booking.state in ('checked_in', 'checkin'):
                forbidden = changed_protected - {'planned_checkout_datetime'}
                if forbidden:
                    raise UserError(_('Chỉ được gia hạn thời gian trả phòng khi khách đang ở.'))
                new_checkout = fields.Datetime.to_datetime(
                    vals.get('planned_checkout_datetime')
                )
                old_checkout = fields.Datetime.to_datetime(
                    booking.planned_checkout_datetime
                )
                if (
                    'planned_checkout_datetime' in vals
                    and (not new_checkout or new_checkout <= old_checkout)
                ):
                    raise ValidationError(
                        _('Thời gian gia hạn phải sau thời gian trả phòng hiện tại.')
                    )
            if booking.state == 'checkout' and (
                changed_protected - ({'partner_id'} if not booking.partner_id and vals.get('partner_id') else set())
            ):
                raise UserError(_('Phiếu đã checkout không thể sửa thông tin thuê.'))
        old_rooms = self.env['homestay.room']
        if {'room_id', 'planned_checkin_datetime', 'planned_checkout_datetime'}.intersection(vals):
            self.check_access('write')
            held = self.filtered(lambda booking: booking.state in self._holding_states)
            old_rooms = held.room_id
            new_room = self.env['homestay.room'].browse(vals.get('room_id'))
            if held and new_room:
                new_room.check_access('read')
            (old_rooms | (new_room if held else self.env['homestay.room']))._lock_for_operations()
            if held and new_room:
                new_room._check_bookable()
        if {'room_id', 'pricing_type'}.intersection(vals) and 'room_rate' not in vals:
            for booking in self:
                room = self.env['homestay.room'].browse(vals.get('room_id', booking.room_id.id))
                super(HomestayBooking, booking).write(dict(
                    vals, room_rate=self._rate_for(room, vals.get('pricing_type', booking.pricing_type)),
                ))
        else:
            super().write(vals)
        if 'room_id' in vals:
            (old_rooms | self.filtered(lambda booking: booking.state in ('confirmed', 'ready_checkin')).room_id)._refresh_reservation_state()
        self._check_financial_values()
        return True

    @api.depends('planned_checkin_datetime', 'actual_checkin_datetime')
    def _compute_occupied_from(self):
        for booking in self:
            booking.occupied_from = min(filter(None, (
                booking.planned_checkin_datetime, booking.actual_checkin_datetime,
            )), default=False)

    @api.onchange('partner_id')
    def _onchange_partner_id(self):
        if self.partner_id:
            if not (self.guest_name or '').strip():
                self.guest_name = self.partner_id.name or ''
            if not (self.guest_phone or '').strip():
                self.guest_phone = self.partner_id.phone or self.partner_id.mobile or ''
            if not (self.guest_id_card or '').strip():
                self.guest_id_card = self.partner_id.homestay_id_card or ''

    @api.onchange('room_id', 'pricing_type')
    def _onchange_room_or_pricing(self):
        for booking in self:
            if booking.room_id:
                booking.room_rate = self._rate_for(booking.room_id, booking.pricing_type)
            if not booking._origin.id and booking.planned_checkin_datetime:
                if booking.pricing_type == 'hourly':
                    booking.planned_checkout_datetime = booking.planned_checkin_datetime + timedelta(hours=2)
                elif booking.pricing_type == 'daily':
                    booking.planned_checkout_datetime = booking.planned_checkin_datetime + timedelta(days=1)

    @api.depends(
        'planned_checkin_datetime',
        'planned_checkout_datetime',
        'actual_checkin_datetime',
        'actual_checkout_datetime',
        'pricing_type',
        'room_rate',
        'has_late_fee',
        'service_line_ids.amount',
        'amount_paid',
    )
    def _compute_amounts(self):
        for booking in self:
            start = booking.actual_checkin_datetime or booking.planned_checkin_datetime
            if booking.has_late_fee and booking.pricing_type in ('overnight', 'daily'):
                end = booking.planned_checkout_datetime
            else:
                end = booking.actual_checkout_datetime or booking.planned_checkout_datetime
            units = 0.0
            if booking.pricing_type == 'hourly':
                booked_seconds = (
                    (booking.planned_checkout_datetime - booking.planned_checkin_datetime).total_seconds()
                    if booking.planned_checkout_datetime and booking.planned_checkin_datetime
                    else 0
                )
                booked_units = math.ceil(max(0, booked_seconds) / 3600)
                if booking.actual_checkin_datetime and booking.actual_checkout_datetime:
                    elapsed_seconds = (
                        booking.actual_checkout_datetime - booking.actual_checkin_datetime
                    ).total_seconds()
                    grace_seconds = self._hourly_grace_minutes() * 60
                    billable_seconds = max(0, elapsed_seconds - grace_seconds)
                else:
                    billable_seconds = booked_seconds
                actual_units = math.ceil(max(0, billable_seconds) / 3600)
                units = max(1, booked_units, actual_units)
            elif start and end and end > start:
                booked_units = (
                    math.ceil((booking.planned_checkout_datetime - booking.planned_checkin_datetime).total_seconds() / 3600 / 24)
                    if booking.planned_checkout_datetime and booking.planned_checkin_datetime
                    and booking.planned_checkout_datetime > booking.planned_checkin_datetime
                    else 0
                )
                actual_units = math.ceil((end - start).total_seconds() / 3600 / 24)
                units = max(1, booked_units, actual_units)
            service_amount = sum(booking.service_line_ids.mapped('amount'))
            room_amount = booking.room_rate * units
            total = room_amount + service_amount
            booking.billing_units = units
            booking.room_amount = room_amount
            booking.service_amount = service_amount
            booking.total_amount = total
            booking.balance_due = total - booking.amount_paid

    @api.depends('payment_ids.amount', 'payment_ids.payment_type')
    def _compute_payment_totals(self):
        for booking in self:
            refunds = booking.payment_ids.filtered(lambda payment: payment.payment_type == 'refund')
            refunded = sum(refunds.mapped('amount'))
            booking.deposit = sum(booking.payment_ids.filtered(lambda item: item.payment_type == 'deposit').mapped('amount')) - refunded
            booking.amount_paid = sum((booking.payment_ids - refunds).mapped('amount')) - refunded

    @api.constrains(
        'room_id',
        'planned_checkin_datetime',
        'planned_checkout_datetime',
        'actual_checkin_datetime',
        'actual_checkout_datetime',
        'state',
    )
    def _check_dates_and_overlap(self):
        for booking in self:
            if booking.planned_checkout_datetime <= booking.planned_checkin_datetime:
                raise ValidationError(
                    _('Thời điểm trả phòng dự kiến phải sau thời điểm nhận phòng.')
                )
            if (
                booking.actual_checkin_datetime
                and booking.actual_checkout_datetime
                and booking.actual_checkout_datetime <= booking.actual_checkin_datetime
            ):
                raise ValidationError(
                    _('Thời điểm trả phòng thực tế phải sau thời điểm nhận phòng thực tế.')
                )
        self._check_overlaps()

    @api.constrains('company_id', 'room_id')
    def _check_room_company(self):
        for booking in self:
            if booking.room_id and booking.room_id.company_id != booking.company_id:
                raise ValidationError(_('Phòng và phiếu thuê phải thuộc cùng công ty.'))

    @api.constrains('room_rate')
    def _check_room_rate(self):
        for booking in self:
            if booking.room_rate < 0:
                raise ValidationError(_('Đơn giá áp dụng không được âm.'))

    def _check_financial_values(self):
        for booking in self:
            if booking.deposit < 0 or booking.amount_paid < 0:
                raise ValidationError(_('Tiền cọc và thanh toán không được âm.'))

    @api.depends('amount_paid', 'total_amount')
    def _compute_payment_status(self):
        for booking in self:
            if booking.amount_paid <= 0:
                booking.payment_status = 'unpaid'
            elif booking.total_amount > 0 and booking.amount_paid >= booking.total_amount:
                booking.payment_status = 'paid'
            else:
                booking.payment_status = 'deposit_paid'

    @api.model
    def _hourly_grace_minutes(self):
        value = self.env['ir.config_parameter'].sudo().get_param(
            'motelhub.hourly_grace_minutes',
            '15',
        )
        try:
            minutes = int(value)
        except (TypeError, ValueError) as error:
            raise ValidationError(_('Tham số motelhub.hourly_grace_minutes phải là số phút nguyên không âm.')) from error
        if minutes < 0:
            raise ValidationError(_('Tham số motelhub.hourly_grace_minutes không được âm.'))
        return minutes

    @api.model
    def _check_room_availability(self, room_id, check_in, check_out, exclude_booking_id=None):
        """Shared room availability check used by website search/create and reception confirmation."""
        room = self.env['homestay.room'].sudo().browse(room_id).exists()
        if not room or not room.active:
            return False
        if room.state == 'maintenance':
            return False
        if room.state in ('to_clean', 'cleaning'):
            return False
        if room.state == 'occupied' and check_in <= fields.Datetime.now() + timedelta(minutes=30):
            return False
        domain = [
            ('room_id', '=', room.id),
            ('state', 'in', ('confirmed', 'ready_checkin', 'checked_in', 'checkin')),
            ('planned_checkin_datetime', '<', check_out),
            ('planned_checkout_datetime', '>', check_in),
        ]
        if exclude_booking_id:
            domain.append(('id', '!=', exclude_booking_id))
        if self.sudo().search_count(domain, limit=1):
            return False
        return True

    @api.model
    def _quote(self, room_id, check_in, check_out, pricing_type, payment_choice='full'):
        room = self.env['homestay.room'].sudo().browse(room_id).exists()
        if not room or pricing_type not in ('hourly', 'overnight', 'daily'):
            raise UserError(_('Phòng hoặc hình thức thuê không hợp lệ.'))
        if not check_in or not check_out or check_out <= check_in:
            raise UserError(_('Thời gian nhận/trả phòng không hợp lệ.'))
        hours = (check_out - check_in).total_seconds() / 3600.0
        units = max(1, math.ceil(hours)) if pricing_type == 'hourly' else max(1, math.ceil(hours / 24.0))
        rate = self._rate_for(room, pricing_type)
        subtotal = room.currency_id.round(rate * units)
        payable = subtotal
        return {
            'room_id': room.id,
            'rate': rate,
            'units': units,
            'unit_label': {'hourly': 'giờ', 'overnight': 'đêm', 'daily': 'ngày'}[pricing_type],
            'subtotal': subtotal,
            'payable': payable,
            'payment_choice': 'full',
        }

    @staticmethod
    def _rate_for(room, pricing_type):
        if pricing_type == 'hourly':
            return room.price_per_hour
        elif pricing_type == 'daily':
            return room.price_per_day or room.price_per_night
        else:  # overnight
            return room.price_per_night

    def _lock_rooms(self):
        self.room_id._lock_for_operations()

    def _lock_financials(self):
        if self.ids:
            self.env.cr.execute(
                'SELECT id FROM homestay_booking WHERE id IN %s ORDER BY id FOR NO KEY UPDATE',
                [tuple(self.ids)],
            )
            self.env.cr.execute('UPDATE homestay_booking SET id = id WHERE id IN %s', [tuple(self.ids)])
            self.invalidate_recordset(['state'])

    @api.model
    def _overlap_domain(self, start, end):
        return [
            ('state', 'in', self._holding_states),
            ('occupied_from', '<', end),
            ('planned_checkout_datetime', '>', start),
        ]

    def _check_overlaps(self):
        for booking in self:
            if not booking.room_id or booking.state not in self._holding_states:
                continue
            booking._lock_rooms()
            overlap = self.sudo().search_count([
                ('id', '!=', booking.id),
                ('room_id', '=', booking.room_id.id),
            ] + self._overlap_domain(
                booking.occupied_from, booking.planned_checkout_datetime,
            ), limit=1)
            if overlap:
                raise ValidationError(
                    _('Phòng đang được sử dụng hoặc đã có lượt thuê trong khoảng thời gian này.')
                )

    def _check_reception_or_manager(self):
        if not (
            self.env.user.has_group('homestay_booking.group_homestay_reception')
            or self.env.user.has_group('homestay_booking.group_homestay_manager')
        ):
            raise AccessError(_('Bạn không có quyền thao tác phiếu thuê.'))

    def _set_room_state(self, state):
        for booking in self:
            booking.room_id._set_operational_state(state)

    def _transition(self, vals):
        return super().write(vals)

    def _mark_housekeeping_done(self):
        return super(HomestayBooking, self.sudo()).write({'housekeeping_done': True})

    def action_confirm(self):
        self._check_reception_or_manager()
        self.check_access('write')
        self._lock_rooms()
        for booking in self:
            if booking.state not in ('draft', 'pending'):
                raise UserError(_('Chỉ yêu cầu Chờ xác nhận mới được xác nhận.'))
            booking.room_id._check_bookable()
            if not self._check_room_availability(
                booking.room_id.id,
                booking.planned_checkin_datetime,
                booking.planned_checkout_datetime,
                booking.id,
            ):
                raise UserError(_('Phòng không còn khả dụng hoặc đã trùng lịch. Lễ tân không thể xác nhận đơn này.'))
            booking._transition({
                'state': 'confirmed',
            })
            if booking.room_id.state == 'available':
                booking._set_room_state('reserved')
        return True

    def action_walkin_checkin(self):
        self.ensure_one()
        self._check_reception_or_manager()
        if self.state in ('draft', 'pending'):
            self.action_confirm()
        return self.action_open_checkin_wizard()

    def action_open_checkin_wizard(self):
        self.ensure_one()
        self._check_reception_or_manager()
        if self.state in ('draft', 'pending'):
            raise UserError(_('Đơn phải được xác nhận trước khi Check-in.'))
        if self.state not in ('confirmed', 'ready_checkin'):
            raise UserError(_('Chỉ phiếu đã xác nhận hoặc chờ Check-in mới được check-in.'))
        return {
            'name': _('Check-in nhận phòng — Nhập CCCD/Hộ chiếu'),
            'type': 'ir.actions.act_window',
            'res_model': 'homestay.checkin.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_booking_id': self.id},
        }

    def action_checkin(self):
        self._check_reception_or_manager()
        self.check_access('write')
        self._lock_rooms()
        for booking in self:
            if booking.state not in ('confirmed', 'ready_checkin'):
                if booking.state in ('draft', 'pending'):
                    raise UserError(_('Đơn phải được xác nhận trước khi Check-in.'))
                raise UserError(_('Chỉ phiếu đã xác nhận hoặc chờ Check-in mới được check-in.'))
            if not (booking.guest_id_card or '').strip():
                raise ValidationError(_('QT-04: Bắt buộc nhập số CCCD/Hộ chiếu của khách trước khi Check-in.'))
            if not booking.id_card_verified:
                raise ValidationError(_('QT-04: Lễ tân phải xác nhận đã kiểm tra CCCD/Hộ chiếu bản gốc trước khi Check-in.'))
            booking.room_id._check_bookable()
            if booking.room_id._active_checkin_exists():
                raise ValidationError(_('Phòng vẫn có khách chưa trả phòng.'))
            if booking.room_id.state not in ('available', 'reserved'):
                raise ValidationError(_('Phòng chưa sẵn sàng để nhận khách.'))
            actual_checkin = fields.Datetime.now()
            if booking.planned_checkout_datetime <= actual_checkin:
                raise ValidationError(_('Thời gian trả phòng dự kiến đã qua.'))
            if actual_checkin < booking.planned_checkin_datetime:
                conflict = self.sudo().search_count([
                    ('id', '!=', booking.id), ('room_id', '=', booking.room_id.id),
                ] + self._overlap_domain(actual_checkin, booking.planned_checkin_datetime), limit=1)
                if conflict:
                    raise ValidationError(_('Không thể nhận phòng sớm do trùng lịch thuê khác.'))
            booking._transition({
                'state': 'checked_in',
                'actual_checkin_datetime': actual_checkin,
            })
            booking._set_room_state('occupied')
        return True

    def action_mark_payment_confirmed(self):
        self.ensure_one()
        self._check_reception_or_manager()
        if self.state != 'confirmed':
            raise UserError(_('Chỉ đơn đã xác nhận mới được cập nhật trạng thái chờ Check-in.'))
        if not self.checkin_token:
            self.write({'checkin_token': secrets.token_urlsafe(32)})
        self._transition({'state': 'ready_checkin'})
        return True

    def action_checkout(self):
        self._check_reception_or_manager()
        self.check_access('write')
        self._lock_rooms()
        for booking in self:
            if booking.state not in ('checked_in', 'checkin'):
                raise UserError(_('Chỉ phiếu đang lưu trú mới được checkout.'))
            actual_checkout = fields.Datetime.now()
            if actual_checkout <= booking.actual_checkin_datetime:
                raise ValidationError(_('Thời điểm checkout phải sau check-in.'))
            transition_vals = {
                'state': 'checkout',
                'actual_checkout_datetime': actual_checkout,
            }
            if (
                booking.pricing_type in ('overnight', 'daily')
                and booking.planned_checkout_datetime
                and actual_checkout > booking.planned_checkout_datetime
            ):
                late_seconds = (actual_checkout - booking.planned_checkout_datetime).total_seconds()
                transition_vals['has_late_fee'] = True
                if late_seconds > 900 and booking.room_id.price_per_hour > 0:
                    late_hours = math.ceil(late_seconds / 3600)
                    self.env['homestay.service.line'].sudo().create({
                        'booking_id': booking.id,
                        'name': _('Phụ thu trả phòng trễ (%d giờ)') % late_hours,
                        'quantity': late_hours,
                        'unit_price': booking.room_id.price_per_hour,
                    })
            booking._transition(transition_vals)
            booking._set_room_state('to_clean')
            self.env['homestay.housekeeping'].sudo().create({'booking_id': booking.id})
            booking._try_notify_housekeeping_cleaning()
        return True

    def _is_paid_for_housekeeping_notify(self):
        self.ensure_one()
        return self.currency_id.compare_amounts(self.balance_due, 0) <= 0

    def _get_housekeeping_notify_recipients(self):
        self.ensure_one()
        open_tasks = self.housekeeping_ids.sudo().filtered(lambda t: t.state != 'done' and t.assigned_user_id)
        if open_tasks:
            users = open_tasks.mapped('assigned_user_id').filtered(
                lambda u: u.active and self.company_id in u.company_ids
            )
            if users:
                return users
        hk_group = self.env.ref('homestay_booking.group_homestay_housekeeping', raise_if_not_found=False)
        if not hk_group:
            return self.env['res.users']
        return hk_group.sudo().users.filtered(
            lambda u: u.active and self.company_id in u.company_ids
        )

    def _try_notify_housekeeping_cleaning(self):
        """Gửi thông báo Discuss DM (+ Web Push) & Bus popup cho Buồng phòng khi đã thanh toán và check-out."""
        bot_partner = self.env.ref('base.partner_root', raise_if_not_found=False)
        Channel = self.env['discuss.channel'].with_user(SUPERUSER_ID)
        Bus = self.env['bus.bus'].sudo()
        for booking in self.sudo():
            if (
                booking.state != 'checkout'
                or booking.housekeeping_done
                or booking.housekeeping_notified
                or not booking._is_paid_for_housekeeping_notify()
            ):
                continue
            recipients = booking._get_housekeeping_notify_recipients()
            if not recipients:
                continue
            super(HomestayBooking, booking).write({'housekeeping_notified': True})
            room_code = booking.room_id.code or booking.room_id.display_name
            room_name = booking.room_id.name or ''
            title = _('Dọn phòng %s') % room_code
            plain_msg = _(
                'Phòng %s (%s) — Phiếu thuê %s đã thanh toán và trả phòng. '
                'Vui lòng lên dọn dẹp và hoàn thành checklist.'
            ) % (room_code, room_name, booking.name)
            body = Markup(
                '<p><strong>%s</strong></p><p>%s</p>'
            ) % (html_escape(title), html_escape(plain_msg))
            for user in recipients:
                partner = user.partner_id
                if not partner:
                    continue
                channel = Channel.channel_get([partner.id])
                if isinstance(channel, dict):
                    channel = Channel.browse(channel.get('id')).exists()
                if channel:
                    post_kwargs = {
                        'body': body,
                        'message_type': 'comment',
                        'subtype_xmlid': 'mail.mt_comment',
                    }
                    if bot_partner:
                        post_kwargs['author_id'] = bot_partner.id
                    channel.message_post(**post_kwargs)
                Bus._sendone(partner, 'simple_notification', {
                    'title': title,
                    'message': plain_msg,
                    'type': 'info',
                    'sticky': False,
                })
            booking.with_context(mail_notify_force_send=False).message_post(
                body=_('Đã gửi thông báo dọn phòng %s tới: %s.') % (
                    room_code, ', '.join(recipients.mapped('name')),
                ),
            )
        return True

    def action_done(self):
        if not self.env.su:
            self._check_reception_or_manager()
        self.check_access('write')
        self._lock_financials()
        for booking in self:
            if booking.state == 'done':
                continue
            if booking.state != 'checkout':
                raise UserError(_('Phiếu chỉ được hoàn tất sau khi checkout.'))
            if not booking.housekeeping_done:
                raise UserError(_('Phòng phải được xác nhận đã dọn sạch trước.'))
            booking._check_financial_completion()
            booking._transition({
                'state': 'done',
            })
        return True

    def _try_auto_done(self):
        if 'invoice_ids' not in self._fields:
            return True
        for booking in self.sudo():
            if booking.state != 'checkout' or not booking.housekeeping_done:
                continue
            invoices = booking.invoice_ids.filtered(
                lambda invoice: invoice.move_type == 'out_invoice' and invoice.state != 'cancel'
            )
            if len(invoices) != 1:
                continue
            invoice = invoices[0]
            if (
                invoice.state != 'posted'
                or invoice.payment_state not in ('in_payment', 'paid')
                or not invoice.currency_id.is_zero(invoice.amount_residual)
            ):
                continue
            booking.sudo().action_done()
        return True

    def _check_financial_completion(self):
        self.ensure_one()
        balance = self.currency_id.compare_amounts(self.balance_due, 0)
        if balance > 0:
            raise UserError(_('Phiếu còn thiếu tiền. Hãy ghi nhận thanh toán trước khi hoàn tất.'))
        if balance < 0:
            raise UserError(_('Phiếu còn tiền thừa. Hãy xử lý chênh lệch trước khi hoàn tất.'))

    def action_cancel(self):
        self._check_reception_or_manager()
        self.check_access('write')
        self._lock_rooms()
        self._lock_financials()
        now = fields.Datetime.now()
        is_manager = self.env.user.has_group('homestay_booking.group_homestay_manager')
        for booking in self:
            if booking.state not in ('draft', 'pending', 'confirmed', 'ready_checkin'):
                raise UserError(_('Chỉ yêu cầu Chờ xác nhận, Đã xác nhận hoặc Chờ Check-in mới được hủy.'))
            if not (booking.cancel_reason or '').strip():
                raise ValidationError(_('QT-05: Bắt buộc nhập Lý do hủy trước khi hủy phiếu thuê.'))
            is_expired_noshow = (
                booking.state == 'ready_checkin'
                and booking.planned_checkout_datetime
                and booking.planned_checkout_datetime <= now
                and is_manager
            )
            if not booking.currency_id.is_zero(booking.amount_paid) and not is_expired_noshow:
                raise UserError(_('Hãy xử lý khoản đã thu trước khi hủy phiếu thuê.'))
            booking._transition({
                'state': 'cancelled',
            })
            if is_expired_noshow and not booking.currency_id.is_zero(booking.amount_paid):
                booking.sudo().with_context(mail_notify_force_send=False).message_post(
                    body=_('Quản lý đã hủy no-show phiếu quá hạn %s (đã thu %s). Lý do: %s') % (
                        booking.name, f'{booking.amount_paid:,.0f}', booking.cancel_reason,
                    )
                )
            booking.room_id._refresh_reservation_state()
        return True

    def unlink(self):
        self._check_reception_or_manager()
        if any(booking.state not in ('draft', 'pending', 'cancelled') for booking in self):
            raise UserError(_('Chỉ được xóa phiếu Nháp, Chờ xác nhận hoặc Đã hủy.'))
        return super().unlink()
