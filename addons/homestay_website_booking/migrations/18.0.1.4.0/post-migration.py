from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    xmlids = (
        'menu_my_invoices',
        'my_invoices_page',
        'customer_invoice_detail',
    )

    for name in xmlids:
        record = env.ref('homestay_website_booking.%s' % name, raise_if_not_found=False)
        if record:
            record.unlink()
        env['ir.model.data'].search([
            ('module', '=', 'homestay_website_booking'),
            ('name', '=', name),
        ]).unlink()
