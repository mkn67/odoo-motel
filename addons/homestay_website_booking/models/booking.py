from odoo import fields, models


class HomestayBooking(models.Model):
    _inherit = 'homestay.booking'

    website_request = fields.Boolean(string='Yêu cầu từ website', readonly=True, copy=False)
    website_payment_choice = fields.Selection(
        [('deposit', 'Đặt cọc'), ('full', 'Thanh toán tiền phòng dự kiến')],
        string='Phương án thanh toán', readonly=True, copy=False, default='deposit',
    )
    website_deposit_amount = fields.Monetary(
        string='Số tiền đề nghị thanh toán', currency_field='currency_id', readonly=True, copy=False,
    )
