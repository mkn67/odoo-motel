from urllib.parse import quote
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

    def get_vietqr_url(self, amount=None, template='qr_only'):
        ICP = self.env['ir.config_parameter'].sudo()
        bank_bin = (ICP.get_param('homestay_website_booking.bank_bin') or '').strip()
        account = (ICP.get_param('homestay_website_booking.bank_account') or '').strip()
        if not bank_bin or not account:
            return False
        amount = int(round(amount if amount is not None else self.balance_due or 0))
        if amount <= 0:
            return False
        info = quote(self.name or '')
        return 'https://img.vietqr.io.vn/image/%s-%s-%s-amount%d-addInfo%s.png' % (bank_bin, account, template, amount, info)
