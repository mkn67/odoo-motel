"""Reset demo hospitality operational data while preserving Odoo accounts.

Run in Odoo shell with an explicit commit flag:

    RESET_COMMIT=1 odoo shell ... < scripts/reset_demo_operational_data.py

By default the script performs a dry run and rolls back. It removes bookings,
payments, housekeeping tasks, complaints and service lines, then resets rooms
to available. Res.users, room master data, services and company configuration
are preserved.
"""
import os

COMMIT = os.environ.get('RESET_COMMIT') == '1'

users_before = env['res.users'].sudo().search_count([])
counts_before = {
    'bookings': env['homestay.booking'].sudo().search_count([]),
    'payments': env['homestay.payment'].sudo().search_count([]),
    'housekeeping': env['homestay.housekeeping'].sudo().search_count([]),
    'complaints': env['homestay.complaint'].sudo().search_count([]),
    'service_lines': env['homestay.service.line'].sudo().search_count([]),
}

print('=== RESET DEMO OPERATIONAL DATA ===')
print('commit=%s users_preserved=%s counts_before=%s' % (COMMIT, users_before, counts_before))

if 'homestay_booking_id' in env['account.move']._fields:
    env.cr.execute(
        'UPDATE account_move SET homestay_booking_id = NULL '
        'WHERE homestay_booking_id IS NOT NULL'
    )
if env['homestay.stock.request']._table:
    env.cr.execute(
        'UPDATE homestay_stock_request SET booking_id = NULL '
        'WHERE booking_id IS NOT NULL'
    )
    env.cr.execute(
        'UPDATE homestay_stock_request SET complaint_id = NULL '
        'WHERE complaint_id IS NOT NULL'
    )
    env.cr.execute(
        'UPDATE homestay_stock_request SET housekeeping_id = NULL '
        'WHERE housekeeping_id IS NOT NULL'
    )

env.cr.execute('DELETE FROM homestay_payment')
env.cr.execute('DELETE FROM homestay_service_line')
env.cr.execute('DELETE FROM homestay_housekeeping')
env.cr.execute('DELETE FROM homestay_complaint')
env.cr.execute('DELETE FROM homestay_booking')

from odoo.addons.homestay_booking.models.room import HomestayRoom

rooms = env['homestay.room'].sudo().search([])
for room in rooms:
    super(HomestayRoom, room).write({'state': 'available'})

counts_after = {
    'bookings': env['homestay.booking'].sudo().search_count([]),
    'payments': env['homestay.payment'].sudo().search_count([]),
    'housekeeping': env['homestay.housekeeping'].sudo().search_count([]),
    'complaints': env['homestay.complaint'].sudo().search_count([]),
    'service_lines': env['homestay.service.line'].sudo().search_count([]),
}
users_after = env['res.users'].sudo().search_count([])
room_states = [(room.code, room.sudo().state) for room in rooms]
print('users_after=%s counts_after=%s rooms=%s' % (users_after, counts_after, room_states))

if users_after != users_before:
    env.cr.rollback()
    raise RuntimeError('Account count changed unexpectedly; reset rolled back.')

if COMMIT:
    env.cr.commit()
    print('=== RESET COMMITTED ===')
else:
    env.cr.rollback()
    print('=== DRY RUN ROLLED BACK (set RESET_COMMIT=1 to commit) ===')
