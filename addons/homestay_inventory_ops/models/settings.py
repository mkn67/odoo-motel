from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    homestay_ap_approval_threshold = fields.Float(
        string='Hạn mức duyệt chi tự động',
        config_parameter='homestay.ap_approval_threshold',
        help='Hóa đơn nhà cung cấp có giá trị ≤ hạn mức này và đã khớp 3 chứng từ sẽ được duyệt chi tự động. '
             'Để 0 nếu mọi hóa đơn đều phải Quản lý duyệt.',
    )
