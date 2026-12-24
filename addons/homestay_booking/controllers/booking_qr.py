from werkzeug.exceptions import NotFound
from werkzeug.utils import redirect

from odoo import http
from odoo.http import request


class BookingQRController(http.Controller):
    @http.route('/homestay/booking/qr/<string:token>', type='http', auth='user', methods=['GET'])
    def open_booking(self, token):
        user = request.env.user
        if not (user.has_group('homestay_booking.group_homestay_reception')
                or user.has_group('homestay_booking.group_homestay_manager')):
            raise NotFound()
        booking = request.env['homestay.booking'].search([
            '|', ('qr_token', '=', token), ('checkin_token', '=', token),
        ], limit=1)
        if not booking:
            raise NotFound()
        return redirect('/web#id=%s&model=homestay.booking&view_type=form' % booking.id)

    @http.route('/homestay/qr-scan', type='http', auth='user', methods=['GET'])
    def scan_page(self):
        user = request.env.user
        if not (user.has_group('homestay_booking.group_homestay_reception')
                or user.has_group('homestay_booking.group_homestay_manager')):
            raise NotFound()
        return request.render('homestay_booking.qr_scanner')
