"""Quy trình 06: Kiểm kê kho (3.6) liên kết Kế toán — 2 người đếm mù, chốt giá vốn, SoD, bút toán điều chỉnh VAS."""
from odoo import Command, fields
from odoo.exceptions import AccessError, UserError


def run_06_kiem_ke(pc):
    env, company = pc['env'], pc['company']
    manager, keeper = pc['users']['manager'], pc['users']['keeper']
    accountant = pc['users']['accountant']
    counter_group = env.ref('homestay_inventory_ops.group_inventory_counter')

    # Ưu tiên dùng 2 tài khoản vận hành demo đã được cấp quyền group_inventory_counter
    demo_counters = [pc['users']['reception'], pc['users']['housekeeping']]
    for user in demo_counters:
        assert counter_group in user.groups_id, (
            f'Tài khoản demo {user.login} chưa có nhóm group_inventory_counter!'
        )
    first, second = demo_counters
    print(f'  [0] Hai người đếm demo hợp lệ: {first.name} ({first.login}) & {second.name} ({second.login})')

    product = pc['water']
    loc = pc['warehouse'].lot_stock_id
    qty = product.with_company(company).with_context(location=loc.id).qty_available
    print(f'  [1] Phạm vi kiểm kê: {product.display_name} tại {loc.complete_name} | tồn={qty:g} | giá vốn={product.with_company(company).standard_price:,.0f} ₫')

    baseline = max(qty, 0.0)
    if baseline < 5:
        baseline = 20.0
        quant = env['stock.quant'].with_user(manager).with_company(company).with_context(
            inventory_mode=True
        ).create({'product_id': product.id, 'location_id': loc.id, 'inventory_quantity': baseline})
        quant.action_apply_inventory()
        print(f'  [1a] Đặt tồn nền {baseline:g} để kiểm đếm (rollback cùng kịch bản)')

    session = env['homestay.inventory.count'].with_user(manager).with_company(company).create({
        'warehouse_id': pc['warehouse'].id,
        'location_id': loc.id,
        'planned_at': fields.Datetime.now(),
        'counter_a_id': first.id,
        'counter_b_id': second.id,
        'line_ids': [Command.create({'product_id': product.id})],
    })
    session.action_publish_plan()
    print(f'  [2] Quản lý gửi kế hoạch {session.name} cho {first.name} và {second.name}')

    try:
        session.with_user(keeper).action_apply()
    except Exception as exc:
        print(f'  [GUARD] Chặn áp dụng khi chưa chốt tồn và đếm ({type(exc).__name__})')
    else:
        raise AssertionError('Không chặn áp dụng điều chỉnh trước khi kiểm đếm!')

    session.with_user(keeper).action_start_count()
    cutoff_qty = session.line_ids.cutoff_qty
    cutoff_cost = session.line_ids.unit_cost
    print(f'  [3] Thủ kho chốt tồn={cutoff_qty:g}, giá vốn={cutoff_cost:,.0f} ₫ | state={session.state}')

    # Blind count: Kế toán không được thấy phiên khi đang counting
    hidden = env['homestay.inventory.count'].with_user(accountant).search([('id', '=', session.id)])
    assert not hidden, 'Kế toán không được xem phiên kiểm kho khi đang đếm mù (counting)!'
    print('  [GUARD] Kế toán bị ẩn phiên kiểm kho trong lúc đang đếm mù (Blind Count)')

    # Chốt chặn khóa tồn trả thông báo tiếng Việt rõ ràng
    quant = session.line_ids._get_quant()
    try:
        with env.cr.savepoint():
            quant.with_user(keeper).with_context(inventory_mode=True).inventory_quantity = cutoff_qty
            quant.with_user(keeper).action_apply_inventory()
    except UserError as exc:
        msg = str(exc)
        assert session.name in msg and loc.complete_name in msg, f'Thông báo khóa tồn thiếu thông tin: {msg}'
        print(f'  [GUARD] Chặn sửa tồn khi đang counting (thông báo rõ mã phiên {session.name} & vị trí {loc.complete_name})')
    else:
        raise AssertionError('Không chặn chỉnh sửa tồn kho tay khi đang counting!')

    # Lượt 1: lệch nhau -> tự mở lượt 2 -> thống nhất thiếu 2
    counted_qty = cutoff_qty - 2 if cutoff_qty >= 2 else cutoff_qty + 2
    for who, val in ((first, counted_qty), (second, counted_qty + 1)):
        mine = session.sudo().entry_ids.filtered(
            lambda entry: entry.counter_id == who and entry.round_no == session.round_no
        )
        mine.with_user(who).write({'quantity': val, 'entered': True})
        session.with_user(who).action_submit_count()
    assert session.round_no == 2 and session.state == 'counting', 'Lệch lượt 1 phải mở lượt 2!'
    print('  [4a] Lượt 1 hai người đếm lệch nhau -> tự động mở lượt 2')

    for who in demo_counters:
        mine = session.sudo().entry_ids.filtered(
            lambda entry: entry.counter_id == who and entry.round_no == session.round_no
        )
        mine.with_user(who).write({'quantity': counted_qty, 'entered': True})
        session.with_user(who).action_submit_count()
    assert session.state == 'reconcile'
    expected_diff_val = (counted_qty - cutoff_qty) * cutoff_cost
    assert session.line_ids.difference_value == expected_diff_val
    print(
        f'  [4b] Lượt 2 thống nhất = {session.line_ids.agreed_qty:g} | chênh lệch = {session.line_ids.difference:g} '
        f'| giá trị = {session.line_ids.difference_value:,.0f} ₫ | state={session.state}'
    )

    try:
        session.with_user(keeper).action_submit_report()
    except UserError:
        print('  [GUARD] Chặn lập báo cáo khi dòng chênh lệch chưa có giải trình')
    else:
        raise AssertionError('Không chặn lập báo cáo thiếu giải trình!')

    session.line_ids.with_user(keeper).write({'explanation': '[PROC] Hao hụt trong quá trình bốc xếp'})
    session.with_user(keeper).action_submit_report()
    print(f'  [5] Thủ kho lập báo cáo (có giải trình) | state={session.state}')

    # Kiểm tra quyền đọc Kế toán từ reconcile trở đi & chốt chặn SoD
    acct_session = env['homestay.inventory.count'].with_user(accountant).with_company(company).browse(session.id)
    assert acct_session.net_difference_value == expected_diff_val
    print(f'  [5a] Kế toán đọc được phiên & chênh lệch ròng = {acct_session.net_difference_value:,.0f} ₫')
    for label, fn in (
        ('sửa phiên kiểm kho', lambda: acct_session.write({'approval_note': 'test'})),
        ('duyệt điều chỉnh', lambda: acct_session.action_approve()),
        ('áp dụng tồn kho', lambda: acct_session.action_apply()),
        ('Thủ kho tự duyệt', lambda: session.with_user(keeper).action_approve()),
    ):
        try:
            with env.cr.savepoint():
                fn()
        except AccessError:
            print(f'  [GUARD] Chặn {label} (AccessError)')
        else:
            raise AssertionError(f'Không chặn {label}!')

    # SoD: người kiểm đếm tự duyệt ngay cả khi có thêm nhóm Quản lý
    manager_group = env.ref('homestay_booking.group_homestay_manager')
    with env.cr.savepoint():
        first.sudo().write({'groups_id': [Command.link(manager_group.id)]})
        try:
            session.with_user(first).action_approve()
        except AccessError:
            print('  [GUARD] Chặn người kiểm đếm tự duyệt phiên của chính mình (SoD)')
        else:
            raise AssertionError('Không chặn người kiểm đếm tự duyệt phiên của mình!')

    report = env['ir.actions.report']._render_qweb_pdf(
        'homestay_inventory_ops.action_report_homestay_inventory_count', session.ids
    )[0]
    print(f'  [6] In biên bản kiểm kê PDF (có cột đơn giá vốn & giá trị chênh lệch): {len(report):,} byte')

    session.with_user(manager).action_approve()
    session.with_user(manager).action_apply()
    final_qty = product.with_company(company).with_context(location=loc.id).qty_available
    assert final_qty == counted_qty, f'Tồn sau áp dụng phải bằng số đếm: {final_qty:g} != {counted_qty:g}'
    assert acct_session.move_count == 1
    print(f'  [7] Quản lý duyệt & áp dụng | tồn {cutoff_qty:g} -> {final_qty:g} | dịch chuyển kho={acct_session.move_count}')

    # Liên kết Kế toán: tạo bút toán nháp VAS (632/156 vì manual_periodic)
    if acct_session.can_create_adjustment_entry:
        action = acct_session.action_create_adjustment_journal_entry()
        move = env['account.move'].with_user(accountant).with_company(company).browse(action['res_id'])
        assert move.state == 'draft', 'Bút toán điều chỉnh kiểm kê phải ở trạng thái draft!'
        assert move.homestay_inventory_count_id == session
        expected_abs = abs(expected_diff_val)
        assert sum(move.line_ids.mapped('debit')) == expected_abs
        assert sum(move.line_ids.mapped('credit')) == expected_abs
        print(
            f'  [8] Kế toán tạo bút toán điều chỉnh nháp {move.display_name or "DRAFT"} '
            f'(state={move.state}, Nợ={sum(move.line_ids.mapped("debit")):,.0f}, Có={sum(move.line_ids.mapped("credit")):,.0f})'
        )
        codes = set(move.line_ids.account_id.mapped('code'))
        print(f'      Tài khoản VAS: {sorted(codes)}')
        try:
            with env.cr.savepoint():
                acct_session.action_create_adjustment_journal_entry()
        except UserError:
            print('  [GUARD] Chặn tạo trùng bút toán điều chỉnh kiểm kê')
        else:
            raise AssertionError('Không chặn tạo trùng bút toán điều chỉnh!')
        move.action_post()
        assert move.state == 'posted'
        print(f'  [9] Kế toán tự xác nhận bút toán -> {move.name} (state={move.state})')

    acct_session.action_accountant_mark_reviewed()
    assert acct_session.accountant_review_state == 'reviewed'
    print(f'  [10] Kế toán xác nhận đã đối chiếu ({acct_session.accountant_reviewed_by_id.name}) | review={acct_session.accountant_review_state}')
    assert len(session.entry_ids) == 4 and all(e.submitted_at for e in session.entry_ids)


execute_process(_PC, 'QUY TRÌNH 06 — KIỂM KÊ KHO ↔ KẾ TOÁN', run_06_kiem_ke)
