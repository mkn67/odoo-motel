from datetime import datetime
from urllib.parse import urlencode

import pytz

from odoo import fields, http
from odoo.http import request


# The website presents local times explicitly in Vietnam time.
LOCAL_TZ = pytz.timezone('Asia/Ho_Chi_Minh')


def _parse_period(start, end):
    try:
        start_local = LOCAL_TZ.localize(datetime.strptime(start, '%Y-%m-%dT%H:%M'), is_dst=None)
        end_local = LOCAL_TZ.localize(datetime.strptime(end, '%Y-%m-%dT%H:%M'), is_dst=None)
    except (ValueError, TypeError, pytz.InvalidTimeError):
        raise ValueError('Vui lòng nhập thời gian nhận và trả phòng hợp lệ.')
    start_utc = start_local.astimezone(pytz.UTC).replace(tzinfo=None)
    end_utc = end_local.astimezone(pytz.UTC).replace(tzinfo=None)
    if start_utc <= fields.Datetime.now() or end_utc <= start_utc:
        raise ValueError('Thời gian nhận phòng phải ở tương lai và trước thời gian trả phòng.')
    return start_utc, end_utc


def _available_rooms(start, end):
    company = request.website.company_id
    bookings = request.env['homestay.booking'].sudo().search([
        ('state', 'in', ('confirmed', 'checkin')),
        ('planned_checkin_datetime', '<', end),
        ('planned_checkout_datetime', '>', start),
    ])
    overdue = request.env['homestay.booking'].sudo().search([
        ('company_id', '=', company.id), ('state', '=', 'checkin'),
        ('planned_checkout_datetime', '<=', fields.Datetime.now()),
    ])
    return request.env['homestay.room'].sudo().search([
        ('company_id', '=', company.id),
        ('state', '!=', 'maintenance'),
        ('id', 'not in', (bookings | overdue).room_id.ids),
    ], order='code')


class WebsiteBooking(http.Controller):
    @http.route('/dat-phong', type='http', auth='public', website=True, sitemap=True)
    def search(self, start='', end='', pricing_type='overnight', **kwargs):
        return_url = '/dat-phong?' + urlencode({
            'start': start, 'end': end, 'pricing_type': pricing_type,
        })
        values = {'start': start, 'end': end, 'pricing_type': pricing_type,
                  'rooms': None, 'error': None,
                  'login_url': '/web/login?' + urlencode({'redirect': return_url}),
                  'signup_url': '/web/signup?' + urlencode({'redirect': return_url})}
        if start or end:
            try:
                if pricing_type not in ('hourly', 'overnight'):
                    raise ValueError('Hình thức thuê không hợp lệ.')
                begin, finish = _parse_period(start, end)
                values['rooms'] = _available_rooms(begin, finish)
            except ValueError as exc:
                values['error'] = str(exc)
        return request.render('homestay_website_booking.search_page', values)

    @http.route('/dat-phong/gui', type='http', auth='user', website=True, methods=['POST'], csrf=True)
    def submit(self, room_id='', start='', end='', pricing_type='', guest_name='', guest_phone='', payment_choice='deposit', **kwargs):
        try:
            begin, finish = _parse_period(start, end)
            if pricing_type not in ('hourly', 'overnight'):
                raise ValueError('Hình thức thuê không hợp lệ.')
            if payment_choice not in ('deposit', 'full'):
                raise ValueError('Phương án thanh toán không hợp lệ.')
            guest_name, guest_phone = guest_name.strip(), guest_phone.strip()
            if not guest_name or len(guest_name) > 100 or not guest_phone or len(guest_phone) > 30:
                raise ValueError('Vui lòng nhập họ tên và số điện thoại hợp lệ.')
            if not room_id.isdigit():
                raise ValueError('Phòng không hợp lệ.')
            bank_details = request.env['ir.config_parameter'].sudo().get_param(
                'homestay_website_booking.bank_details', '').strip()
            room = _available_rooms(begin, finish).filtered(lambda item: item.id == int(room_id))
            if not room:
                raise ValueError('Phòng không còn phù hợp. Vui lòng tìm lại phòng trống.')
            rate = room.price_per_hour if pricing_type == 'hourly' else room.price_per_night
            if rate <= 0:
                raise ValueError('Phòng chưa có giá hợp lệ. Vui lòng liên hệ nhà nghỉ.')
            company = request.website.company_id
            booking = request.env['homestay.booking'].sudo().with_company(company).create({
                'guest_name': guest_name,
                'guest_phone': guest_phone,
                'partner_id': request.env.user.partner_id.id,
                'room_id': room.id,
                'planned_checkin_datetime': begin,
                'planned_checkout_datetime': finish,
                'pricing_type': pricing_type,
                'company_id': company.id,
                'website_request': True,
                'website_payment_choice': payment_choice,
            })
            booking.website_deposit_amount = booking.currency_id.round(
                booking.room_amount * (0.30 if payment_choice == 'deposit' else 1.0)
            )
            group = request.env.ref('homestay_booking.group_homestay_reception')
            receptionists = group.sudo().users.filtered(
                lambda user: user.active and company in user.company_ids
            ).sorted(key=lambda user: user.id)
            if receptionists:
                request.env['mail.activity'].sudo().create({
                    'activity_type_id': request.env.ref('mail.mail_activity_data_todo').id,
                    'res_model_id': request.env['ir.model']._get_id('homestay.booking'),
                    'res_id': booking.id,
                    'user_id': receptionists[0].id,
                    'summary': 'Kiểm tra yêu cầu đặt phòng %s' % booking.name,
                    'note': 'Kiểm tra phòng và liên hệ khách trước khi hướng dẫn chuyển khoản.',
                })
            request.session['homestay_last_booking_id'] = booking.id
            return request.redirect('/dat-phong/hoan-tat')
        except ValueError as exc:
            return request.render('homestay_website_booking.message_page', {
                'error': str(exc), 'booking': None, 'bank_details': None,
            })

    @http.route('/dat-phong/cua-toi', type='http', auth='user', website=True, sitemap=False)
    def my_bookings(self, **kwargs):
        bookings = request.env['homestay.booking'].sudo().search([
            ('partner_id', '=', request.env.user.partner_id.id),
            ('website_request', '=', True),
            ('company_id', '=', request.website.company_id.id),
        ], order='id desc')
        return request.render('homestay_website_booking.my_bookings_page', {'bookings': bookings})

    @http.route('/dat-phong/hoan-tat', type='http', auth='user', website=True, sitemap=False)
    def complete(self, **kwargs):
        booking_id = request.session.get('homestay_last_booking_id')
        booking = request.env['homestay.booking'].sudo().browse(booking_id).exists() if booking_id else None
        if (not booking or not booking.website_request
                or booking.company_id != request.website.company_id
                or booking.partner_id != request.env.user.partner_id):
            return request.redirect('/dat-phong')
        bank_details = request.env['ir.config_parameter'].sudo().get_param(
            'homestay_website_booking.bank_details', '')
        return request.render('homestay_website_booking.message_page', {
            'error': None, 'booking': booking, 'bank_details': bank_details,
        })
