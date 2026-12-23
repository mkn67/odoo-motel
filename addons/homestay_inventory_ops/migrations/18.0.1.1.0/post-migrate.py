from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    # Earlier releases used 'done' as soon as the picking was created.
    env = api.Environment(cr, SUPERUSER_ID, {})
    requests = env['homestay.stock.request'].search([('state', '=', 'done')])
    requests._refresh_after_transfer()
