import math
import secrets
from datetime import datetime
from urllib.parse import urlencode

import pytz

from odoo import fields, http
from odoo.exceptions import UserError
from odoo.http import request


# The website presents local times explicitly in Vietnam time.
LOCAL_TZ = pytz.timezone('Asia/Ho_Chi_Minh')

VALID_PRICING_TYPES = ('overnight', 'hourly', 'daily')

DEFAULT_POLICY = (
    '• Khách hàng xuất trình CCCD/Hộ chiếu hợp lệ khi nhận phòng (Check-in).\n'
    '• Khách hàng thanh toán 100% tiền phòng và các khoản phụ phí phát sinh (nếu có) khi trả phòng (Check-out).\n'
    '• Miễn phí hủy trước 24 giờ; hủy cần ghi nhận lý do tại quầy lễ tân.\n'
    '• Trả phòng trễ quá 15 phút có thể phát sinh phụ thu theo giờ.'
)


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


def _compute_stay_units(start_utc, end_utc, pricing_type):
    hours = (end_utc - start_utc).total_seconds() / 3600.0
    if pricing_type == 'hourly':
        return max(1, math.ceil(hours))
    return max(1, math.ceil(hours / 24.0))


def _rate_for_room(room, pricing_type):
    if pricing_type == 'hourly':
        return room.price_per_hour
    if pricing_type == 'daily':
        return room.price_per_day or room.price_per_night
    return room.price_per_night


def _all_catalog_rooms():
    company = request.website.company_id
    return request.env['homestay.room'].sudo().search([
        ('company_id', '=', company.id),
        ('active', '=', True),
        ('state', '!=', 'maintenance'),
    ], order='code')


def _available_rooms(start, end):
    company = request.website.company_id
    rooms = request.env['homestay.room'].sudo().search([
        ('company_id', '=', company.id),
        ('active', '=', True),
        ('state', '!=', 'maintenance'),
    ], order='code')
    Booking = request.env['homestay.booking'].sudo()
    return rooms.filtered(lambda room: Booking._check_room_availability(room.id, start, end))


def _pricing_label(pricing_type):
    return {'hourly': 'giờ', 'daily': 'ngày'}.get(pricing_type, 'đêm')


class WebsiteBooking(http.Controller):
    @http.route('/dat-phong', type='http', auth='public', website=True, sitemap=True)
    def search(self, start='', end='', pricing_type='overnight', **kwargs):
        if pricing_type not in VALID_PRICING_TYPES:
            pricing_type = 'overnight'
        return_url = '/dat-phong?' + urlencode({
            'start': start, 'end': end, 'pricing_type': pricing_type,
        })
        booking_policy = request.env['ir.config_parameter'].sudo().get_param(
            'homestay_website_booking.booking_policy', ''
        ) or DEFAULT_POLICY
        is_public = request.env.user._is_public()
        partner = None if is_public else request.env.user.partner_id
        values = {
            'start': start,
            'end': end,
            'pricing_type': pricing_type,
            'pricing_unit_label': _pricing_label(pricing_type),
            'rooms': None,
            'catalog_rooms': None,
            'stay_units': 1,
            'error': None,
            'booking_policy': booking_policy,
            'is_public': is_public,
            'guest_name_default': (partner.name or '') if partner else '',
            'guest_phone_default': (partner.phone or partner.mobile or '') if partner else '',
            'currency_symbol': request.website.company_id.currency_id.symbol or '₫',
            'login_url': '/web/login?' + urlencode({'redirect': return_url}),
            'signup_url': '/web/signup?' + urlencode({'redirect': return_url}),
        }
        if start or end:
            try:
                begin, finish = _parse_period(start, end)
                values['rooms'] = _available_rooms(begin, finish)
                values['stay_units'] = _compute_stay_units(begin, finish, pricing_type)
            except ValueError as exc:
                values['error'] = str(exc)
                values['catalog_rooms'] = _all_catalog_rooms()
        else:
            values['catalog_rooms'] = _all_catalog_rooms()
        return request.render('homestay_website_booking.search_page', values)

    @http.route('/dat-phong/phong/<int:room_id>', type='http', auth='public', website=True, sitemap=True)
    def room_detail(self, room_id, start='', end='', pricing_type='overnight', **kwargs):
        company = request.website.company_id
        room = request.env['homestay.room'].sudo().browse(room_id).exists()
        if (
            not room
            or not room.active
            or room.company_id != company
            or room.state == 'maintenance'
        ):
            return request.not_found()
        if pricing_type not in VALID_PRICING_TYPES:
            pricing_type = 'overnight'
        query = {k: v for k, v in (('start', start), ('end', end), ('pricing_type', pricing_type)) if v}
        return_url = f'/dat-phong/phong/{room.id}' + (('?' + urlencode(query)) if query else '')
        booking_policy = request.env['ir.config_parameter'].sudo().get_param(
            'homestay_website_booking.booking_policy', ''
        ) or DEFAULT_POLICY
        is_public = request.env.user._is_public()
        partner = None if is_public else request.env.user.partner_id
        upcoming_bookings = request.env['homestay.booking'].sudo().search([
            ('room_id', '=', room.id),
            ('company_id', '=', company.id),
            ('state', 'in', ('confirmed', 'ready_checkin', 'checked_in', 'checkin')),
            ('planned_checkout_datetime', '>', fields.Datetime.now()),
        ], order='planned_checkin_datetime asc', limit=5)
        is_blocked = bool(request.env['homestay.complaint'].sudo().search_count([
            ('room_id', '=', room.id),
            ('company_id', '=', company.id),
            ('blocks_room', '=', True),
            ('state', 'not in', ('resolved', 'closed')),
        ], limit=1))
        values = {
            'room': room,
            'room_gallery': room.get_gallery_image_urls(),
            'is_maintenance': room.state == 'maintenance' or is_blocked,
            'upcoming_bookings': upcoming_bookings,
            'start': start,
            'end': end,
            'pricing_type': pricing_type,
            'pricing_unit_label': _pricing_label(pricing_type),
            'booking_policy': booking_policy,
            'is_public': is_public,
            'guest_name_default': (partner.name or '') if partner else '',
            'guest_phone_default': (partner.phone or partner.mobile or '') if partner else '',
            'login_url': '/web/login?' + urlencode({'redirect': return_url}),
            'signup_url': '/web/signup?' + urlencode({'redirect': return_url}),
        }
        return request.render('homestay_website_booking.room_detail_page', values)

    @http.route('/dat-phong/gui', type='http', auth='user', website=True, methods=['POST'], csrf=True)
    def submit(self, room_id='', start='', end='', pricing_type='', guest_name='', guest_phone='', payment_choice='full', **kwargs):
        try:
            begin, finish = _parse_period(start, end)
            if pricing_type not in VALID_PRICING_TYPES:
                raise ValueError('Hình thức thuê không hợp lệ.')
            # Coerce legacy cached form values to full 100% payment.
            payment_choice = 'full'
            guest_name, guest_phone = guest_name.strip(), guest_phone.strip()
            if not guest_name or len(guest_name) > 100 or not guest_phone or len(guest_phone) > 30:
                raise ValueError('Vui lòng nhập họ tên và số điện thoại hợp lệ.')
            if not room_id.isdigit():
                raise ValueError('Phòng không hợp lệ.')
            room = _available_rooms(begin, finish).filtered(lambda item: item.id == int(room_id))
            if not room:
                raise ValueError('Phòng không còn phù hợp. Vui lòng tìm lại phòng trống.')
            rate = _rate_for_room(room, pricing_type)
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
                'room_rate': rate,
                'company_id': company.id,
                'website_request': True,
                'website_payment_choice': payment_choice,
            })
            booking.website_deposit_amount = booking.currency_id.round(booking.room_amount)
            group = request.env.ref('homestay_booking.group_homestay_reception')
            receptionists = group.sudo().users.filtered(
                lambda user: user.active and company in user.company_ids
            ).sorted(key=lambda user: user.id)
            if receptionists:
                booking.activity_schedule(
                    'mail.mail_activity_data_todo', user_id=receptionists[0].id,
                    summary='Kiểm tra yêu cầu đặt phòng %s' % booking.name,
                    note='Theo dõi thanh toán 100% và nhập/xác minh CCCD khi khách Check-in.',
                )
            request.session['homestay_last_booking_id'] = booking.id
            return request.redirect('/dat-phong/hoan-tat')
        except ValueError as exc:
            return request.render('homestay_website_booking.message_page', {
                'error': str(exc), 'booking': None, 'bank_details': None,
            })

    @http.route('/dat-phong/bao-gia', type='json', auth='public', website=True, methods=['POST'])
    def quote(self, room_id=None, start='', end='', pricing_type='overnight', payment_choice='full', **kwargs):
        try:
            begin, finish = _parse_period(start, end)
            quote = request.env['homestay.booking'].sudo()._quote(
                int(room_id), begin, finish, pricing_type, 'full',
            )
            return {'ok': True, **quote}
        except (ValueError, UserError, TypeError) as exc:
            return {'ok': False, 'error': str(exc)}

    @http.route('/dat-phong/cua-toi', type='http', auth='user', website=True, sitemap=False)
    def my_bookings(self, **kwargs):
        company = request.website.company_id
        bookings = request.env['homestay.booking'].sudo().search([
            ('partner_id', '=', request.env.user.partner_id.id),
            ('website_request', '=', True),
            ('company_id', '=', company.id),
        ], order='id desc')
        active_states = ('draft', 'pending', 'confirmed', 'ready_checkin', 'checked_in', 'checkin')
        values = {
            'bookings': bookings,
            'total_count': len(bookings),
            'active_count': len(bookings.filtered(lambda b: b.state in active_states)),
            'total_paid': sum(bookings.mapped('amount_paid')),
            'currency': company.currency_id,
        }
        return request.render('homestay_website_booking.my_bookings_page', values)

    @http.route('/dat-phong/hoa-don-cua-toi', type='http', auth='user', website=True, sitemap=False)
    def my_invoices(self, status='all', **kwargs):
        company = request.website.company_id
        booking_ids = request.env['homestay.booking'].sudo().search([
            ('partner_id', '=', request.env.user.partner_id.id),
            ('website_request', '=', True),
            ('company_id', '=', company.id),
        ]).ids
        invoices = request.env['account.move'].sudo().search([
            ('homestay_booking_id', 'in', booking_ids),
            ('move_type', '=', 'out_invoice'),
            ('state', '!=', 'cancel'),
        ], order='invoice_date desc, id desc')
        report_keys = ['portal-invoice:%s' % invoice.id for invoice in invoices]
        reports = request.env['homestay.payment'].sudo().search([
            ('registration_key', 'in', report_keys),
        ]) if report_keys else request.env['homestay.payment']
        reports_by_key = {payment.registration_key: payment for payment in reports}
        invoice_amounts = {}
        for invoice in invoices:
            payment_report = reports_by_key.get('portal-invoice:%s' % invoice.id)
            invoice_amounts[invoice.id] = self._customer_invoice_amounts(
                invoice.homestay_booking_id, invoice, payment_report,
            )

        paid_invoices = invoices.filtered(
            lambda invoice: invoice.state == 'posted'
            and invoice.payment_state in ('in_payment', 'paid')
            and invoice.currency_id.is_zero(invoice.amount_residual)
        )
        unpaid_invoices = invoices - paid_invoices
        if status not in ('all', 'paid', 'unpaid'):
            status = 'all'
        shown_invoices = {
            'all': invoices,
            'paid': paid_invoices,
            'unpaid': unpaid_invoices,
        }[status]
        outstanding_amount = sum(invoice_amounts[invoice.id][1] for invoice in unpaid_invoices)
        return request.render('homestay_website_booking.my_invoices_page', {
            'invoices': shown_invoices,
            'invoice_amounts': invoice_amounts,
            'invoice_count': len(invoices),
            'paid_count': len(paid_invoices),
            'unpaid_count': len(unpaid_invoices),
            'outstanding_amount': outstanding_amount,
            'currency': company.currency_id,
            'status_filter': status,
        })

    def _customer_invoice_amounts(self, booking, invoice, payment_report=None):
        receipts = booking._receipts_to_reconcile()
        if payment_report and not payment_report.account_payment_id:
            receipts -= payment_report

        if invoice.state == 'posted':
            pending_receipts = receipts.filtered(lambda payment: not payment.account_payment_id)
            amount_due = invoice.amount_residual - sum(pending_receipts.mapped('amount'))
        else:
            amount_due = invoice.amount_total - sum(receipts.mapped('amount'))

        amount_due = invoice.currency_id.round(max(0, min(invoice.amount_total, amount_due)))
        return invoice.amount_total - amount_due, amount_due

    def _get_invoice_payment_report(self, invoice):
        return request.env['homestay.payment'].sudo().search([
            ('registration_key', '=', 'portal-invoice:%s' % invoice.id),
        ], limit=1)

    def _get_customer_invoice(self, booking_id, invoice_id):
        booking = request.env['homestay.booking'].sudo().browse(booking_id).exists()
        if (
            not booking
            or booking.partner_id != request.env.user.partner_id
            or not booking.website_request
            or booking.company_id != request.website.company_id
        ):
            return False, False
        invoice = request.env['account.move'].sudo().search([
            ('id', '=', invoice_id),
            ('homestay_booking_id', '=', booking.id),
            ('move_type', '=', 'out_invoice'),
            ('state', '!=', 'cancel'),
        ], limit=1)
        return booking, invoice

    @http.route(
        '/dat-phong/hoa-don/<int:booking_id>/<int:invoice_id>',
        type='http', auth='user', website=True, sitemap=False,
    )
    def customer_invoice_detail(self, booking_id, invoice_id, **kwargs):
        booking, invoice = self._get_customer_invoice(booking_id, invoice_id)
        if not invoice:
            return request.not_found()
        payment_report = self._get_invoice_payment_report(invoice)
        amount_paid, amount_due = self._customer_invoice_amounts(booking, invoice, payment_report)
        return request.render('homestay_website_booking.customer_invoice_detail', {
            'booking': booking,
            'invoice': invoice,
            'amount_paid': amount_paid,
            'amount_due': amount_due,
            'payment_reported': bool(payment_report),
            'payment_registered': bool(payment_report.account_payment_id),
            'bank_details': booking.get_bank_details(),
            'vietqr_url': booking.get_vietqr_url(amount_due) if amount_due > 0 else False,
        })

    @http.route(
        '/dat-phong/hoa-don/<int:booking_id>/<int:invoice_id>/da-chuyen',
        type='http', auth='user', website=True, methods=['POST'], csrf=True, sitemap=False,
    )
    def report_invoice_transfer(self, booking_id, invoice_id, **kwargs):
        booking, invoice = self._get_customer_invoice(booking_id, invoice_id)
        if not invoice:
            return request.not_found()
        payment_report = self._get_invoice_payment_report(invoice)
        _, amount_due = self._customer_invoice_amounts(booking, invoice, payment_report)
        if (
            invoice.state not in ('draft', 'posted')
            or invoice.currency_id.compare_amounts(amount_due, 0) <= 0
            or booking.state in ('done', 'cancelled')
        ):
            return request.redirect('/dat-phong/hoa-don/%s/%s' % (booking.id, invoice.id))
        if not (booking.get_bank_details() or booking.get_vietqr_url(amount_due)):
            return request.redirect('/dat-phong/hoa-don/%s/%s' % (booking.id, invoice.id))

        registration_key = 'portal-invoice:%s' % invoice.id
        Payment = request.env['homestay.payment'].sudo()
        if not payment_report:
            Payment.create({
                'booking_id': booking.id,
                'payment_type': 'payment',
                'amount': amount_due,
                'method': 'bank',
                'note': 'Khách báo đã chuyển khoản số dư hóa đơn %s; chờ xác nhận.' % invoice.name,
                'receipt_reference': 'PORTAL-INV-%s' % invoice.id,
                'registration_key': registration_key,
            })
        return request.redirect('/dat-phong/hoa-don/%s/%s' % (booking.id, invoice.id))

    @http.route('/dat-phong/da-chuyen', type='http', auth='user', website=True, methods=['POST'], csrf=True)
    def report_transfer(self, booking_id=None, **kwargs):
        booking = request.env['homestay.booking'].sudo().browse(int(booking_id or 0)).exists()
        if (
            not booking
            or booking.partner_id != request.env.user.partner_id
            or not booking.website_request
        ):
            return request.redirect('/dat-phong/cua-toi')
        if booking.state not in ('pending', 'draft', 'confirmed'):
            return request.redirect('/dat-phong/cua-toi')
        amount = booking.website_deposit_amount
        if amount <= 0:
            amount = booking.currency_id.round(booking.total_amount)
        registration_key = 'portal-full:%s' % booking.id
        if not request.env['homestay.payment'].sudo().search_count([('registration_key', '=', registration_key)], limit=1):
            request.env['homestay.payment'].sudo().create({
                'booking_id': booking.id,
                'payment_type': 'payment',
                'amount': amount,
                'method': 'bank',
                'note': 'Khách xác nhận đã thanh toán 100% qua Portal.',
                'receipt_reference': 'PORTAL-%s' % booking.name,
                'registration_key': registration_key,
            })
        booking.sudo().write({
            'checkin_token': booking.checkin_token or secrets.token_urlsafe(32),
        })
        booking.sudo()._transition({'state': 'ready_checkin'})
        if booking.room_id.state == 'available':
            booking.room_id.sudo()._set_operational_state('reserved')
        request.session['homestay_last_booking_id'] = booking.id
        return request.redirect('/dat-phong/hoan-tat')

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

    @http.route('/dat-phong/<int:booking_id>/hoa-don', type='http', auth='user', website=True, sitemap=False)
    def download_booking_confirmation(self, booking_id, **kwargs):
        booking = request.env['homestay.booking'].sudo().browse(booking_id).exists()
        if (
            not booking
            or booking.partner_id != request.env.user.partner_id
            or not booking.website_request
            or booking.company_id != request.website.company_id
        ):
            return request.not_found()

        report = request.env['ir.actions.report'].sudo().with_company(booking.company_id)
        pdf_content, _ = report._render_qweb_pdf(
            'homestay_booking.action_report_booking_confirmation',
            [booking.id],
        )
        return request.make_response(pdf_content, headers=[
            ('Content-Type', 'application/pdf'),
            ('Content-Disposition', 'inline; filename="booking-%s.pdf"' % booking.id),
        ])
