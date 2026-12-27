from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    warehouses = env['stock.warehouse'].search([])
    for warehouse in warehouses:
        locations = env['stock.location'].search([
            ('company_id', '=', warehouse.company_id.id),
            ('usage', '=', 'inventory'),
            ('scrap_location', '=', False),
            ('name', '=ilike', 'Tiêu hao'),
        ], limit=2)
        values = {}
        if len(locations) == 1 and not warehouse.homestay_consumption_location_id:
            values['homestay_consumption_location_id'] = locations.id
        if warehouse.code == 'HP3':
            values['homestay_supplier_inspection'] = True
        if values:
            warehouse.write(values)
