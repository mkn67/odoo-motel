from odoo import fields, models


class HomestayBooking(models.Model):
    _inherit = 'homestay.booking'

    website_request = fields.Boolean(string='Yêu cầu từ website', readonly=True, copy=False)
    website_deposit_amount = fields.Monetary(
        string='Tiền cọc đề nghị', currency_field='currency_id', readonly=True, copy=False,
    )
