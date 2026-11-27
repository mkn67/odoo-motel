from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError


class HomestayService(models.Model):
    _name = 'homestay.service'
    _description = 'Danh mục dịch vụ nhà nghỉ'
    _order = 'name'

    name = fields.Char(string='Tên dịch vụ', required=True)
    code = fields.Char(string='Mã dịch vụ')
    unit_price = fields.Monetary(
        string='Đơn giá',
        required=True,
        currency_field='currency_id',
        default=0,
    )
    uom_name = fields.Char(string='Đơn vị tính', default='Cái')
    active = fields.Boolean(default=True)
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

    _sql_constraints = [
        ('service_code_unique', 'unique(code, company_id)', 'Mã dịch vụ phải là duy nhất.'),
    ]

    @api.constrains('unit_price')
    def _check_price(self):
        for service in self:
            if service.unit_price < 0:
                raise ValidationError(_('Đơn giá dịch vụ không được âm.'))

    def write(self, vals):
        if not self.env.user.has_group('homestay_booking.group_homestay_manager'):
            raise AccessError(_('Chỉ Quản lý mới được sửa danh mục dịch vụ.'))
        return super().write(vals)

    def unlink(self):
        if not self.env.user.has_group('homestay_booking.group_homestay_manager'):
            raise AccessError(_('Chỉ Quản lý mới được xóa danh mục dịch vụ.'))
        return super().unlink()
