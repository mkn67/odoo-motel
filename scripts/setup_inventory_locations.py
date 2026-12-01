"""Thiết lập vị trí Minibar (HP3/Minibar) và đảm bảo sản phẩm vật tư theo dõi tồn kho cho Pentabug (ID 3)."""

company = env['res.company'].browse(3).exists()
if not company or company.name != 'Pentabug':
    raise ValueError('Không tìm thấy công ty Pentabug ID 3.')

env = env(context=dict(env.context, allowed_company_ids=[company.id]))
ResCompany = env['res.company'].sudo()
ResCompany.create_missing_transit_location()
ResCompany.create_missing_inventory_loss_location()
ResCompany.create_missing_production_location()
ResCompany.create_missing_scrap_location()
ResCompany.create_missing_scrap_sequence()

warehouse = env['stock.warehouse'].sudo().search([('company_id', '=', company.id)], order='id asc', limit=1)
if not warehouse:
    raise ValueError('Pentabug chưa có kho.')

Location = env['stock.location'].sudo()
minibar_loc = Location.search([
    ('company_id', '=', company.id),
    ('usage', '=', 'internal'),
    ('name', 'ilike', 'minibar'),
], limit=1)
if not minibar_loc:
    minibar_loc = Location.create({
        'name': 'Minibar',
        'usage': 'internal',
        'location_id': warehouse.view_location_id.id,
        'company_id': company.id,
    })
    print('Đã tạo vị trí mới:', minibar_loc.complete_name)
else:
    print('Đã có vị trí:', minibar_loc.complete_name)

templates = env['product.template'].sudo().search([
    ('company_id', '=', company.id),
    ('type', '=', 'consu'),
    ('is_storable', '=', False),
])
if templates:
    templates.write({'is_storable': True})
    print('Đã bật theo dõi tồn kho cho %s sản phẩm.' % len(templates))
else:
    print('Tất cả sản phẩm vật tư Pentabug đã bật theo dõi tồn kho.')

env.flush_all()
env.cr.commit()
print('Hoàn tất cấu hình vị trí và sản phẩm kiểm kê cho Pentabug.')
