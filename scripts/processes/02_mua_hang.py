"""Quy trình 02: Mua hàng (YCMH -> Trả sửa giữ mã -> Thủ kho xác nhận -> Quản lý duyệt / từ chối -> RFQ -> PO)."""
from odoo import Command, fields
from odoo.exceptions import AccessError, UserError


def run_02_mua_hang(pc):
    env = pc['env']
    company = pc['company']
    housekeeping = pc['users']['housekeeping']
    keeper = pc['users']['keeper']
    manager = pc['users']['manager']

    # --- Nhánh chính: PR -> trả sửa -> gửi lại -> duyệt -> RFQ -> PO ---
    pr = env['homestay.purchase.request'].with_user(housekeeping).with_company(company).create({
        'warehouse_id': pc['warehouse'].id,
        'reason': '[PROC] Đề xuất mua nước suối',
        'needed_date': fields.Date.today(),
        'line_ids': [Command.create({
            'product_id': pc['water'].id,
            'qty_requested': 10,
            'vendor_id': pc['supplier'].id,
            'estimated_unit_price': 5000,
        })],
    })
    pr_code = pr.name
    pr.action_submit_warehouse()
    assert pr.state == 'warehouse_check'
    print(f'  [1] Buồng phòng gửi yêu cầu mua {pr_code} (SL 10)')

    # Guardrail RBAC: người lập không được tự xác nhận kho
    try:
        pr.with_user(housekeeping).action_warehouse_confirm()
    except AccessError:
        print('  [GUARD] Chặn người lập tự xác nhận kiểm tra kho (đúng RBAC)')
    else:
        raise AssertionError('Không chặn người lập tự xác nhận kho!')

    # Thủ kho trả sửa, giữ nguyên mã PR
    pr.with_user(keeper).review_reason = 'Điều chỉnh SL theo định mức tuần'
    pr.with_user(keeper).action_return_for_correction()
    assert pr.state == 'correction' and pr.name == pr_code
    print(f'  [2] Thủ kho trả sửa, giữ nguyên mã {pr_code}')

    pr.line_ids.qty_requested = 12
    pr.action_submit_warehouse()
    pr.with_user(keeper).action_warehouse_confirm()
    assert pr.state == 'to_approve'
    print('  [3] Buồng phòng sửa SL=12, gửi lại -> Thủ kho chuyển chờ Quản lý duyệt')

    # Guardrail RBAC: thủ kho không được duyệt thay quản lý
    try:
        pr.with_user(keeper).action_approve()
    except AccessError:
        print('  [GUARD] Chặn Thủ kho duyệt PR thay Quản lý (đúng RBAC)')
    else:
        raise AssertionError('Không chặn Thủ kho duyệt PR!')

    pr.with_user(manager).action_approve()
    assert pr.state == 'approved'
    pr.with_user(manager).action_create_po()
    pr_sudo = pr.sudo()
    assert pr_sudo.state == 'po_created' and len(pr_sudo.purchase_order_ids) == 1
    po = pr_sudo.purchase_order_ids[0].with_user(manager)
    assert po.origin == pr_code and po.state == 'draft'
    print(f'  [4] Quản lý duyệt & tạo RFQ {po.name} từ {pr_code}')

    # Không cho tạo RFQ trùng
    try:
        pr.with_user(manager).action_create_po()
    except UserError:
        print('  [GUARD] Chặn lập RFQ trùng từ cùng một PR')
    else:
        raise AssertionError('Không chặn lập RFQ trùng!')

    po.button_confirm()
    assert po.state == 'purchase' and len(po.picking_ids) == 1
    print(f'  [5] Xác nhận PO {po.name} -> tự sinh phiếu nhập {po.picking_ids[0].name}')

    # --- Nhánh từ chối PR ---
    pr_rej = env['homestay.purchase.request'].with_user(housekeeping).with_company(company).create({
        'warehouse_id': pc['warehouse'].id,
        'reason': '[PROC] Đề xuất vượt ngân sách',
        'needed_date': fields.Date.today(),
        'line_ids': [Command.create({
            'product_id': pc['water'].id,
            'qty_requested': 100,
            'vendor_id': pc['supplier'].id,
            'estimated_unit_price': 5000,
        })],
    })
    pr_rej.action_submit_warehouse()
    pr_rej.with_user(keeper).action_warehouse_confirm()
    pr_rej.with_user(manager).reject_reason = 'Vượt ngân sách tháng'
    pr_rej.with_user(manager).action_reject()
    try:
        pr_rej.with_user(manager).action_create_po()
    except UserError:
        print(f'  [GUARD] PR {pr_rej.name} bị từ chối -> chặn lập RFQ')
    else:
        raise AssertionError('Không chặn lập RFQ từ PR đã từ chối!')


execute_process(_PC, 'QUY TRÌNH 02 — MUA HÀNG', run_02_mua_hang)
