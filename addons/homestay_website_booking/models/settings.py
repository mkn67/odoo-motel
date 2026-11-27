from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    homestay_bank_details = fields.Text(
        string='Thông tin chuyển khoản',
        help='Tên ngân hàng, số tài khoản và tên chủ tài khoản hiển thị cho khách.',
    )

    def get_values(self):
        values = super().get_values()
        values['homestay_bank_details'] = self.env['ir.config_parameter'].sudo().get_param(
            'homestay_website_booking.bank_details', ''
        )
        return values

    def set_values(self):
        super().set_values()
        self.env['ir.config_parameter'].sudo().set_param(
            'homestay_website_booking.bank_details', self.homestay_bank_details or ''
        )
