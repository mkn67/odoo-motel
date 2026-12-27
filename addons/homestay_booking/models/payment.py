from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError


class HomestayPayment(models.Model):
    _name = 'homestay.payment'
    _description = 'Thanh toán phiếu thuê nhà nghỉ'
    _order = 'payment_datetime, id'

    _sql_constraints = [
        ('unique_original_refund', 'unique(refund_of_id)', 'Khoản cọc này đã được ghi nhận hoàn.'),
        ('unique_payment_wizard', 'unique(registration_key)', 'Lần thu tiền này đã được ghi nhận.'),
        ('unique_receipt_reference', 'unique(company_id, receipt_reference)', 'Mã giao dịch đã được ghi nhận trong công ty.'),
    ]

    booking_id = fields.Many2one(
        'homestay.booking',
        string='Phiếu thuê',
        required=True,
        ondelete='cascade',
        index=True,
    )
    payment_type = fields.Selection(
        [
            ('deposit', 'Tiền cọc'),
            ('payment', 'Thanh toán'),
            ('refund', 'Hoàn cọc'),
        ],
        string='Loại khoản thu',
        required=True,
        default='payment',
    )
    amount = fields.Monetary(
        string='Số tiền',
        required=True,
        currency_field='currency_id',
    )
    payment_datetime = fields.Datetime(
        string='Thời điểm',
        required=True,
        default=fields.Datetime.now,
    )
    method = fields.Selection(
        [
            ('cash', 'Tiền mặt'),
            ('bank', 'Chuyển khoản'),
        ],
        string='Phương thức',
        required=True,
        default='cash',
    )
    note = fields.Char(string='Ghi chú')
    receipt_reference = fields.Char(string='Mã giao dịch hoặc biên nhận', copy=False)
    registration_key = fields.Char(copy=False, readonly=True)
    refund_of_id = fields.Many2one('homestay.payment', string='Khoản cọc được hoàn', ondelete='restrict', copy=False, readonly=True)
    refund_ids = fields.One2many('homestay.payment', 'refund_of_id')
    company_id = fields.Many2one(related='booking_id.company_id', store=True, index=True)
    currency_id = fields.Many2one(
        'res.currency',
        related='booking_id.currency_id',
        store=True,
        readonly=True,
    )

    @api.constrains('amount')
    def _check_amount(self):
        for payment in self:
            if payment.amount <= 0:
                raise ValidationError(_('Số tiền thanh toán phải lớn hơn 0.'))

    def _check_editable(self):
        for payment in self:
            if payment.booking_id.state in ('done', 'cancelled'):
                raise ValidationError(
                    _('Không thể sửa khoản thu của phiếu đã hoàn tất hoặc đã hủy.')
                )

    @api.constrains('refund_of_id', 'payment_type', 'booking_id', 'amount', 'note')
    def _check_refund(self):
        for payment in self:
            if payment.payment_type != 'refund':
                if payment.refund_of_id:
                    raise ValidationError(_('Chỉ khoản hoàn cọc mới được liên kết khoản cọc gốc.'))
                continue
            if not self.env.user.has_group('homestay_booking.group_homestay_manager'):
                raise AccessError(_('Chỉ quản lý được ghi nhận hoàn cọc.'))
            original = payment.refund_of_id
            original.check_access('read')
            if (
                original.payment_type != 'deposit' or original.booking_id != payment.booking_id
                or payment.booking_id.state not in ('draft', 'confirmed')
                or payment.currency_id.compare_amounts(original.amount, payment.amount)
                or not (payment.note or '').strip()
            ):
                raise ValidationError(_('Chọn khoản cọc cùng phiếu, hoàn đúng số tiền và ghi lý do trước khi nhận phòng.'))

    @api.model_create_multi
    def create(self, vals_list):
        bookings = self.env['homestay.booking'].browse([vals['booking_id'] for vals in vals_list if vals.get('booking_id')])
        bookings.check_access('read')
        bookings._lock_financials()
        values = []
        for incoming in vals_list:
            vals = dict(incoming)
            vals['receipt_reference'] = (vals.get('receipt_reference') or '').strip() or False
            values.append(vals)
        payments = super().create(values)
        payments._check_editable()
        payments.mapped('booking_id').sudo()._try_notify_housekeeping_cleaning()
        return payments

    def write(self, vals):
        self.check_access('write')
        if self.filtered(lambda item: item.payment_type == 'refund' or item.refund_ids) or (
            vals.get('payment_type') == 'refund' or {'registration_key', 'refund_of_id'} & vals.keys()
        ):
            raise ValidationError(_('Khoản hoàn hoặc khoản cọc đã hoàn không được sửa.'))
        if 'receipt_reference' in vals:
            vals = dict(vals, receipt_reference=(vals['receipt_reference'] or '').strip() or False)
        bookings = self.booking_id | self.env['homestay.booking'].browse(vals.get('booking_id'))
        bookings.check_access('read')
        bookings._lock_financials()
        self._check_editable()
        result = super().write(vals)
        self._check_editable()
        (bookings | self.booking_id).sudo()._try_notify_housekeeping_cleaning()
        return result

    def unlink(self):
        if not self.env.user.has_group('homestay_booking.group_homestay_manager'):
            raise AccessError(_('Chỉ Quản lý mới được xóa khoản thanh toán.'))
        self._check_editable()
        if self.filtered(lambda item: item.payment_type == 'refund' or item.refund_ids):
            raise ValidationError(_('Giữ nguyên lịch sử khoản cọc và khoản hoàn.'))
        return super().unlink()
