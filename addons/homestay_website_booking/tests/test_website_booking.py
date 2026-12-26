from datetime import datetime, timedelta
from urllib.parse import urlencode

import pytz
from lxml import html

from odoo.tests import HttpCase, tagged


@tagged('-at_install', 'post_install')
class TestWebsiteBooking(HttpCase):
    def test_customer_invoice_detail_is_limited_to_booking_owner(self):
        portal_group = self.env.ref('base.group_portal')
        customer = self.env['res.users'].sudo().create({
            'name': 'Invoice Detail Customer',
            'login': 'invoice_detail_customer',
            'email': 'invoice_detail_customer@example.com',
            'password': 'test_invoice_detail_password',
            'groups_id': [(6, 0, [portal_group.id])],
        })
        other_customer = self.env['res.users'].sudo().create({
            'name': 'Other Invoice Detail Customer',
            'login': 'other_invoice_detail_customer',
            'email': 'other_invoice_detail_customer@example.com',
            'password': 'test_invoice_detail_password',
            'groups_id': [(6, 0, [portal_group.id])],
        })
        room = self.env['homestay.room'].sudo().create({
            'name': 'Invoice detail room',
            'code': 'INVOICE-DETAIL-TEST',
            'price_per_hour': 100000,
            'price_per_night': 300000,
            'company_id': self.env.company.id,
        })
        booking = self.env['homestay.booking'].sudo().create({
            'partner_id': customer.partner_id.id,
            'guest_name': customer.name,
            'room_id': room.id,
            'planned_checkin_datetime': datetime.now() + timedelta(days=10),
            'planned_checkout_datetime': datetime.now() + timedelta(days=10, hours=2),
            'pricing_type': 'hourly',
            'room_rate': 100000,
            'company_id': self.env.company.id,
            'website_request': True,
        })
        income_account = self.env['account.account'].sudo().with_company(
            self.env.company,
        ).search([('account_type', '=', 'income')], limit=1)
        self.assertTrue(income_account, 'The test company needs an income account')
        invoice = self.env['account.move'].sudo().create({
            'move_type': 'out_invoice',
            'partner_id': customer.partner_id.id,
            'company_id': self.env.company.id,
            'homestay_booking_id': booking.id,
            'invoice_line_ids': [(0, 0, {
                'name': 'Tiền phòng kiểm thử',
                'quantity': 1,
                'price_unit': 200000,
                'account_id': income_account.id,
            })],
        })
        config = self.env['ir.config_parameter'].sudo()
        config.set_param('homestay_website_booking.bank_details', 'Ngân hàng kiểm thử - 123456')
        config.set_param('homestay_website_booking.bank_bin', '970415')
        config.set_param('homestay_website_booking.bank_account', '123456789')
        invoice.action_post()
        detail_url = '/dat-phong/hoa-don/%s/%s' % (booking.id, invoice.id)

        self.authenticate(customer.login, 'test_invoice_detail_password')
        listing = self.url_open('/dat-phong/hoa-don-cua-toi')
        self.assertEqual(listing.status_code, 200)
        self.assertIn(detail_url, listing.text)
        unpaid = self.url_open('/dat-phong/hoa-don-cua-toi?status=unpaid')
        self.assertIn(detail_url, unpaid.text)
        paid = self.url_open('/dat-phong/hoa-don-cua-toi?status=paid')
        self.assertNotIn(detail_url, paid.text)
        detail = self.url_open(detail_url)
        self.assertEqual(detail.status_code, 200)
        self.assertIn('Tiền phòng kiểm thử', detail.text)
        self.assertIn('Thanh toán số tiền còn thiếu', detail.text)
        self.assertIn('123456789', detail.text)
        detail_document = html.fromstring(detail.content)
        payment_form = detail_document.xpath(
            '//form[@action="%s/da-chuyen"]' % detail_url,
        )
        self.assertTrue(payment_form, 'Hóa đơn còn nợ phải có nút báo chuyển khoản')
        csrf_token = payment_form[0].xpath('.//input[@name="csrf_token"]/@value')[0]
        report_url = detail_url + '/da-chuyen'
        report = self.url_open(report_url, data={'csrf_token': csrf_token})
        self.assertEqual(report.status_code, 200)
        payment = self.env['homestay.payment'].sudo().search([
            ('registration_key', '=', 'portal-invoice:%s' % invoice.id),
        ])
        self.assertEqual(len(payment), 1)
        self.assertEqual(payment.amount, invoice.amount_residual)
        self.assertFalse(payment.account_payment_id)
        self.assertEqual(invoice.payment_state, 'not_paid')

        reported_detail = self.url_open(detail_url)
        self.assertIn('Đã nhận thông báo chuyển khoản', reported_detail.text)
        self.assertNotIn('/da-chuyen', reported_detail.text)
        repeated_report = self.url_open(report_url, data={'csrf_token': csrf_token})
        self.assertEqual(repeated_report.status_code, 200)
        self.assertEqual(payment.search_count([
            ('registration_key', '=', 'portal-invoice:%s' % invoice.id),
        ]), 1)

        self.authenticate(other_customer.login, 'test_invoice_detail_password')
        unauthorized = self.url_open(detail_url)
        self.assertEqual(unauthorized.status_code, 404)
        other_listing = self.url_open('/dat-phong/hoa-don-cua-toi')
        self.assertEqual(other_listing.status_code, 200)
        self.assertNotIn(detail_url, other_listing.text)

    def test_draft_invoice_payment_asks_only_for_unpaid_balance(self):
        portal_group = self.env.ref('base.group_portal')
        customer = self.env['res.users'].sudo().create({
            'name': 'Draft Invoice Customer',
            'login': 'draft_invoice_customer',
            'email': 'draft_invoice_customer@example.com',
            'password': 'test_draft_invoice_password',
            'groups_id': [(6, 0, [portal_group.id])],
        })
        room = self.env['homestay.room'].sudo().create({
            'name': 'Draft invoice room',
            'code': 'DRAFT-INVOICE-TEST',
            'price_per_hour': 160000,
            'price_per_night': 300000,
            'company_id': self.env.company.id,
        })
        start = datetime.now() + timedelta(days=10)
        booking = self.env['homestay.booking'].sudo().create({
            'partner_id': customer.partner_id.id,
            'guest_name': customer.name,
            'room_id': room.id,
            'planned_checkin_datetime': start,
            'planned_checkout_datetime': start + timedelta(hours=1),
            'pricing_type': 'hourly',
            'room_rate': 160000,
            'company_id': self.env.company.id,
            'website_request': True,
            'payment_ids': [(0, 0, {
                'payment_type': 'payment',
                'amount': 160000,
                'method': 'bank',
                'note': 'Đã thanh toán tiền phòng',
            })],
            'service_line_ids': [(0, 0, {
                'name': '[DEMO] Nước uống đóng chai',
                'quantity': 2,
                'unit_price': 10000,
            })],
        })
        income_account = self.env['account.account'].sudo().with_company(
            self.env.company,
        ).search([('account_type', '=', 'income')], limit=1)
        self.assertTrue(income_account, 'The test company needs an income account')
        invoice = self.env['account.move'].sudo().create({
            'move_type': 'out_invoice',
            'partner_id': customer.partner_id.id,
            'company_id': self.env.company.id,
            'homestay_booking_id': booking.id,
            'invoice_line_ids': [
                (0, 0, {
                    'name': 'Tiền phòng',
                    'quantity': 1,
                    'price_unit': 160000,
                    'account_id': income_account.id,
                }),
                (0, 0, {
                    'name': '[DEMO] Nước uống đóng chai',
                    'quantity': 2,
                    'price_unit': 10000,
                    'account_id': income_account.id,
                }),
            ],
        })
        config = self.env['ir.config_parameter'].sudo()
        config.set_param('homestay_website_booking.bank_details', 'Ngân hàng kiểm thử - 123456')
        config.set_param('homestay_website_booking.bank_bin', '970415')
        config.set_param('homestay_website_booking.bank_account', '123456789')
        detail_url = '/dat-phong/hoa-don/%s/%s' % (booking.id, invoice.id)

        self.authenticate(customer.login, 'test_draft_invoice_password')
        detail = self.url_open(detail_url)
        self.assertEqual(detail.status_code, 200)
        self.assertIn('amount=20000', detail.text)
        detail_document = html.fromstring(detail.content)
        payment_form = detail_document.xpath(
            '//form[@action="%s/da-chuyen"]' % detail_url,
        )
        self.assertTrue(payment_form, 'Draft invoice should offer payment for its unpaid balance')
        csrf_token = payment_form[0].xpath('.//input[@name="csrf_token"]/@value')[0]
        report = self.url_open(
            detail_url + '/da-chuyen',
            data={'csrf_token': csrf_token},
        )
        self.assertEqual(report.status_code, 200)
        payment = self.env['homestay.payment'].sudo().search([
            ('registration_key', '=', 'portal-invoice:%s' % invoice.id),
        ])
        self.assertEqual(len(payment), 1)
        self.assertEqual(payment.amount, 20000)
        self.assertFalse(payment.account_payment_id)
        self.assertEqual(invoice.state, 'draft')

        reported_detail = self.url_open(detail_url)
        self.assertIn('Đã nhận thông báo chuyển khoản', reported_detail.text)
        self.assertNotIn('/da-chuyen', reported_detail.text)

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
