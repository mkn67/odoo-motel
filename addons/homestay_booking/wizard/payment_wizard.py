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
                    suggested = round(booking.room_amount * 0.3) if booking.room_amount > 0 else booking.balance_due
                    vals['amount'] = suggested if suggested > 0 else max(0.0, booking.balance_due)
                else:
                    vals['payment_type'] = 'payment'
                    vals['amount'] = max(0.0, booking.balance_due)
        return vals

    def action_confirm_payment(self):
        self.ensure_one()
        if not (
            self.env.user.has_group('homestay_booking.group_homestay_reception')
            or self.env.user.has_group('homestay_booking.group_homestay_manager')
        ):
            raise AccessError(_('Bạn không có quyền ghi nhận thanh toán phiếu thuê.'))
        if self.booking_id.state in ('done', 'cancelled'):
            raise UserError(_('Không thể ghi nhận thanh toán cho phiếu đã hoàn tất hoặc đã hủy.'))
        if self.amount <= 0:
            raise ValidationError(_('Số tiền thanh toán phải lớn hơn 0.'))
        self.env['homestay.payment'].create({
            'booking_id': self.booking_id.id,
            'payment_type': self.payment_type,
            'amount': self.amount,
            'method': self.method,
            'note': self.note,
        })
        return {'type': 'ir.actions.act_window_close'}
