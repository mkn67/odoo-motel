from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError


class HomestayPayment(models.Model):
    _name = 'homestay.payment'
    _description = 'Thanh toán phiếu thuê nhà nghỉ'
    _order = 'payment_datetime, id'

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

    @api.model_create_multi
    def create(self, vals_list):
        payments = super().create(vals_list)
        payments._check_editable()
        return payments

    def write(self, vals):
        self._check_editable()
        result = super().write(vals)
        self._check_editable()
        return result

    def unlink(self):
        if not self.env.user.has_group('homestay_booking.group_homestay_manager'):
            raise AccessError(_('Chỉ Quản lý mới được xóa khoản thanh toán.'))
        self._check_editable()
        return super().unlink()
