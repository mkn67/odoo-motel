from datetime import datetime, timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import UserError, ValidationError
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

    def test_early_checkin_does_not_overlap_another_reservation(self):
        first = self._booking(start=self.start, end=self.start + timedelta(hours=2))
        first.action_confirm()
        later = self._booking(start=self.start + timedelta(hours=3),
                              end=self.start + timedelta(hours=5))
        later.action_confirm()
        with patch.object(fields.Datetime, 'now', return_value=self.start + timedelta(hours=1)):
            with self.assertRaises(ValidationError):
                later.action_checkin()
