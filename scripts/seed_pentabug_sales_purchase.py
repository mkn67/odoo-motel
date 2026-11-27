"""Dữ liệu demo Pentabug. Chạy qua Odoo shell, toàn bộ trong một giao dịch.

Không xác nhận chứng từ, tạo bút toán, thay tồn kho hay sửa dữ liệu đã có.
Các bản ghi tạo bởi script có external ID để chạy lại không bị trùng.
"""
from datetime import timedelta
from odoo import fields

company = env['res.company'].browse(3).exists()
if not company or company.name != 'Pentabug' or company.currency_id.name != 'VND':
    raise ValueError('Cần công ty ID 3 tên Pentabug dùng VND; dừng để tránh ghi nhầm.')
for module_name in ('account', 'purchase', 'stock', 'homestay_booking'):
    module = env['ir.module.module'].search([('name', '=', module_name), ('state', '=', 'installed')], limit=1)
    if not module:
        raise ValueError('Module %s chưa cài xong.' % module_name)

env = env(context=dict(env.context, allowed_company_ids=[company.id]))
company = env['res.company'].browse(company.id)
created = []
existing = []

def seed(key, model, values):
    xmlid = 'pentabug_seed.' + key
    record = env.ref(xmlid, raise_if_not_found=False)
    if record:
        if record._name != model:
            raise ValueError('%s trỏ sai model.' % xmlid)
        if 'company_id' in record._fields and record.company_id and record.company_id != company:
            raise ValueError('%s thuộc công ty khác.' % xmlid)
        existing.append(xmlid)
        return record
    record = env[model].with_company(company).sudo().create(values)
    env['ir.model.data'].sudo().create({
        'module': 'pentabug_seed', 'name': key, 'model': model,
        'res_id': record.id, 'noupdate': True,
    })
    created.append(xmlid)
    return record

try:
    customer = seed('customer_demo', 'res.partner', {
        'name': '[DEMO] Nguyễn Minh An', 'company_id': company.id,
        'customer_rank': 1, 'phone': '0900000001',
    })
    supplier = seed('supplier_demo', 'res.partner', {
        'name': '[DEMO] Nhà cung cấp vật tư Hoa Phượng', 'company_id': company.id,
        'supplier_rank': 1, 'phone': '0900000002',
    })
    room_product = seed('product_room_service', 'product.product', {
        'name': '[DEMO] Tiền thuê phòng', 'default_code': 'DEMO-THUE-PHONG',
        'type': 'service', 'list_price': 350000, 'sale_ok': True,
        'purchase_ok': False, 'company_id': company.id, 'taxes_id': [(5, 0, 0)],
    })
    products = []
    for key, name, code, cost, price in (
        ('product_water', '[DEMO] Nước uống đóng chai', 'DEMO-NUOC', 5000, 10000),
        ('product_towel', '[DEMO] Khăn tắm', 'DEMO-KHAN', 45000, 60000),
        ('product_toiletries', '[DEMO] Bộ vệ sinh cá nhân', 'DEMO-VESINH', 12000, 20000),
    ):
        product = seed(key, 'product.product', {
            'name': name, 'default_code': code, 'type': 'consu', 'is_storable': True,
            'standard_price': cost, 'list_price': price, 'sale_ok': True,
            'purchase_ok': True, 'company_id': company.id,
            'taxes_id': [(5, 0, 0)], 'supplier_taxes_id': [(5, 0, 0)],
        })
        products.append(product)
        seed(key + '_vendor', 'product.supplierinfo', {
            'partner_id': supplier.id, 'product_tmpl_id': product.product_tmpl_id.id,
            'price': cost, 'currency_id': company.currency_id.id,
            'company_id': company.id, 'min_qty': 1,
        })
    seed('service_water', 'homestay.service', {
        'name': '[DEMO] Nước uống đóng chai', 'code': 'DEMO-NUOC',
        'unit_price': 10000, 'uom_name': 'Chai', 'company_id': company.id,
    })
    seed('service_laundry', 'homestay.service', {
        'name': '[DEMO] Giặt ủi', 'code': 'DEMO-GIATUI',
        'unit_price': 50000, 'uom_name': 'Lần', 'company_id': company.id,
    })

    # Purchase + Stock requires an incoming operation type owned by this company.
    picking_type = env['stock.picking.type'].sudo().search([
        ('company_id', '=', company.id), ('code', '=', 'incoming'),
        ('warehouse_id', '!=', False),
    ], order='id', limit=1)
    if not picking_type:
        warehouses = env['stock.warehouse'].sudo().with_context(active_test=False).search([
            ('company_id', '=', company.id),
        ])
        if warehouses:
            raise ValueError(
                'Pentabug đã có kho nhưng không có loại hoạt động nhập kho đang hoạt động; '
                'kiểm tra cấu hình kho trước khi chạy lại.'
            )
        warehouse = seed('warehouse_main', 'stock.warehouse', {
            'name': 'Kho Nhà nghỉ Hoa Phượng', 'code': 'HP3',
            'company_id': company.id,
        })
        picking_type = warehouse.in_type_id
        if not picking_type or picking_type.company_id != company:
            raise ValueError('Không tạo được loại hoạt động nhập kho cho Pentabug.')
        print('Đã tạo kho và loại hoạt động nhập kho cho Pentabug.')
    else:
        print('Sử dụng loại hoạt động nhập kho: %s' % picking_type.display_name)

    order = seed('purchase_rfq', 'purchase.order', {
        'partner_id': supplier.id, 'company_id': company.id,
        'currency_id': company.currency_id.id, 'picking_type_id': picking_type.id,
        'notes': 'Dữ liệu demo: báo giá vật tư cho Nhà nghỉ Hoa Phượng.',
    })
    for index, (product, qty, cost) in enumerate(zip(products, (24, 10, 20), (5000, 45000, 12000)), 1):
        seed('purchase_rfq_line_%s' % index, 'purchase.order.line', {
            'order_id': order.id, 'product_id': product.id, 'name': product.display_name,
            'product_qty': qty, 'product_uom': product.uom_po_id.id,
            'price_unit': cost, 'date_planned': fields.Datetime.now(),
            'taxes_id': [(5, 0, 0)],
        })

    rooms = env['homestay.room'].sudo().search([('company_id', '=', company.id)], order='id', limit=1)
    if rooms:
        start = fields.Datetime.now() + timedelta(days=7)
        booking = seed('booking_demo', 'homestay.booking', {
            'company_id': company.id, 'partner_id': customer.id,
            'guest_name': customer.name, 'guest_phone': customer.phone,
            'room_id': rooms.id, 'planned_checkin_datetime': start,
            'planned_checkout_datetime': start + timedelta(days=1),
            'pricing_type': 'overnight', 'note': '[DEMO] Phiếu nháp để thực hành bán phòng.',
        })
        print('Phiếu thuê demo: %s (trạng thái %s)' % (booking.name, booking.state))
    else:
        print('CHÚ Ý: Pentabug chưa có phòng, bỏ qua phiếu thuê demo.')

    journals = env['account.journal'].with_company(company).sudo().search([
        ('company_id', '=', company.id), ('type', 'in', ('sale', 'purchase')),
    ])
    for kind, label in (('sale', 'bán hàng'), ('purchase', 'mua hàng')):
        if not journals.filtered(lambda j: j.type == kind):
            print('THIẾU sổ nhật ký %s cho Pentabug; cần thiết lập kế toán trước khi lập hóa đơn.' % label)
    print('Đơn hỏi giá mua hàng: %s (trạng thái %s)' % (order.name, order.state))
    print('Sản phẩm tiền phòng: %s; tiền tệ công ty: %s' % (room_product.display_name, company.currency_id.name))
    env.flush_all()
    env.cr.commit()
    print('Hoàn tất: tạo %s bản ghi, giữ nguyên %s bản ghi seed đã có.' % (len(created), len(existing)))
    print('Dữ liệu [DEMO] chỉ để thực hành; chưa xác nhận mua hàng, nhập kho hoặc hạch toán.')
except Exception:
    env.cr.rollback()
    raise
