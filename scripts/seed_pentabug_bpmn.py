"""Run in Odoo shell on the local BPMN demo database."""
import os

from odoo import Command


company = env.company
warehouse = env['stock.warehouse'].search([('company_id', '=', company.id)], limit=1)
if not warehouse:
    raise ValueError('Công ty demo chưa có kho.')

roles = {
    'nhanvien': ('Nhân viên BPMN', 'homestay_booking.group_homestay_housekeeping'),
    'letan': ('Lễ tân BPMN', 'homestay_booking.group_homestay_reception'),
    'thukho': ('Thủ kho BPMN', 'homestay_booking.group_homestay_warehouse_keeper'),
    'quanly': ('Quản lý BPMN', 'homestay_booking.group_homestay_manager'),
    'ketoan': ('Kế toán BPMN', 'homestay_booking.group_homestay_accountant'),
    'dem1': ('Người đếm BPMN 1', 'homestay_inventory_ops.group_inventory_counter'),
    'dem2': ('Người đếm BPMN 2', 'homestay_inventory_ops.group_inventory_counter'),
}

demo_password = os.environ.get('PENTABUG_BPMN_DEMO_PASSWORD')
for key, (name, role) in roles.items():
    login = 'bpmn.%s' % key
    users = env['res.users'].with_context(no_reset_password=True)
    user = users.search([('login', '=', login)], limit=1)
    if not user:
        vals = {
            'name': name, 'login': login, 'email': '%s@example.invalid' % login,
            'company_id': company.id, 'company_ids': [Command.set(company.ids)],
            'groups_id': [Command.set(env.ref(role).ids)],
        }
        if demo_password:
            vals['password'] = demo_password
        users.create(vals)
    elif demo_password and user.company_id == company:
        user.password = demo_password

locations = env['stock.location']
minibar = locations.search([('location_id', '=', warehouse.view_location_id.id), ('name', '=', 'Minibar BPMN')], limit=1)
if not minibar:
    minibar = locations.create({
        'name': 'Minibar BPMN', 'usage': 'internal',
        'location_id': warehouse.view_location_id.id, 'company_id': company.id,
    })

partners = env['res.partner']
vendor = partners.search([('name', '=', 'NCC Vật tư An Bình (BPMN)'), ('company_id', '=', company.id)], limit=1)
if not vendor:
    vendor = partners.create({'name': 'NCC Vật tư An Bình (BPMN)', 'company_id': company.id, 'supplier_rank': 1})

items = [
    ('BPMN-NUOC', 'Nước suối 500 ml', 8),
    ('BPMN-XAPHONG', 'Xà phòng mini', 3),
    ('BPMN-KHAN', 'Khăn giấy hộp', 0),
    ('BPMN-BO', 'Bộ bàn chải', 0),
    ('BPMN-KIEM', 'Nước suối dùng kiểm kho', 10),
]
for code, name, opening in items:
    products = env['product.product']
    if products.search_count([('default_code', '=', code), ('company_id', '=', company.id)]):
        continue
    product = products.create({
        'name': name, 'type': 'consu', 'is_storable': True, 'purchase_ok': True,
        'default_code': code, 'company_id': company.id, 'standard_price': 5,
        'purchase_method': 'receive', 'taxes_id': [Command.clear()], 'supplier_taxes_id': [Command.clear()],
    })
    env['product.supplierinfo'].create({
        'partner_id': vendor.id, 'product_tmpl_id': product.product_tmpl_id.id,
        'price': 5, 'company_id': company.id,
    })
    if opening:
        quant = env['stock.quant'].with_context(inventory_mode=True).create({
            'product_id': product.id, 'location_id': warehouse.lot_stock_id.id, 'inventory_quantity': opening,
        })
        quant.with_context(inventory_name='Tồn mở đầu BPMN').action_apply_inventory()

env.cr.commit()
print('BPMN demo:', env.cr.dbname, warehouse.lot_stock_id.complete_name, minibar.complete_name)
for code, name, opening in items:
    print(code, name, opening)
