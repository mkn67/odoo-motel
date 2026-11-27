from datetime import datetime, timedelta

from odoo.exceptions import AccessError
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
        self.assertFalse(self.env['account.move'].with_user(user).check_access_rights('read', raise_exception=False))
        line = self.env['homestay.service.line'].with_user(user).create({
            'booking_id': booking.id, 'name': 'Giặt ủi', 'quantity': 1, 'unit_price': 50000,
        })
        self.assertEqual(line.amount, 50000)
