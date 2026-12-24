"""Quy trình 06: Kiểm kê kho (3.6) — hai người đếm độc lập, chốt tồn, giải trình chênh lệch, duyệt và áp dụng điều chỉnh."""
from uuid import uuid4

from odoo import Command, fields
from odoo.exceptions import UserError


def run_06_kiem_ke(pc):
    env, company = pc['env'], pc['company']
    manager, keeper = pc['users']['manager'], pc['users']['keeper']
    counter_group = env.ref('homestay_inventory_ops.group_inventory_counter')
    counters = []
    for idx in range(2):
        login = f'proc.count{idx + 1}.{uuid4().hex[:6]}@example.invalid'
        counters.append(env['res.users'].sudo().with_context(no_reset_password=True).create({
            'name': f'[PROC] Kiểm đếm {idx + 1}', 'login': login, 'email': login,
            'company_id': company.id, 'company_ids': [Command.set([company.id])],
            'groups_id': [Command.set([env.ref('base.group_user').id, counter_group.id])],
        }))

    product = pc['water']
    loc = pc['warehouse'].lot_stock_id
    qty = product.with_company(company).with_context(location=loc.id).qty_available
    print(f'  [1] Phạm vi kiểm kê: {product.display_name} tại {loc.display_name} | tồn hiện tại {qty:g}')

    # Kiểm kê cần một mặt hàng có tồn dương: bổ sung tồn nền khi kho đang trống (rollback cùng kịch bản).
    baseline = max(qty, 0.0)
    if baseline <= 0:
        baseline = 20.0
        quant = env['stock.quant'].with_user(manager).with_company(company).with_context(
            inventory_mode=True
        ).create({'product_id': product.id, 'location_id': loc.id, 'inventory_quantity': baseline})
        quant.action_apply_inventory()
        print(f'  [1a] Kho đang trống -> đặt tồn nền {baseline:g} để kiểm đếm (Quản lý, rollback cùng kịch bản)')

    session = env['homestay.inventory.count'].with_user(manager).with_company(company).create({
        'warehouse_id': pc['warehouse'].id,
        'location_id': loc.id,
        'planned_at': fields.Datetime.now(),
        'counter_a_id': counters[0].id,
        'counter_b_id': counters[1].id,
        'line_ids': [Command.create({'product_id': product.id})],
    })
    session.action_publish_plan()
    print(f'  [2] Quản lý gửi kế hoạch {session.name} cho {session.counter_a_id.name} và {session.counter_b_id.name}')

    try:
        session.with_user(keeper).action_apply()
    except Exception as exc:
        print(f'  [GUARD] Chặn áp dụng khi chưa chốt tồn và đếm ({type(exc).__name__})')
    else:
        raise AssertionError('Không chặn áp dụng điều chỉnh trước khi kiểm đếm!')

    session.with_user(keeper).action_start_count()
    cutoff_qty = session.line_ids.cutoff_qty
    print(f'  [3] Thủ kho chốt tồn {cutoff_qty:g} lúc {session.cutoff_at} | trạng thái = {session.state}')


    counted_qty = cutoff_qty - 2 if cutoff_qty >= 2 else cutoff_qty + 2
    print(f'  [3a] Phát hiện lệch: đếm thực tế {counted_qty:g} (tồn sổ sách {cutoff_qty:g})')
    for who in counters:
        mine = session.sudo().entry_ids.filtered(
            lambda entry: entry.counter_id == who and entry.round_no == session.round_no
        )
        mine.with_user(who).write({'quantity': counted_qty, 'entered': True})
        session.with_user(who).action_submit_count()
    print(f'  [4] Hai người đếm độc lập cùng thống nhất số đếm = {session.line_ids.agreed_qty:g} '
          f'| chênh lệch = {session.line_ids.difference:g} | trạng thái = {session.state}')

    try:
        session.with_user(keeper).action_submit_report()
    except UserError:
        print('  [GUARD] Chặn lập báo cáo khi dòng chênh lệch chưa được giải trình (đúng BPMN)')
    else:
        raise AssertionError('Không chặn lập báo cáo thiếu giải trình!')

    session.line_ids.with_user(keeper).write({'explanation': '[PROC] Hao hụt trong quá trình bốc xếp'})
    session.with_user(keeper).action_submit_report()
    print(f'  [5] Thủ kho lập báo cáo kiểm kê (có giải trình) | trạng thái = {session.state}')

    report = env['ir.actions.report']._render_qweb_pdf(
        'homestay_inventory_ops.action_report_homestay_inventory_count', session.ids
    )[0]
    print(f'  [6] In biên bản kiểm kê PDF: {len(report):,} byte')

    try:
        session.with_user(keeper).action_approve()
    except Exception as exc:
        print(f'  [GUARD] Chặn Thủ kho tự duyệt điều chỉnh ({type(exc).__name__})')
    else:
        raise AssertionError('Không chặn Thủ kho tự duyệt điều chỉnh!')

    session.with_user(manager).action_approve()
    session.with_user(manager).action_apply()
    final_qty = product.with_company(company).with_context(location=loc.id).qty_available
    assert final_qty == counted_qty, f'Tồn sau áp dụng phải bằng số đếm: {final_qty:g} != {counted_qty:g}'
    print(f'  [7] Quản lý duyệt, áp dụng điều chỉnh | tồn {cutoff_qty:g} -> {final_qty:g} | trạng thái = {session.state}')
    print(f'  [8] Bảng đếm riêng giữ nguyên {len(session.entry_ids)} lượt ghi của 2 người đếm (không bị gộp)')
    assert len(session.entry_ids) == 2 and all(e.submitted_at for e in session.entry_ids)


execute_process(_PC, 'QUY TRÌNH 06 — KIỂM KÊ KHO', run_06_kiem_ke)
