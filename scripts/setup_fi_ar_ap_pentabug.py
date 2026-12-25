"""Cấu hình chuẩn VAS (5111, 33311, 1311, 1331, 3311, 1131, 1132), sổ quỹ/ngân hàng
và sản phẩm/thuế mặc định cho công ty Pentabug (ID 3) phục vụ FI-AR & FI-AP.

Chạy idempotent qua:
  odoo shell -c /etc/odoo/odoo.conf --no-http -d neondb ... < scripts/setup_fi_ar_ap_pentabug.py
"""
company = env['res.company'].browse(3).exists()
if not company or company.name != 'Pentabug' or company.currency_id.name != 'VND':
    raise ValueError('Cần công ty Pentabug ID 3 sử dụng VND.')

env3 = env(context=dict(env.context, allowed_company_ids=[company.id]))
company = env3['res.company'].browse(company.id)
Account = env3['account.account'].with_company(company)
Journal = env3['account.journal'].with_company(company)
Tax = env3['account.tax'].with_company(company)
Product = env3['product.product'].with_company(company)
Service = env3['homestay.service'].with_company(company)
ICP = env3['ir.config_parameter'].sudo()

try:
    # 1. Đảm bảo có tài khoản 5111 (Doanh thu lưu trú & dịch vụ) và lấy các TK VAS cần thiết
    def find_acc(code):
        return Account.search([('company_ids', 'in', [company.id]), ('code', '=', code)], limit=1)

    acc_5111 = find_acc('5111')
    if not acc_5111:
        acc_5111 = Account.create({
            'code': '5111',
            'name': 'Doanh thu bán hàng và cung cấp dịch vụ lưu trú',
            'account_type': 'income',
            'reconcile': False,
            'company_ids': [(6, 0, [company.id])],
        })
        print('[SETUP] Đã tạo tài khoản VAS 5111:', acc_5111.id)
    else:
        print('[SETUP] Tài khoản VAS 5111 đã tồn tại:', acc_5111.id)

    acc_1131 = find_acc('1131')
    acc_1132 = find_acc('1132')
    acc_33311 = find_acc('33311')
    acc_1311 = find_acc('1311')
    acc_1331 = find_acc('1331')
    acc_3311 = find_acc('3311')
    acc_111 = find_acc('111')
    acc_112 = find_acc('112')
    acc_1121 = find_acc('1121')

    for code, acc in [
        ('111', acc_111), ('112', acc_112), ('1121', acc_1121),
        ('1131', acc_1131), ('1132', acc_1132),
        ('1311', acc_1311), ('1331', acc_1331),
        ('3311', acc_3311), ('33311', acc_33311),
    ]:
        if not acc:
            raise ValueError(f'Thiếu tài khoản VAS bắt buộc: {code}')

    # Đảm bảo 1131 và 1132 cho phép đối soát (reconcile=True)
    for acc in (acc_1131, acc_1132):
        if not acc.reconcile:
            acc.reconcile = True
            print(f'[SETUP] Bật reconcile=True cho TK {acc.code}')

    # 2. Cấu hình sổ bán hàng INV mặc định TK 5111
    inv_journal = Journal.search([('company_id', '=', company.id), ('type', '=', 'sale')], limit=1)
    if inv_journal:
        inv_journal.default_account_id = acc_5111.id
        print(f'[SETUP] Sổ bán hàng {inv_journal.code} -> default_account_id = 5111')

    # 3. Cấu hình sổ Tiền mặt (CSH1) & Ngân hàng (BNK1) gắn TK trung gian 1131 / 1132
    for jtype in ('cash', 'bank'):
        journals = Journal.search([('company_id', '=', company.id), ('type', '=', jtype)])
        for journal in journals:
            if not journal.suspense_account_id:
                journal.suspense_account_id = acc_1121.id
            for line in journal.inbound_payment_method_line_ids:
                line.payment_account_id = acc_1131.id
            for line in journal.outbound_payment_method_line_ids:
                line.payment_account_id = acc_1132.id
            print(
                f'[SETUP] Sổ {journal.code} ({jtype}): '
                f'IN={journal.inbound_payment_method_line_ids.mapped("payment_account_id.code")}, '
                f'OUT={journal.outbound_payment_method_line_ids.mapped("payment_account_id.code")}, '
                f'suspense={journal.suspense_account_id.code}'
            )

    # 4. Tạo/cập nhật thuế GTGT đầu ra 10% (Đã gồm thuế - price_include) gắn TK 33311
    vat_sale_10_incl = Tax.search([
        ('company_id', '=', company.id),
        ('type_tax_use', '=', 'sale'),
        ('amount', '=', 10.0),
        ('price_include_override', '=', 'tax_included'),
    ], limit=1)
    if not vat_sale_10_incl:
        base_tax = Tax.search([
            ('company_id', '=', company.id),
            ('type_tax_use', '=', 'sale'),
            ('amount', '=', 10.0),
        ], limit=1)
        if base_tax:
            vat_sale_10_incl = base_tax.copy({
                'name': '10% GTGT (Đã gồm thuế)',
                'description': 'GTGT 10% đã gồm giá',
                'price_include_override': 'tax_included',
                'active': True,
            })
        else:
            vat_sale_10_incl = Tax.create({
                'name': '10% GTGT (Đã gồm thuế)',
                'description': 'GTGT 10% đã gồm giá',
                'type_tax_use': 'sale',
                'amount_type': 'percent',
                'amount': 10.0,
                'price_include_override': 'tax_included',
                'company_id': company.id,
                'invoice_repartition_line_ids': [
                    (0, 0, {'repartition_type': 'base'}),
                    (0, 0, {'repartition_type': 'tax', 'account_id': acc_33311.id}),
                ],
                'refund_repartition_line_ids': [
                    (0, 0, {'repartition_type': 'base'}),
                    (0, 0, {'repartition_type': 'tax', 'account_id': acc_33311.id}),
                ],
            })
        print('[SETUP] Đã tạo thuế bán ra:', vat_sale_10_incl.id, vat_sale_10_incl.name)
    # Đảm bảo repartition line trỏ đúng TK 33311
    for rep in vat_sale_10_incl.invoice_repartition_line_ids.filtered(lambda r: r.repartition_type == 'tax'):
        if rep.account_id != acc_33311:
            rep.account_id = acc_33311.id
    for rep in vat_sale_10_incl.refund_repartition_line_ids.filtered(lambda r: r.repartition_type == 'tax'):
        if rep.account_id != acc_33311:
            rep.account_id = acc_33311.id
    print(f'[SETUP] Thuế bán ra: {vat_sale_10_incl.name} (price_include={vat_sale_10_incl.price_include})')

    # 5. Sản phẩm dịch vụ lưu trú & phụ phí gắn TK 5111 + thuế GTGT 10% đã gồm thuế
    def ensure_service_product(name, list_price=0.0):
        prod = Product.search([
            ('name', '=', name),
            ('company_id', '=', company.id),
            ('type', '=', 'service'),
        ], limit=1)
        vals = {
            'sale_ok': True,
            'purchase_ok': False,
            'type': 'service',
            'company_id': company.id,
            'property_account_income_id': acc_5111.id,
            'taxes_id': [(6, 0, [vat_sale_10_incl.id])],
        }
        if not prod:
            vals.update({'name': name, 'list_price': list_price})
            prod = Product.create(vals)
            print(f'[SETUP] Đã tạo sản phẩm: {prod.id} {prod.name}')
        else:
            prod.write(vals)
            print(f'[SETUP] Đã cập nhật sản phẩm: {prod.id} {prod.name}')
        return prod

    room_prod = Product.search([
        ('name', '=', '[DEMO] Tiền thuê phòng'),
        ('company_id', '=', company.id),
    ], limit=1) or ensure_service_product('[DEMO] Tiền thuê phòng', 0.0)
    room_prod.write({
        'property_account_income_id': acc_5111.id,
        'taxes_id': [(6, 0, [vat_sale_10_incl.id])],
    })
    ICP.set_param('homestay_account.default_room_product_id', str(room_prod.id))
    print(f'[SETUP] default_room_product_id = {room_prod.id} ({room_prod.name})')

    minibar_prod = ensure_service_product('Phụ thu Minibar', 20000.0)
    late_prod = ensure_service_product('Phụ thu trả phòng quá giờ', 50000.0)
    damage_prod = ensure_service_product('Bồi thường hư hỏng thiết bị', 100000.0)
    laundry_prod = ensure_service_product('Dịch vụ giặt ủi', 50000.0)

    # Gán invoice_product_id cho homestay.service hiện có + tạo dịch vụ Bồi thường hư hỏng nếu chưa có
    manager_user = env3.ref('homestay_booking.group_homestay_manager').users.filtered('active')[:1]
    if not manager_user:
        raise ValueError('Không tìm thấy người dùng thuộc nhóm Quản lý để cập nhật danh mục dịch vụ.')
    ServiceMgr = env3['homestay.service'].with_user(manager_user).with_company(company)
    for svc in ServiceMgr.search([('company_id', '=', company.id)]):
        lname = (svc.name or '').lower()
        if 'giặt' in lname:
            svc.invoice_product_id = laundry_prod.id
        elif 'nước' in lname or 'minibar' in lname:
            svc.invoice_product_id = minibar_prod.id
        elif 'hư hỏng' in lname or 'bồi thường' in lname:
            svc.invoice_product_id = damage_prod.id
        elif 'quá giờ' in lname or 'trễ' in lname:
            svc.invoice_product_id = late_prod.id
        elif not svc.invoice_product_id:
            svc.invoice_product_id = room_prod.id
        print(f'[SETUP] Service {svc.id} ({svc.name}) -> product {svc.invoice_product_id.name}')

    if not ServiceMgr.search_count([('company_id', '=', company.id), ('name', 'ilike', 'hư hỏng')]):
        svc_dmg = ServiceMgr.create({
            'name': '[DEMO] Bồi thường hư hỏng',
            'unit_price': 100000.0,
            'company_id': company.id,
            'invoice_product_id': damage_prod.id,
        })
        print(f'[SETUP] Đã tạo dịch vụ: {svc_dmg.id} {svc_dmg.name}')

    # 6. Tắt hoàn toàn ngưỡng duyệt chi tự động (SoD) & cập nhật chính sách website không còn cọc 30%
    ICP.set_param('homestay.ap_approval_threshold', '0')
    ICP.set_param(
        'homestay_website_booking.booking_policy',
        'Nhận phòng: 14:00 - Trả phòng: 12:00\n'
        'Thanh toán: Khách hàng thanh toán 100% tiền phòng và phụ phí phát sinh (nếu có) khi trả phòng (Check-out).\n'
        'Hủy miễn phí trước 24 giờ so với giờ nhận phòng; hủy cần ghi nhận lý do tại quầy lễ tân.\n'
        'Trả phòng trễ quá 15 phút có thể phát sinh phụ thu theo giờ.',
    )

    env.cr.commit()
    print('[SETUP] HOÀN TẤT CẤU HÌNH FI-AR & FI-AP CHO PENTABUG!')
except Exception:
    env.cr.rollback()
    raise
