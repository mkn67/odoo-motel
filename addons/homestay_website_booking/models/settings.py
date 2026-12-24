from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    homestay_bank_details = fields.Text(
        string='Thông tin chuyển khoản',
        help='Tên ngân hàng, số tài khoản và tên chủ tài khoản hiển thị cho khách.',
    )
    booking_policy = fields.Text(
        string='Chính sách đặt phòng & hủy phòng',
        config_parameter='homestay_website_booking.booking_policy',
        help='Quy định nhận/trả phòng, đặt cọc và hủy phòng hiển thị trên trang /dat-phong.',
    )

    homestay_bank_bin = fields.Char(
        string='Mã BIN ngân hàng (VietQR)', config_parameter='homestay_website_booking.bank_bin',
        help='Mã BIN ngân hàng nhận tiền, ví dụ 970436 (Vietcombank).',
    )
    homestay_bank_account = fields.Char(
        string='Số tài khoản nhận tiền', config_parameter='homestay_website_booking.bank_account',
    )
    homestay_bank_account_name = fields.Char(
        string='Tên chủ tài khoản', config_parameter='homestay_website_booking.bank_account_name',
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
