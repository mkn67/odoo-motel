import json
import re
from urllib.parse import urlparse

from werkzeug.exceptions import NotFound
from werkzeug.utils import redirect

from odoo import http
from odoo.http import request

_QR_PATH_RE = re.compile(r'^/homestay/booking/qr/([A-Za-z0-9_-]+)/?$')


def _is_qr_authorized():
    user = request.env.user
    return (
        user.has_group('homestay_booking.group_homestay_reception')
        or user.has_group('homestay_booking.group_homestay_manager')
    )


def _extract_code(raw):
    text = (raw or '').strip()
    if not text:
        return ''
    try:
        parsed = urlparse(text)
        match = _QR_PATH_RE.match(parsed.path or '')
        if match:
            return match.group(1)
    except Exception:
        pass
    return text


def _find_booking_by_code(code):
    token = _extract_code(code)
    if not token:
        return request.env['homestay.booking']
    Booking = request.env['homestay.booking']
    return Booking.search([
        '|', '|',
        ('qr_token', '=', token),
        ('checkin_token', '=', token),
        ('name', '=ilike', token),
    ], limit=1)


class BookingQRController(http.Controller):
    @http.route('/homestay/booking/qr/<string:token>', type='http', auth='user', methods=['GET'])
    def open_booking(self, token):
        if not _is_qr_authorized():
            raise NotFound()
        booking = _find_booking_by_code(token)
        if not booking:
            raise NotFound()
        return redirect('/odoo/homestay.booking/%s' % booking.id)

    @http.route('/homestay/qr-resolve', type='http', auth='user', methods=['GET'])
    def resolve_booking(self, code=''):
        if not _is_qr_authorized():
            raise NotFound()
        booking = _find_booking_by_code(code)
        if not booking:
            payload = {
                'ok': False,
                'error': 'Không tìm thấy phiếu thuê khớp với mã này.',
            }
        else:
            payload = {
                'ok': True,
                'url': '/odoo/homestay.booking/%s' % booking.id,
                'name': booking.name,
                'guest': booking.guest_name or '',
            }
        return request.make_response(
            json.dumps(payload, ensure_ascii=False),
            headers=[('Content-Type', 'application/json; charset=utf-8')],
        )

    @http.route('/homestay/qr-scan', type='http', auth='user', methods=['GET'])
    def scan_page(self):
        if not _is_qr_authorized():
            raise NotFound()
        return request.render('homestay_booking.qr_scanner')
