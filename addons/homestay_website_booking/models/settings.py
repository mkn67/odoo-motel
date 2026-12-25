from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    homestay_bank_details = fields.Text(
        string='Thông tin chuyển khoản',
        help='Tên ngân hàng, số tài khoản và tên chủ tài khoản hiển thị cho khách.',
    )
    booking_policy = fields.Text(
        string='Chính sách đặt phòng & hủy phòng',
        help='Quy định nhận/trả phòng, thanh toán và hủy phòng hiển thị trên trang /dat-phong.',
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
        icp = self.env['ir.config_parameter'].sudo()
        values['homestay_bank_details'] = icp.get_param(
            'homestay_website_booking.bank_details', ''
        )
        values['booking_policy'] = icp.get_param(
            'homestay_website_booking.booking_policy', ''
        )
        return values

    def set_values(self):
        super().set_values()
        icp = self.env['ir.config_parameter'].sudo()
        icp.set_param(
            'homestay_website_booking.bank_details', self.homestay_bank_details or ''
        )
        icp.set_param(
            'homestay_website_booking.booking_policy', self.booking_policy or ''
        )
