from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class StockWarehouse(models.Model):
    _inherit = 'stock.warehouse'

    homestay_consumption_location_id = fields.Many2one(
        'stock.location', string='Vị trí tiêu hao nhà nghỉ', check_company=True,
        domain="[('usage', '=', 'inventory'), ('scrap_location', '=', False), ('company_id', '=', company_id)]",
    )
    homestay_supplier_inspection = fields.Boolean(string='Kiểm hàng cho mọi phiếu nhận từ nhà cung cấp')

    @api.constrains('homestay_consumption_location_id')
    def _check_homestay_consumption_location(self):
        for warehouse in self.filtered('homestay_consumption_location_id'):
            location = warehouse.homestay_consumption_location_id
            if location.usage != 'inventory' or location.scrap_location or location.company_id != warehouse.company_id:
                raise ValidationError(_('Vị trí tiêu hao phải thuộc đúng công ty và không phải vị trí phế liệu.'))
