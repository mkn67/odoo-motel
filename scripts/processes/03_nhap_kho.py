"""Quy trình 03: Nhập kho (Kiểm hàng bắt buộc -> Từ chối lô lỗi -> Nhận một phần + Backorder -> Hoàn tất PO)."""
from odoo.exceptions import UserError


def run_03_nhap_kho(pc):
    company = pc['company']
    manager = pc['users']['manager']
    keeper = pc['users']['keeper']
    water = pc['water']
    stock_loc = pc['warehouse'].lot_stock_id

    before = water.with_company(company).with_context(location=stock_loc.id).qty_available

    pr = create_approved_pr(pc, product=water, qty=10, price=5000)
    pr.with_user(manager).action_create_po()
    po = pr.sudo().purchase_order_ids[0].with_user(manager)
    po.button_confirm()
    picking = po.picking_ids[0].with_user(keeper)
    print(f'  [1] Tạo PO {po.name} (10 đơn vị), phiếu nhập {picking.name} | tồn đầu: {before:g}')

    # Guardrail: chặn xác thực khi chưa có biên bản kiểm hàng
    try:
        picking.button_validate()
    except UserError:
        print('  [GUARD] Chặn Validate phiếu nhập khi chưa lập biên bản kiểm hàng')
    else:
        raise AssertionError('Không chặn Validate khi chưa kiểm hàng!')

    # Đợt 1: giao 4, đạt 0 -> rejected, tồn kho giữ nguyên
    inspect_receipt(pc, picking, delivered=4, accepted=0, ref='PG-LOI-01', note='Bao bì rách toàn bộ')
    assert picking.homestay_inspection_result == 'rejected'
    try:
        picking.button_validate()
    except UserError:
        print('  [GUARD] Lô kiểm tra 0 đạt -> chặn nhập kho, tồn không đổi')
    else:
        raise AssertionError('Không chặn Validate khi SL đạt = 0!')

    water.invalidate_recordset()
    mid0 = water.with_company(company).with_context(location=stock_loc.id).qty_available
    assert abs(mid0 - before) < 0.0001

    # Đợt 2: giao 5, đạt 4 -> tạo Backorder cho 6 còn lại
    inspect_receipt(pc, picking, delivered=5, accepted=4, ref='PG-DOT-02', note='1 chai móp, giữ lại 4 đạt')
    validate_receipt(pc, picking)
    water.invalidate_recordset()
    mid4 = water.with_company(company).with_context(location=stock_loc.id).qty_available
    assert abs(mid4 - before - 4) < 0.0001
    print(f'  [2] Đợt 2 nhận đạt 4 -> tồn kho tăng +4 ({before:g} -> {mid4:g})')

    backorder = po.picking_ids.filtered(lambda p: p.backorder_id == picking)
    assert len(backorder) == 1 and backorder.purchase_id == po and not backorder.homestay_inspection_result
    print(f'  [3] Tự sinh Backorder {backorder.name} gắn cùng PO {po.name}')

    # Đợt 3: nhận đủ 6 còn lại trên Backorder
    inspect_receipt(pc, backorder, delivered=6, accepted=6, ref='PG-BO-03', note='Giao bù đủ 6 đạt chuẩn')
    validate_receipt(pc, backorder)
    water.invalidate_recordset()
    final_qty = water.with_company(company).with_context(location=stock_loc.id).qty_available
    assert abs(final_qty - before - 10) < 0.0001
    print(f'  [4] Hoàn tất Backorder +6 -> tồn cuối tăng đủ +10 ({before:g} -> {final_qty:g})')


execute_process(_PC, 'QUY TRÌNH 03 — NHẬP KHO', run_03_nhap_kho)
