"""Quy trình 04: Xuất kho (Định mức & xuất đủ + Thiếu hàng 3 nhánh: xuất 1 phần / chờ mua bù / hủy)."""
from odoo import Command
from odoo.exceptions import AccessError, ValidationError


def run_04_xuat_kho(pc):
    env = pc['env']
    company = pc['company']
    housekeeping = pc['users']['housekeeping']
    keeper = pc['users']['keeper']
    manager = pc['users']['manager']
    warehouse = pc['warehouse']
    minibar = pc['minibar_loc']
    water = pc['water']

    # Dùng sản phẩm riêng để không bị ảnh hưởng bởi tồn hiện có của DB
    item = env['product.product'].sudo().with_company(company).create({
        'name': '[PROC] Vật tư xuất kho mẫu',
        'type': 'consu',
        'is_storable': True,
        'purchase_ok': True,
        'standard_price': 5000,
        'purchase_method': 'receive',
        'company_id': company.id,
        'taxes_id': [Command.clear()],
        'supplier_taxes_id': [Command.clear()],
    })
    set_stock(pc, item, 10, warehouse.lot_stock_id)
    print('  [1] Thiết lập tồn kho đầu kỳ = 10 đơn vị')

    # --- Nhánh 1: Kiểm tra định mức -> trả sửa -> xuất đủ ---
    sr_full = env['homestay.stock.request'].with_user(housekeeping).with_company(company).create({
        'warehouse_id': warehouse.id,
        'issue_type': 'minibar',
        'source_location_id': warehouse.lot_stock_id.id,
        'dest_location_id': minibar.id,
        'line_ids': [Command.create({'product_id': item.id, 'max_quota': 5, 'qty_requested': 8})],
    })
    sr_full.action_submit()
    try:
        sr_full.with_user(keeper).action_check_availability()
    except ValidationError:
        print('  [GUARD] Chặn duyệt xuất kho vượt định mức (8 > 5)')
    else:
        raise AssertionError('Không chặn xuất kho vượt định mức!')

    sr_full.with_user(keeper).review_reason = 'Vượt định mức minibar'
    sr_full.with_user(keeper).action_return_for_correction()
    sr_full.line_ids.qty_requested = 4
    sr_full.action_submit()
    sr_full.with_user(keeper).action_check_availability()
    assert sr_full.state == 'checked'
    sr_full.with_user(keeper).action_issue_full()
    complete_handover(pc, sr_full)
    assert sr_full.state == 'done' and sr_full.line_ids.qty_actual == 4
    print(f'  [2] Xuất đủ {sr_full.name}: thực xuất 4 -> còn tồn kho chính 6, Minibar +4')

    # --- Nhánh 2: Thiếu hàng -> Xuất một phần ---
    sr_part = env['homestay.stock.request'].with_user(housekeeping).with_company(company).create({
        'warehouse_id': warehouse.id,
        'issue_type': 'minibar',
        'source_location_id': warehouse.lot_stock_id.id,
        'dest_location_id': minibar.id,
        'line_ids': [Command.create({'product_id': item.id, 'qty_requested': 10})],
    })
    sr_part.action_submit()
    sr_part.with_user(keeper).action_check_availability()
    assert sr_part.state == 'shortage'
    try:
        sr_part.with_user(keeper).action_choose_partial()
    except AccessError:
        print('  [GUARD] Chặn Thủ kho chọn nhánh thiếu hàng thay người yêu cầu')
    else:
        raise AssertionError('Không chặn Thủ kho chọn phương án thiếu hàng!')

    sr_part.action_choose_partial()
    sr_part.with_user(keeper).action_issue_partial()
    complete_handover(pc, sr_part)
    assert sr_part.state == 'partial_done' and sr_part.line_ids.qty_actual == 6 and not sr_part.purchase_request_ids
    print(f'  [3] Nhánh xuất một phần {sr_part.name}: thực xuất 6, không sinh YCMH')

    # --- Nhánh 3: Thiếu hàng -> Chờ nhập bù -> Nhận hàng -> Xuất ---
    sr_wait = env['homestay.stock.request'].with_user(housekeeping).with_company(company).create({
        'warehouse_id': warehouse.id,
        'issue_type': 'minibar',
        'source_location_id': warehouse.lot_stock_id.id,
        'dest_location_id': minibar.id,
        'line_ids': [Command.create({'product_id': item.id, 'qty_requested': 5})],
    })
    sr_wait.action_submit()
    sr_wait.with_user(keeper).action_check_availability()
    assert sr_wait.state == 'shortage'
    sr_wait.action_choose_wait()
    sr_wait.with_user(keeper).action_wait_purchase()
    assert sr_wait.state == 'waiting_stock' and len(sr_wait.purchase_request_ids) == 1
    pr_replenish = sr_wait.sudo().purchase_request_ids
    pr_replenish.with_user(keeper).line_ids.vendor_id = pc['supplier'].id
    pr_replenish.with_user(keeper).action_warehouse_confirm()
    pr_replenish.with_user(manager).action_approve()
    pr_replenish.with_user(manager).action_create_po()
    po = pr_replenish.purchase_order_ids[0].with_user(manager)
    po.button_confirm()
    validate_receipt(pc, inspect_receipt(pc, po.picking_ids[0], delivered=5, accepted=5, ref='PG-BU-01'))
    assert sr_wait.state == 'checked'
    sr_wait.with_user(keeper).action_issue_full()
    complete_handover(pc, sr_wait)
    assert sr_wait.state == 'done' and sr_wait.line_ids.qty_actual == 5
    print(f'  [4] Nhánh chờ nhập bù {sr_wait.name}: tự sinh {pr_replenish.name} -> nhập 5 -> xuất đủ 5')

    # --- Nhánh 4: Thiếu hàng -> Hủy ---
    sr_cancel = env['homestay.stock.request'].with_user(housekeeping).with_company(company).create({
        'warehouse_id': warehouse.id,
        'issue_type': 'minibar',
        'source_location_id': warehouse.lot_stock_id.id,
        'dest_location_id': minibar.id,
        'line_ids': [Command.create({'product_id': item.id, 'qty_requested': 3})],
    })
    sr_cancel.action_submit()
    sr_cancel.with_user(keeper).action_check_availability()
    sr_cancel.cancel_reason = 'Hết nhu cầu sử dụng trong ca'
    sr_cancel.action_cancel()
    assert sr_cancel.state == 'cancelled'
    print(f'  [5] Nhánh hủy {sr_cancel.name}: đã ghi lý do và hủy an toàn')


execute_process(_PC, 'QUY TRÌNH 04 — XUẤT KHO', run_04_xuat_kho)
