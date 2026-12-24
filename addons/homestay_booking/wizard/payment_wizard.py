from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


class HomestayPaymentWizard(models.TransientModel):
    _name = 'homestay.payment.wizard'
    _description = 'Wizard ghi nhận thanh toán nhanh'

    booking_id = fields.Many2one(
        'homestay.booking',
        string='Phiếu thuê',
        required=True,
        readonly=True,
    )
    payment_type = fields.Selection(
        [
            ('deposit', 'Tiền cọc'),
            ('payment', 'Thanh toán'),
            ('refund', 'Ghi nhận hoàn cọc'),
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
    receipt_reference = fields.Char(string='Mã giao dịch hoặc biên nhận')
    refund_of_id = fields.Many2one('homestay.payment', string='Khoản cọc được hoàn')
    currency_id = fields.Many2one(
        'res.currency',
        related='booking_id.currency_id',
        readonly=True,
    )
    balance_due = fields.Monetary(
        string='Số tiền còn thiếu',
        related='booking_id.balance_due',
        currency_field='currency_id',
        readonly=True,
    )

    @api.model
    def default_get(self, fields_list):
        vals = super().default_get(fields_list)
        booking_id = vals.get('booking_id') or self.env.context.get('default_booking_id')
        if booking_id:
            booking = self.env['homestay.booking'].browse(booking_id).exists()
            if booking:
                if booking.state in ('draft', 'confirmed') and not booking.deposit:
                    vals['payment_type'] = 'deposit'
                    suggested = booking.currency_id.round(booking.room_amount * 0.3) if booking.room_amount > 0 else booking.balance_due
                    vals['amount'] = suggested if suggested > 0 else max(0.0, booking.balance_due)
                else:
                    vals['payment_type'] = 'payment'
                    vals['amount'] = max(0.0, booking.balance_due)
        return vals

    @api.onchange('refund_of_id')
    def _onchange_refund_of_id(self):
        if self.refund_of_id:
            self.amount = self.refund_of_id.amount
            self.method = self.refund_of_id.method

    def action_confirm_payment(self):
        self.ensure_one()
        self.check_access('read')
        if not (
            self.env.user.has_group('homestay_booking.group_homestay_reception')
            or self.env.user.has_group('homestay_booking.group_homestay_manager')
        ):
            raise AccessError(_('Bạn không có quyền ghi nhận thanh toán phiếu thuê.'))
        if self.booking_id.state in ('done', 'cancelled'):
            raise UserError(_('Không thể ghi nhận thanh toán cho phiếu đã hoàn tất hoặc đã hủy.'))
        if self.amount <= 0:
            raise ValidationError(_('Số tiền thanh toán phải lớn hơn 0.'))
        self.booking_id.check_access('read')
        self.booking_id._lock_financials()
        Payment = self.env['homestay.payment']
        registration_key = 'wizard:%s' % self.id
        if Payment.search_count([('registration_key', '=', registration_key)], limit=1):
            return {'type': 'ir.actions.act_window_close'}
        Payment.create({
            'booking_id': self.booking_id.id,
            'payment_type': self.payment_type,
            'amount': self.amount,
            'method': self.method,
            'note': self.note,
            'receipt_reference': self.receipt_reference,
            'registration_key': registration_key,
            'refund_of_id': self.refund_of_id.id if self.payment_type == 'refund' else False,
        })
        if self.booking_id.state == 'confirmed':
            self.booking_id.invalidate_recordset(['amount_paid', 'payment_status'])
            required = getattr(self.booking_id, 'website_deposit_amount', 0) or self.booking_id.currency_id.round(
                self.booking_id.total_amount * 0.30
            )
            if self.booking_id.amount_paid >= required:
                self.booking_id.action_mark_payment_confirmed()
        return {'type': 'ir.actions.act_window_close'}
