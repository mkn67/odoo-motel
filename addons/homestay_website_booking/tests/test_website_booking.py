from datetime import datetime, timedelta
from urllib.parse import urlencode

import pytz
from lxml import html

from odoo.tests import HttpCase, tagged


@tagged('-at_install', 'post_install')
class TestWebsiteBooking(HttpCase):
    def test_customer_invoice_portal_has_been_removed(self):
        portal_group = self.env.ref('base.group_portal')
        customer = self.env['res.users'].sudo().create({
            'name': 'Invoice Portal Removed Customer',
            'login': 'invoice_portal_removed_customer',
            'email': 'invoice_portal_removed_customer@example.com',
            'password': 'test_invoice_portal_removed_password',
            'groups_id': [(6, 0, [portal_group.id])],
        })
        self.authenticate(customer.login, 'test_invoice_portal_removed_password')

        for url in (
            '/dat-phong/hoa-don-cua-toi',
            '/dat-phong/hoa-don/1/1',
            '/dat-phong/hoa-don/1/1/da-chuyen',
        ):
            with self.subTest(url=url):
                self.assertEqual(self.url_open(url).status_code, 404)

        bookings_page = self.url_open('/dat-phong/cua-toi')
        self.assertEqual(bookings_page.status_code, 200)
        self.assertNotIn('/dat-phong/hoa-don-cua-toi', bookings_page.text)
        for xmlid in (
            'homestay_website_booking.menu_my_invoices',
            'homestay_website_booking.my_invoices_page',
            'homestay_website_booking.customer_invoice_detail',
        ):
            self.assertFalse(self.env.ref(xmlid, raise_if_not_found=False))

    def test_booking_confirmation_pdf_is_limited_to_booking_owner(self):
        portal_group = self.env.ref('base.group_portal')
        customer = self.env['res.users'].sudo().create({
            'name': 'PDF Booking Customer',
            'login': 'pdf_booking_customer',
            'email': 'pdf_booking_customer@example.com',
            'password': 'test_booking_pdf_password',
            'groups_id': [(6, 0, [portal_group.id])],
        })
        other_customer = self.env['res.users'].sudo().create({
            'name': 'Other PDF Customer',
            'login': 'other_pdf_booking_customer',
            'email': 'other_pdf_booking_customer@example.com',
            'password': 'test_booking_pdf_password',
            'groups_id': [(6, 0, [portal_group.id])],
        })
        room = self.env['homestay.room'].sudo().create({
            'name': 'PDF test room',
            'code': 'PDF-TEST',
            'price_per_hour': 100000,
            'price_per_night': 300000,
            'company_id': self.env.company.id,
        })
        start = datetime.now() + timedelta(days=10)
        booking = self.env['homestay.booking'].sudo().create({
            'partner_id': customer.partner_id.id,
            'guest_name': customer.name,
            'guest_phone': '0900000000',
            'room_id': room.id,
            'planned_checkin_datetime': start,
            'planned_checkout_datetime': start + timedelta(hours=4),
            'pricing_type': 'hourly',
            'room_rate': 100000,
            'company_id': self.env.company.id,
            'website_request': True,
        })
        self.assertFalse(
            self.env['homestay.booking'].with_user(customer).check_access_rights(
                'read', raise_exception=False,
            ),
            'Portal customers must not receive general booking read access',
        )

        self.authenticate(customer.login, 'test_booking_pdf_password')
        response = self.url_open('/dat-phong/%s/hoa-don' % booking.id)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers.get('Content-Type'), 'application/pdf')
        self.assertTrue(response.content.startswith(b'%PDF'))

        self.authenticate(other_customer.login, 'test_booking_pdf_password')
        response = self.url_open('/dat-phong/%s/hoa-don' % booking.id)
        self.assertEqual(response.status_code, 404)

    def test_website_request_and_deposit_are_not_automatically_confirmed(self):
        self.env['ir.config_parameter'].sudo().set_param(
            'homestay_website_booking.bank_details', 'Ngân hàng thử nghiệm - 123456')
        self.env.ref('base.user_admin').password = 'test_booking_password'
        receptionist = self.env['res.users'].create({
            'name': 'Lễ tân đặt phòng web', 'login': 'homestay_website_reception_test',
            'groups_id': [(6, 0, [self.env.ref('homestay_booking.group_homestay_reception').id])],
        })
        self.authenticate('admin', 'test_booking_password')
        room = self.env['homestay.room'].sudo().create({
            'name': 'Phòng website kiểm thử', 'code': 'WEB-TEST',
            'price_per_hour': 100000, 'price_per_night': 300000,
            'company_id': self.env.company.id,
        })
        local = pytz.timezone('Asia/Ho_Chi_Minh')
        start = datetime.now(local).replace(second=0, microsecond=0) + timedelta(days=10)
        end = start + timedelta(hours=4)
        start_value = start.strftime('%Y-%m-%dT%H:%M')
        end_value = end.strftime('%Y-%m-%dT%H:%M')
        params = {'start': start_value, 'end': end_value, 'pricing_type': 'hourly'}
        search_url = '/dat-phong?' + urlencode(params)

        page = self.url_open(search_url)
        self.assertEqual(page.status_code, 200)
        document = html.fromstring(page.content)
        detail_links = document.xpath('//a[starts-with(@href, "/dat-phong/phong/%s")]' % room.id)
        self.assertTrue(detail_links, 'Trang tìm phòng phải có liên kết tới trang chi tiết phòng')
        detail_url = detail_links[0].get('href')

        detail_page = self.url_open(detail_url)
        self.assertEqual(detail_page.status_code, 200)
        detail_document = html.fromstring(detail_page.content)
        form = detail_document.xpath(
            '//form[@action="/dat-phong/gui"][.//input[@name="room_id" and @value="%s"]]' % room.id)
        self.assertTrue(form, 'Trang chi tiết phòng phải có form gửi yêu cầu cho đúng phòng')
        data = {field.get('name'): field.get('value') or ''
                for field in form[0].xpath('.//input[@name]') if field.get('type') == 'hidden'}
        data.update({'start': start_value, 'end': end_value, 'pricing_type': 'hourly',
                     'guest_name': 'Khách website', 'guest_phone': '0900000000'})

        result = self.url_open('/dat-phong/gui', data=data)
        self.assertEqual(result.status_code, 200)
        self.assertIn('Đã nhận yêu cầu đặt phòng', result.text)
        booking = self.env['homestay.booking'].sudo().search([
            ('guest_name', '=', 'Khách website'), ('room_id', '=', room.id),
        ], limit=1)
        self.assertTrue(booking)
        self.assertEqual(booking.state, 'pending')
        self.assertEqual(booking.website_payment_choice, 'full')
        self.assertEqual(booking.website_deposit_amount, 400000)
        self.assertFalse(booking.payment_ids)
        self.assertTrue(booking.activity_ids.filtered(lambda activity: activity.user_id == receptionist))

        booking.with_user(receptionist).action_confirm()
        page = self.url_open(search_url)
        document = html.fromstring(page.content)
        self.assertFalse(document.xpath('//a[starts-with(@href, "/dat-phong/phong/%s")]' % room.id),
                         'Phòng đã được giữ chỗ không còn xuất hiện trong kết quả tìm phòng')
        duplicate = self.url_open('/dat-phong/gui', data=data)
        self.assertIn('Phòng không còn phù hợp', duplicate.text)
        self.assertEqual(self.env['homestay.booking'].sudo().search_count([
            ('guest_name', '=', 'Khách website'), ('room_id', '=', room.id),
        ]), 1)
