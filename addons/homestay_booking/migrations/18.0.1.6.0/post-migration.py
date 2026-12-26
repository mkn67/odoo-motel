from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    rooms = env['homestay.room'].sudo().search([('state', '=', 'cleaning')])
    Housekeeping = env['homestay.housekeeping'].sudo()
    for room in rooms:
        tasks = Housekeeping.search([
            ('room_id', '=', room.id),
            ('state', 'in', ('todo', 'in_progress')),
        ])
        if not tasks:
            continue
        if room._has_blocking_complaint():
            if not room._active_checkin_exists():
                room._set_operational_state('maintenance')
            continue
        target = 'cleaning' if tasks.filtered(lambda task: task.state == 'in_progress') else 'to_clean'
        if target != room.state:
            room._set_operational_state(target)
