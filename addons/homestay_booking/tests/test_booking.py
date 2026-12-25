from datetime import datetime, timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests.common import TransactionCase


class TestHomestayBooking(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        manager_group = cls.env.ref('homestay_booking.group_homestay_manager')
        cls.test_user = cls.env['res.users'].create({
            'name': 'Homestay Test Manager',
            'login': 'homestay_test_manager',
            'email': 'homestay-test@example.invalid',
            'groups_id': [(6, 0, [manager_group.id])],
        })
        cls.room_model = cls.env['homestay.room'].with_user(cls.test_user)
        cls.booking_model = cls.env['homestay.booking'].with_user(cls.test_user)
        cls.room = cls.room_model.create({
            'code': 'TEST-101',
            'name': 'Phòng kiểm thử 101',
            'room_type': 'single',
            'price_per_hour': 100000,
            'price_per_night': 300000,
        })
        cls.other_room = cls.room_model.create({
            'code': 'TEST-102',
            'name': 'Phòng kiểm thử 102',
            'room_type': 'double',
            'price_per_hour': 120000,
            'price_per_night': 400000,
        })
        cls.start = datetime(2030, 1, 1, 14, 0, 0)
        cls.end = datetime(2030, 1, 1, 18, 0, 0)

    def _booking(self, room=None, start=None, end=None):
        return self.booking_model.create({
            'guest_name': 'Khách kiểm thử',
            'guest_id_card': '001234567890',
            'room_id': (room or self.room).id,
            'planned_checkin_datetime': start or self.start,
            'planned_checkout_datetime': end or self.end,
            'pricing_type': 'hourly',
        })

    def test_overlap_is_rejected_only_for_holding_states(self):
        first = self._booking()
        first.action_confirm()
        second = self._booking()
        with self.assertRaises(ValidationError):
            second.action_confirm()
        first.cancel_reason = 'Khách đổi kế hoạch'
        first.action_cancel()
        second.action_confirm()

    def test_adjacent_period_and_other_room_are_allowed(self):
        first = self._booking()
        first.action_confirm()
        adjacent = self._booking(
            start=self.end,
            end=self.end + timedelta(hours=2),
        )
        adjacent.action_confirm()
        other_room_booking = self._booking(room=self.other_room)
        other_room_booking.action_confirm()

    def test_hourly_and_service_amounts_are_separate_from_payments(self):
        booking = self._booking()
        booking.service_line_ids = [
            (0, 0, {
                'name': 'Nước uống',
                'quantity': 2,
                'unit_price': 15000,
            }),
        ]
        self.assertEqual(booking.billing_units, 4)
        self.assertEqual(booking.room_amount, 400000)
        self.assertEqual(booking.service_amount, 30000)
        booking.payment_ids = [
            (0, 0, {
                'payment_type': 'deposit',
                'amount': 100000,
            }),
        ]
        self.assertEqual(booking.deposit, 100000)
        self.assertEqual(booking.amount_paid, 100000)
        self.assertEqual(booking.balance_due, 330000)

    def test_checkin_checkout_and_cleaning_workflow(self):
        booking = self._booking(
            start=datetime(2030, 1, 2, 10, 0, 0),
            end=datetime(2030, 1, 2, 20, 0, 0),
        )
        booking.action_confirm()
        actual_checkin = datetime(2030, 1, 2, 10, 1, 0)
        actual_checkout = datetime(2030, 1, 2, 12, 1, 0)
        with patch.object(fields.Datetime, 'now', return_value=actual_checkin):
            booking.action_checkin()
        self.assertEqual(booking.state, 'checkin')
        self.assertEqual(booking.room_id.state, 'occupied')
        with patch.object(fields.Datetime, 'now', return_value=actual_checkout):
            booking.action_checkout()
        self.assertEqual(booking.state, 'checkout')
        self.assertEqual(booking.room_id.state, 'cleaning')
        booking.room_id.action_set_available()
        with self.assertRaises(UserError):
            booking.action_done()
        self.assertEqual(booking.state, 'checkout')
        booking.payment_ids = [(0, 0, {
            'payment_type': 'payment',
            'amount': booking.balance_due,
        })]
        if 'financial_state' in booking._fields:
            with self.assertRaises(UserError):
                booking.action_done()
        else:
            booking.action_done()
            self.assertEqual(booking.state, 'done')

    def test_future_confirmation_does_not_change_occupied_room(self):
        first = self._booking()
        first.action_confirm()
        with patch.object(fields.Datetime, 'now', return_value=self.start):
            first.action_checkin()
        later = self._booking(start=self.end + timedelta(hours=1),
                              end=self.end + timedelta(hours=3))
        later.action_confirm()
        self.assertEqual(self.room.state, 'occupied')
        with patch.object(fields.Datetime, 'now', return_value=self.end + timedelta(hours=1)):
            with self.assertRaises(ValidationError):
                later.action_checkin()

    def test_late_hourly_checkout_is_not_charged_twice(self):
        booking = self._booking(start=self.start, end=self.start + timedelta(hours=2))
        booking.action_confirm()
        with patch.object(fields.Datetime, 'now', return_value=self.start):
            booking.action_checkin()
        with patch.object(fields.Datetime, 'now', return_value=self.start + timedelta(hours=3)):
            booking.action_checkout()
        self.assertEqual(booking.room_amount, 300000)
        self.assertFalse(booking.service_line_ids)

    def test_early_hourly_checkout_keeps_booked_hours_and_adds_surcharges(self):
        booking = self._booking()
        booking.action_confirm()
        booking.payment_ids = [(0, 0, {
            'payment_type': 'payment',
            'amount': 400000,
        })]
        with patch.object(fields.Datetime, 'now', return_value=self.start):
            booking.action_checkin()
        with patch.object(fields.Datetime, 'now', return_value=self.start + timedelta(hours=2)):
            booking.action_checkout()

        self.assertEqual(booking.billing_units, 4)
        self.assertEqual(booking.room_amount, 400000)
        self.assertEqual(booking.balance_due, 0)

        booking.service_line_ids = [(0, 0, {
            'name': 'Phụ thu minibar',
            'quantity': 1,
            'unit_price': 50000,
        })]
        self.assertEqual(booking.total_amount, 450000)
        self.assertEqual(booking.balance_due, 50000)

    def test_early_checkin_does_not_overlap_another_reservation(self):
        first = self._booking(start=self.start, end=self.start + timedelta(hours=2))
        first.action_confirm()
        later = self._booking(start=self.start + timedelta(hours=3),
                              end=self.start + timedelta(hours=5))
        later.action_confirm()
        with patch.object(fields.Datetime, 'now', return_value=self.start + timedelta(hours=1)):
            with self.assertRaises(ValidationError):
                later.action_checkin()

    def test_confirm_sets_reserved_and_cancel_restores_available(self):
        booking = self._booking(room=self.other_room)
        self.assertEqual(self.other_room.state, 'available')
        booking.action_confirm()
        self.assertEqual(self.other_room.state, 'reserved')
        booking.cancel_reason = 'Khách hủy giữ chỗ'
        booking.action_cancel()
        self.assertEqual(self.other_room.state, 'available')

    def test_confirmed_booking_move_updates_both_rooms(self):
        booking = self._booking()
        booking.action_confirm()
        booking.room_id = self.other_room
        self.assertEqual(self.room.state, 'available')
        self.assertEqual(self.other_room.state, 'reserved')
        self.assertEqual(booking.room_rate, self.other_room.price_per_hour)

    def test_complaint_blocks_reopening_a_cleaned_room(self):
        booking = self._booking()
        booking.partner_id = self.env['res.partner'].create({'name': 'Khách khiếu nại'})
        booking.action_confirm()
        with patch.object(fields.Datetime, 'now', return_value=self.start):
            booking.action_checkin()
        technician = self.env['res.users'].create({
            'name': 'Kỹ thuật kiểm thử', 'login': 'homestay_test_technician',
            'groups_id': [(6, 0, [self.env.ref('homestay_booking.group_homestay_maintenance').id])],
        })
        complaint = self.env['homestay.complaint'].with_user(self.test_user).create({
            'booking_id': booking.id, 'category': 'equipment', 'department': 'maintenance',
            'description': 'Máy lạnh không chạy',
            'blocks_room': True, 'assigned_user_id': technician.id,
        })
        self.assertEqual(complaint.room_id, booking.room_id)
        self.assertFalse(complaint.with_user(technician).has_access('read'))
        complaint.action_assign()
        self.assertEqual(complaint.activity_ids.user_id, technician)
        with patch.object(fields.Datetime, 'now', return_value=self.end):
            booking.action_checkout()
        task = booking.housekeeping_ids
        self.assertEqual(len(task), 1)
        with self.assertRaises(ValidationError):
            booking.room_id.action_set_available()
        task.action_done()
        self.assertTrue(booking.housekeeping_done)
        self.assertEqual(booking.room_id.state, 'cleaning')
        complaint.with_user(technician).action_start()
        with self.assertRaises(AccessError):
            complaint.with_user(technician).action_close()
        complaint.with_user(technician).resolution = 'Đã thay linh kiện và thử máy'
        complaint.with_user(technician).action_resolve()
        complaint.action_close()
        booking.room_id.action_set_available()
        self.assertEqual(booking.room_id.state, 'available')

    def test_deposit_refund_is_recorded_before_cancellation(self):
        booking = self._booking()
        wizard_model = self.env['homestay.payment.wizard'].with_user(self.test_user)
        deposit = wizard_model.create({'booking_id': booking.id, 'amount': 100000, 'payment_type': 'deposit'})
        deposit.action_confirm_payment()
        deposit.action_confirm_payment()
        self.assertEqual(len(booking.payment_ids), 1)
        booking.cancel_reason = 'Khách hủy trước khi nhận phòng'
        with self.assertRaises(UserError):
            booking.action_cancel()
        refund = wizard_model.create({
            'booking_id': booking.id, 'amount': 100000, 'payment_type': 'refund',
            'refund_of_id': booking.payment_ids.id, 'note': 'Khách hủy trước khi nhận phòng',
        })
        refund.action_confirm_payment()
        self.assertEqual(len(booking.payment_ids), 2)
        self.assertEqual(booking.amount_paid, 0)
        booking.action_cancel()
        self.assertEqual(booking.state, 'cancelled')

    def test_overnight_late_checkout_adds_single_surcharge(self):
        start = datetime(2030, 2, 1, 14, 0, 0)
        end = datetime(2030, 2, 2, 12, 0, 0)
        booking = self.booking_model.create({
            'guest_name': 'Khách qua đêm',
            'guest_id_card': '001234567890',
            'room_id': self.other_room.id,
            'planned_checkin_datetime': start,
            'planned_checkout_datetime': end,
            'pricing_type': 'overnight',
        })
        booking.action_confirm()
        with patch.object(fields.Datetime, 'now', return_value=start):
            booking.action_checkin()
        # Trả trễ 1 tiếng 30 phút -> làm tròn lên 2 giờ phụ thu, tiền phòng vẫn giữ 1 đêm
        with patch.object(fields.Datetime, 'now', return_value=end + timedelta(minutes=90)):
            booking.action_checkout()
        self.assertTrue(booking.has_late_fee)
        self.assertEqual(booking.billing_units, 1)
        self.assertEqual(booking.room_amount, 400000)
        self.assertEqual(booking.service_amount, 240000)
        self.assertEqual(booking.total_amount, 640000)

    def test_payment_wizard_creates_payment(self):
        booking = self._booking()
        booking.action_confirm()
        wizard = self.env['homestay.payment.wizard'].with_user(self.test_user).with_context(
            default_booking_id=booking.id,
        ).create({
            'booking_id': booking.id,
            'payment_type': 'deposit',
            'amount': 120000,
            'method': 'bank',
            'note': 'Cọc nhanh',
        })
        wizard.action_confirm_payment()
        self.assertEqual(booking.deposit, 120000)
        self.assertEqual(booking.balance_due, 280000)

    def test_qt04_checkin_requires_id_card(self):
        booking = self.booking_model.create({
            'guest_name': 'Khách thiếu CCCD',
            'room_id': self.room.id,
            'planned_checkin_datetime': self.start,
            'planned_checkout_datetime': self.end,
            'pricing_type': 'hourly',
        })
        booking.action_confirm()
        self.assertTrue(booking.id_card_missing)
        with patch.object(fields.Datetime, 'now', return_value=self.start):
            with self.assertRaises(ValidationError):
                booking.action_checkin()
        booking.guest_id_card = '001234567890'
        self.assertFalse(booking.id_card_missing)
        with patch.object(fields.Datetime, 'now', return_value=self.start):
            booking.action_checkin()
        self.assertEqual(booking.state, 'checkin')

    def test_checkin_wizard_requires_and_saves_id_card(self):
        partner = self.env['res.partner'].create({'name': 'Khách đặt online'})
        booking = self.booking_model.create({
            'guest_name': 'Khách đặt online',
            'partner_id': partner.id,
            'room_id': self.room.id,
            'planned_checkin_datetime': self.start,
            'planned_checkout_datetime': self.end,
            'pricing_type': 'hourly',
        })
        self.assertTrue(booking.id_card_missing)
        booking.action_confirm()
        self.assertTrue(booking.id_card_missing)
        booking.action_mark_payment_confirmed()
        self.assertEqual(booking.state, 'ready_checkin')
        self.assertTrue(booking.id_card_missing)

        wizard_model = self.env['homestay.checkin.wizard'].with_user(self.test_user)
        blank_wizard = wizard_model.create({
            'booking_id': booking.id,
            'guest_id_card': '   ',
            'id_card_verified': True,
        })
        with self.assertRaises(ValidationError):
            blank_wizard.action_confirm_checkin()

        unverified_wizard = wizard_model.create({
            'booking_id': booking.id,
            'guest_id_card': '001204012345',
            'id_card_verified': False,
        })
        with self.assertRaises(ValidationError):
            unverified_wizard.action_confirm_checkin()

        valid_wizard = wizard_model.create({
            'booking_id': booking.id,
            'guest_id_card': '001204012345',
            'id_card_verified': True,
        })
        with patch.object(fields.Datetime, 'now', return_value=self.start):
            valid_wizard.action_confirm_checkin()
        self.assertEqual(booking.state, 'checked_in')
        self.assertEqual(booking.guest_id_card, '001204012345')
        self.assertTrue(booking.id_card_verified)
        self.assertFalse(booking.id_card_missing)
        self.assertEqual(partner.homestay_id_card, '001204012345')

    def test_qt05_cancel_requires_reason(self):
        booking = self._booking()
        booking.action_confirm()
        with self.assertRaises(ValidationError):
            booking.action_cancel()
        self.assertEqual(booking.state, 'confirmed')
        booking.cancel_reason = 'Khách hủy giữ chỗ'
        booking.action_cancel()
        self.assertEqual(booking.state, 'cancelled')

