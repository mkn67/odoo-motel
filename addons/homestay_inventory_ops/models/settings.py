from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    homestay_ap_approval_threshold = fields.Float(
        string='Hạn mức duyệt chi tự động (đã vô hiệu hóa theo SoD)',
        config_parameter='homestay.ap_approval_threshold',
        help='Theo kiểm soát nội bộ (SoD), mọi hóa đơn nhà cung cấp đều bắt buộc Quản lý phê duyệt chi.',
    )
