from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class HomestayServiceLine(models.Model):
    _name = 'homestay.service.line'
    _description = 'Dịch vụ và phụ thu nhà nghỉ'
    _order = 'id'

    booking_id = fields.Many2one(
        'homestay.booking',
        string='Phiếu thuê',
        required=True,
        ondelete='cascade',
        index=True,
    )
    service_id = fields.Many2one(
        'homestay.service',
        string='Danh mục dịch vụ',
        ondelete='restrict',
    )
    name = fields.Char(string='Dịch vụ/phụ thu', required=True)
    quantity = fields.Float(string='Số lượng', required=True, default=1)
    unit_price = fields.Monetary(
        string='Đơn giá',
        required=True,
        currency_field='currency_id',
        default=0,
    )
    amount = fields.Monetary(
        string='Thành tiền',
        compute='_compute_amount',
        store=True,
        currency_field='currency_id',
    )
    currency_id = fields.Many2one(
        'res.currency',
        related='booking_id.currency_id',
        store=True,
        readonly=True,
    )

    @api.onchange('service_id')
    def _onchange_service_id(self):
        if self.service_id:
            self.name = self.service_id.name
            self.unit_price = self.service_id.unit_price

    @api.depends('quantity', 'unit_price')
    def _compute_amount(self):
        for line in self:
            line.amount = line.quantity * line.unit_price

    @api.constrains('quantity', 'unit_price')
    def _check_values(self):
        for line in self:
            if line.quantity <= 0:
                raise ValidationError(_('Số lượng dịch vụ phải lớn hơn 0.'))
            if line.unit_price < 0:
                raise ValidationError(_('Đơn giá dịch vụ không được âm.'))

    def _check_editable_booking(self):
        for line in self:
            if line.booking_id.state in ('done', 'cancelled'):
                raise ValidationError(
                    _('Không thể sửa dịch vụ của phiếu đã hoàn tất hoặc đã hủy.')
                )

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._check_editable_booking()
        return lines

    def write(self, vals):
        self._check_editable_booking()
        result = super().write(vals)
        self._check_editable_booking()
        self.mapped('booking_id')._check_financial_values()
        return result

    def unlink(self):
        self._check_editable_booking()
        bookings = self.mapped('booking_id')
        result = super().unlink()
        bookings._check_financial_values()
        return result
