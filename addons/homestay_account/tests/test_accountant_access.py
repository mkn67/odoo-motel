from datetime import datetime, timedelta
from unittest.mock import patch

from odoo import fields
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase


class TestAccountantAccess(TransactionCase):
    def test_accountant_cannot_change_booking_operation(self):
        role = self.env.ref('homestay_booking.group_homestay_accountant')
        user = self.env['res.users'].create({
            'name': 'Kế toán kiểm thử', 'login': 'accountant_booking_test',
            'groups_id': [(6, 0, [self.env.ref('base.group_user').id, role.id])],
        })
        room = self.env['homestay.room'].create({
            'code': 'ACCT-TEST', 'name': 'Phòng kế toán kiểm thử',
            'price_per_hour': 100000, 'price_per_night': 300000,
        })
        booking = self.env['homestay.booking'].create({
            'guest_name': 'Khách kiểm thử', 'room_id': room.id,
            'planned_checkin_datetime': datetime(2030, 1, 1),
            'planned_checkout_datetime': datetime(2030, 1, 1) + timedelta(days=1),
        }).with_user(user)
        self.assertEqual(booking.guest_name, 'Khách kiểm thử')
        with self.assertRaises(AccessError):
            booking.write({'guest_name': 'Đổi tên'})

    def test_reception_can_add_service_without_accounting_access(self):
        role = self.env.ref('homestay_booking.group_homestay_reception')
        user = self.env['res.users'].create({
            'name': 'Lễ tân kiểm thử', 'login': 'reception_service_test',
            'groups_id': [(6, 0, [self.env.ref('base.group_user').id, role.id])],
        })
        room = self.env['homestay.room'].create({
            'code': 'RECEP-TEST', 'name': 'Phòng lễ tân kiểm thử',
            'price_per_hour': 100000, 'price_per_night': 300000,
        })
        booking = self.env['homestay.booking'].create({
            'guest_name': 'Khách kiểm thử', 'room_id': room.id,
            'planned_checkin_datetime': datetime(2030, 1, 1),
            'planned_checkout_datetime': datetime(2030, 1, 1) + timedelta(days=1),
        })
        line = self.env['homestay.service.line'].with_user(user).create({
            'booking_id': booking.id, 'name': 'Giặt ủi', 'quantity': 1, 'unit_price': 50000,
        })
        self.assertEqual(line.amount, 50000)

        # Kiểm tra đúng ACL / Record Rules FI-AR hiện hành cho Lễ tân thuần:
        Move = self.env['account.move'].with_user(user)
        self.assertTrue(Move.check_access_rights('read', raise_exception=False))
        self.assertTrue(Move.check_access_rights('create', raise_exception=False))
        self.assertTrue(Move.check_access_rights('write', raise_exception=False))
        self.assertFalse(Move.check_access_rights('unlink', raise_exception=False))

        partner = self.env['res.partner'].create({'name': 'Khách hóa đơn lễ tân'})
        out_inv = Move.create({'move_type': 'out_invoice', 'partner_id': partner.id})
        self.assertEqual(out_inv.move_type, 'out_invoice')
        with self.assertRaises(AccessError):
            Move.create({'move_type': 'in_invoice', 'partner_id': partner.id})
        with self.assertRaises(AccessError):
            Move.create({'move_type': 'entry'})
        with self.assertRaises(AccessError):
            out_inv.unlink()


class TestLodgingSettlement(AccountTestInvoicingCommon):
    def _finish_housekeeping(self, booking):
        task = booking.housekeeping_ids
        task.action_start()
        task.write({
            'checklist_bed': True,
            'checklist_bathroom': True,
            'checklist_amenities': True,
            'checklist_equipment': True,
        })
        task.action_done()

    def _checkout_booking(self, code, payment_amount=0):
        manager = self.env['res.users'].create({
            'name': 'Quản lý kiểm thử ' + code,
            'login': 'homestay_manager_' + code.lower(),
            'groups_id': [(6, 0, [self.env.ref(xmlid).id for xmlid in (
                'homestay_booking.group_homestay_manager', 'account.group_account_manager',
            )])],
        })
        room = self.env['homestay.room'].with_user(manager).create({
            'code': code,
            'name': 'Phòng kiểm thử ' + code,
            'price_per_hour': 100,
        })
        product = self.env['product.product'].create({
            'name': 'Dịch vụ lưu trú ' + code,
            'type': 'service',
            'taxes_id': [(5, 0, 0)],
            'property_account_income_id': self.company_data['default_account_revenue'].id,
        })
        start = fields.Datetime.now()
        booking = self.env['homestay.booking'].with_user(manager).create({
            'guest_name': self.partner_a.name,
            'partner_id': self.partner_a.id,
            'guest_id_card': '001234567890',
            'id_card_verified': True,
            'room_id': room.id,
            'planned_checkin_datetime': start,
            'planned_checkout_datetime': start + timedelta(hours=2),
            'pricing_type': 'hourly',
            'invoice_product_id': product.id,
        })
        if payment_amount:
            booking.payment_ids = [(0, 0, {
                'payment_type': 'payment',
                'amount': payment_amount,
                'method': 'bank',
                'note': 'Tiền phòng đã thu trước',
            })]
        booking.action_confirm()
        with patch.object(fields.Datetime, 'now', return_value=start):
            booking.action_checkin()
        with patch.object(fields.Datetime, 'now', return_value=start + timedelta(hours=2)):
            booking.action_checkout()
        invoice = self.env['account.move'].sudo().search([
            ('homestay_booking_id', '=', booking.id),
            ('move_type', '=', 'out_invoice'),
        ], limit=1)
        return booking, invoice

    def test_reception_checkout_button_keeps_invoice_draft_for_review(self):
        manager = self.env['res.users'].create({
            'name': 'Quản lý thanh toán trả phòng', 'login': 'homestay_checkout_manager',
            'groups_id': [(6, 0, [self.env.ref(xmlid).id for xmlid in (
                'homestay_booking.group_homestay_manager', 'account.group_account_manager',
            )])],
        })
        receptionist = self.env['res.users'].create({
            'name': 'Lễ tân thanh toán trả phòng', 'login': 'homestay_checkout_reception',
            'groups_id': [(6, 0, [
                self.env.ref('base.group_user').id,
                self.env.ref('homestay_booking.group_homestay_reception').id,
            ])],
        })
        room = self.env['homestay.room'].with_user(manager).create({
            'code': 'TEST-RECEPTION-SETTLEMENT',
            'name': 'Phòng kiểm thử thanh toán lễ tân',
            'price_per_hour': 100,
        })
        product = self.env['product.product'].create({
            'name': 'Dịch vụ lưu trú thanh toán lễ tân',
            'type': 'service',
            'taxes_id': [(5, 0, 0)],
            'property_account_income_id': self.company_data['default_account_revenue'].id,
        })
        start = fields.Datetime.now()
        booking = self.env['homestay.booking'].with_user(manager).create({
            'guest_name': self.partner_a.name,
            'partner_id': self.partner_a.id,
            'guest_id_card': '001234567890',
            'id_card_verified': True,
            'room_id': room.id,
            'planned_checkin_datetime': start,
            'planned_checkout_datetime': start + timedelta(hours=2),
            'pricing_type': 'hourly',
            'invoice_product_id': product.id,
        })
        booking.payment_ids = [(0, 0, {
            'payment_type': 'payment',
            'amount': 200,
            'method': 'bank',
            'note': 'Tiền phòng đã thu trước',
        })]
        booking.action_confirm()
        with patch.object(fields.Datetime, 'now', return_value=start):
            booking.action_checkin()
        with patch.object(fields.Datetime, 'now', return_value=start + timedelta(hours=1)):
            booking.action_checkout()
        draft_invoice = self.env['account.move'].sudo().search([
            ('homestay_booking_id', '=', booking.id),
            ('move_type', '=', 'out_invoice'),
        ], limit=1)
        room_line = draft_invoice.invoice_line_ids.filtered(
            lambda line: line.name.startswith('Tiền phòng'),
        )
        self.assertEqual(draft_invoice.state, 'draft')
        self.assertEqual(draft_invoice.amount_total, 200)
        self.assertEqual(room_line.quantity, 2)
        booking.service_line_ids = [(0, 0, {
            'name': 'Phụ thu minibar',
            'quantity': 1,
            'unit_price': 50,
        })]

        action = booking.with_user(receptionist).action_open_checkout_payment()
        invoice = self.env['account.move'].sudo().search([
            ('homestay_booking_id', '=', booking.id),
            ('move_type', '=', 'out_invoice'),
        ], limit=1)
        self.assertEqual(invoice.state, 'draft')
        self.assertEqual(invoice.amount_total, 250)
        self.assertEqual(action['res_model'], 'account.move')
        invoice.with_user(receptionist).action_post()
        invoice.invalidate_recordset(['state', 'amount_residual', 'payment_state'])
        self.assertEqual(invoice.state, 'posted')
        self.assertEqual(invoice.amount_residual, 50)
        action = booking.with_user(receptionist).action_open_checkout_payment()
        self.assertEqual(action['res_model'], 'homestay.payment.wizard')
        self.assertEqual(booking.financial_state, 'open')

        wizard = self.env['homestay.payment.wizard'].with_user(receptionist).create({
            'booking_id': booking.id,
            'payment_type': 'payment',
            'amount': 50,
            'method': 'bank',
            'note': 'Thu phụ thu minibar',
        })
        wizard.action_confirm_payment()
        self.assertEqual(booking.amount_paid, 250)
        self.assertEqual(booking.balance_due, 0)
        self.assertEqual(booking.financial_state, 'in_payment')

    def test_booking_deposit_and_balance_are_reconciled_before_completion(self):
        manager = self.env['res.users'].create({
            'name': 'Quản lý kiểm thử hóa đơn', 'login': 'homestay_invoice_test_manager',
            'groups_id': [(6, 0, [self.env.ref(xmlid).id for xmlid in (
                'homestay_booking.group_homestay_manager', 'account.group_account_manager',
            )])],
        })
        room = self.env['homestay.room'].with_user(manager).create({
            'code': 'TEST-ACCOUNT-STAY', 'name': 'Phòng kiểm thử tất toán', 'price_per_hour': 100,
        })
        product = self.env['product.product'].create({
            'name': 'Dịch vụ lưu trú', 'type': 'service', 'taxes_id': [(5, 0, 0)],
            'property_account_income_id': self.company_data['default_account_revenue'].id,
        })
        start = fields.Datetime.now()
        booking = self.env['homestay.booking'].with_user(manager).create({
            'guest_name': self.partner_a.name, 'partner_id': self.partner_a.id, 'room_id': room.id,
            'guest_id_card': '001234567890',
            'id_card_verified': True,
            'planned_checkin_datetime': start, 'planned_checkout_datetime': start + timedelta(hours=2),
            'pricing_type': 'hourly', 'invoice_product_id': product.id,
        })
        booking.action_confirm()
        booking.payment_ids = [(0, 0, {'payment_type': 'deposit', 'amount': 50, 'method': 'bank'})]
        with patch.object(fields.Datetime, 'now', return_value=start):
            booking.action_checkin()
        with patch.object(fields.Datetime, 'now', return_value=start + timedelta(hours=2)):
            booking.action_checkout()
            self._finish_housekeeping(booking)
        result = booking.action_create_invoice()
        invoice = self.env['account.move'].with_user(manager).browse(result['res_id'])
        self.assertEqual(invoice.amount_total, 200)
        with self.assertRaises(UserError):
            booking.action_create_invoice()
        invoice.action_post()
        booking.action_sync_receipts()
        self.assertEqual(invoice.amount_residual, 150)
        booking.payment_ids = [(0, 0, {'payment_type': 'payment', 'amount': 150, 'method': 'bank'})]
        with self.assertRaises(UserError):
            booking.action_done()
        booking.action_sync_receipts()
        self.assertEqual(invoice.amount_residual, 0)
        self.assertEqual(booking.financial_state, 'settled')
        self.assertEqual(len(booking.payment_ids.account_payment_id), 2)
        booking.action_done()
        self.assertEqual(booking.state, 'done')
        booking.action_done()
        self.assertEqual(booking.state, 'done')

    def test_booking_auto_completes_when_invoice_is_paid_after_cleaning(self):
        booking, invoice = self._checkout_booking('AUTO-CLEAN-FIRST', payment_amount=200)
        self._finish_housekeeping(booking)
        self.assertEqual(booking.state, 'checkout')
        invoice.action_post()
        invoice.invalidate_recordset(['state', 'payment_state', 'amount_residual'])
        self.assertEqual(invoice.state, 'posted')
        self.assertTrue(invoice.currency_id.is_zero(invoice.amount_residual))
        self.assertIn(invoice.payment_state, ('in_payment', 'paid'))
        self.assertEqual(booking.state, 'done')

    def test_booking_auto_completes_when_cleaning_finishes_after_payment(self):
        booking, invoice = self._checkout_booking('AUTO-PAY-FIRST')
        invoice.action_post()
        invoice.invalidate_recordset(['amount_residual', 'payment_state'])
        self.assertFalse(invoice.currency_id.is_zero(invoice.amount_residual))
        booking.payment_ids = [(0, 0, {
            'payment_type': 'payment',
            'amount': 200,
            'method': 'bank',
            'note': 'Thanh toán hóa đơn',
        })]
        booking.action_sync_receipts()
        invoice.invalidate_recordset(['amount_residual', 'payment_state'])
        self.assertTrue(invoice.currency_id.is_zero(invoice.amount_residual))
        self.assertIn(invoice.payment_state, ('in_payment', 'paid'))
        self.assertEqual(booking.state, 'checkout')
        self._finish_housekeeping(booking)
        self.assertEqual(booking.state, 'done')

    def test_booking_auto_completes_after_receipt_is_linked_when_cleaning_is_done(self):
        booking, invoice = self._checkout_booking('AUTO-RECEIPT-LAST')
        self._finish_housekeeping(booking)
        invoice.with_user(booking.env.user).action_post()
        wizard = self.env['homestay.payment.wizard'].with_user(booking.env.user).create({
            'booking_id': booking.id,
            'payment_type': 'payment',
            'amount': invoice.amount_residual,
            'method': 'bank',
            'note': 'Thanh toán sau khi dọn phòng',
        })
        wizard.action_confirm_payment()
        invoice.invalidate_recordset(['payment_state', 'amount_residual'])
        self.assertTrue(invoice.currency_id.is_zero(invoice.amount_residual))
        self.assertIn(invoice.payment_state, ('in_payment', 'paid'))
        self.assertTrue(booking.payment_ids.account_payment_id)
        self.assertEqual(booking.state, 'done')
