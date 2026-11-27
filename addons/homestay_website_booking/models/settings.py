from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    homestay_bank_details = fields.Text(
        string='Thông tin chuyển khoản', config_parameter='homestay_website_booking.bank_details',
        help='Tên ngân hàng, số tài khoản và tên chủ tài khoản hiển thị cho khách.',
    )
