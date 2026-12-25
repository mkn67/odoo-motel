import pytz
from urllib.parse import quote
from odoo import fields, models


class HomestayBooking(models.Model):
    _inherit = 'homestay.booking'

    website_request = fields.Boolean(string='Yêu cầu từ website', readonly=True, copy=False)
    website_payment_choice = fields.Selection(
        [('deposit', 'Đặt cọc (cũ)'), ('full', 'Thanh toán toàn bộ tiền phòng (100%)')],
        string='Phương án thanh toán', readonly=True, copy=False, default='full',
    )
    website_deposit_amount = fields.Monetary(
        string='Số tiền đề nghị thanh toán', currency_field='currency_id', readonly=True, copy=False,
    )

    def get_local_datetime_display(self, value):
        self.ensure_one()
        if not value:
            return ''
        utc = pytz.UTC.localize(value) if value.tzinfo is None else value.astimezone(pytz.UTC)
        local = utc.astimezone(pytz.timezone('Asia/Ho_Chi_Minh'))
        return local.strftime('%d/%m/%Y %H:%M')

    def get_vietqr_url(self, amount=None, template='qr_only'):
        ICP = self.env['ir.config_parameter'].sudo()
        bank_bin = (ICP.get_param('homestay_website_booking.bank_bin') or '').strip()
        account = (ICP.get_param('homestay_website_booking.bank_account') or '').strip()
        account_name = (ICP.get_param('homestay_website_booking.bank_account_name') or '').strip()
        if not bank_bin or not account:
            return False
        amount = int(round(amount if amount is not None else self.balance_due or 0))
        if amount <= 0:
            return False
        info = quote('THANHTOAN %s' % (self.name or ''), safe='')
        name = quote(account_name, safe='')
        template = template if template in ('compact', 'compact2', 'qr_only') else 'compact2'
        return 'https://img.vietqr.io/image/%s-%s-%s.png?amount=%d&addInfo=%s&accountName=%s' % (
            bank_bin, account, template, amount, info, name,
        )
