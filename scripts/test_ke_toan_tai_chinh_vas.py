"""Kiểm thử toàn diện luồng Kế toán & Tài chính chuẩn VAS (MotelHub / Pentabug).

Chạy độc lập qua `odoo shell` (MẶC ĐỊNH ROLLBACK-ONLY — 0 bản ghi tồn dư):

    cat scripts/test_ke_toan_tai_chinh_vas.py | \\
      docker exec -i odoo-motel-web-1 /entrypoint.sh odoo shell -d neondb --no-http

5 khối kiểm thử:
  1. Cấu hình nền VAS (Sổ Tiền mặt/Ngân hàng, TK trung gian, Bank Suspense, Thuế 1331).
  2. FI-AR Tiền mặt + Bảng kê chốt ca (`homestay.cash.handover`) + Chênh lệch quỹ & dọn phòng 4/4.
  3. FI-AR Chuyển khoản ngân hàng (`BNK1`) + Đối soát sao kê (`homestay.reconciliation.wizard`).
  4. FI-AP 3-Way Matching + Thuế GTGT đầu vào (`1331`) + Quản lý từ chối/duyệt chi SoD + Đối soát NH.
  5. Kiểm kê đếm mù 2 người ↔ Bút toán điều chỉnh nháp VAS (`632`/`156`) + Ma trận chặn RBAC/SoD.
"""
from datetime import datetime, timedelta
from unittest.mock import patch
from uuid import uuid4

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError, ValidationError


def _print_vas_entry(title, move):
    """In định khoản VAS của một account.move và kiểm tra cân bằng Nợ = Có."""
    move = move.sudo()
    move.invalidate_recordset(['line_ids', 'state', 'payment_state'])
    lines = move.line_ids.filtered(lambda l: l.display_type not in ('line_section', 'line_note'))
    debit_total = sum(lines.mapped('debit'))
    credit_total = sum(lines.mapped('credit'))
    assert move.currency_id.compare_amounts(debit_total, credit_total) == 0, (
        f'Bút toán {move.display_name} MẤT CÂN BẰNG: Nợ={debit_total:,.0f} != Có={credit_total:,.0f}'
    )
    print(f'    [VAS] {title} | {move.name or move.display_name} (state={move.state}) | Nợ={debit_total:,.0f} = Có={credit_total:,.0f}')
    for l in lines:
        side = 'Nợ' if l.debit > 0 else 'Có'
        amt = l.debit if l.debit > 0 else l.credit
        if amt:
            print(f'          - {side} TK {l.account_id.code} ({l.account_id.name}): {amt:,.0f} ₫')
    return {l.account_id.code for l in lines if l.debit > 0}, {l.account_id.code for l in lines if l.credit > 0}


def _expect_error(label, exc_types, fn, env):
    try:
        with env.cr.savepoint():
            fn()
    except exc_types as exc:
        print(f'    [GUARD PASS] {label} -> {type(exc).__name__}')
        return True
    raise AssertionError(f'CHỐT CHẶN THẤT BẠI (không bị chặn): {label}')


def _setup_ctx(env):
    company = env['res.company'].sudo().search(
        [('name', 'ilike', 'Pentabug'), ('currency_id.name', '=', 'VND')],
        limit=1,
    )
    if not company:
        raise ValueError('Không tìm thấy công ty Pentabug (VND).')
    env = env(context=dict(
        env.context,
        allowed_company_ids=[company.id],
        tracking_disable=True,
        mail_notrack=True,
        mail_create_nosubscribe=True,
    ))
    company = env['res.company'].browse(company.id)

    def _user(key, group_xmlid):
        u = env['res.users'].sudo().search([('login', '=', f'demo.{key}@hoaphuong.invalid')], limit=1)
        if not u:
            u = env.ref(f'pentabug_demo_roles.user_{key}', raise_if_not_found=False)
        if u and u.active and company in u.company_ids:
            return u
        raise ValueError(f'Không tìm thấy tài khoản demo hoạt động cho vai trò {key}.')

    users = {
        'manager': _user('quanly', 'homestay_booking.group_homestay_manager'),
        'reception': _user('letan', 'homestay_booking.group_homestay_reception'),
        'housekeeping': _user('buongphong', 'homestay_booking.group_homestay_housekeeping'),
        'keeper': _user('thukho', 'homestay_booking.group_homestay_warehouse_keeper'),
        'accountant': _user('ketoan', 'homestay_booking.group_homestay_accountant'),
        'maintenance': _user('kythuat', 'homestay_booking.group_homestay_maintenance'),
    }
    warehouse = env['stock.warehouse'].sudo().search([('company_id', '=', company.id)], limit=1)
    cash_journal = env['account.journal'].sudo().search(
        [('company_id', '=', company.id), ('type', '=', 'cash')], order='id asc', limit=1,
    )
    bank_journal = env['account.journal'].sudo().search(
        [('company_id', '=', company.id), ('type', '=', 'bank')], order='id asc', limit=1,
    )
    supplier = env['res.partner'].sudo().search(
        [('supplier_rank', '>', 0), '|', ('company_id', '=', False), ('company_id', '=', company.id)],
        order='id asc', limit=1,
    ) or env['res.partner'].sudo().with_company(company).create({
        'name': '[VAS-TEST] Nhà cung cấp mẫu', 'supplier_rank': 1, 'company_id': company.id,
    })
    customer = env['res.partner'].sudo().search(
        ['|', ('company_id', '=', False), ('company_id', '=', company.id), ('is_company', '=', False)],
        order='id asc', limit=1,
    ) or env['res.partner'].sudo().with_company(company).create({
        'name': '[VAS-TEST] Khách hàng mẫu', 'phone': '0900000099', 'company_id': company.id,
    })
    purchase_tax_10 = env['account.tax'].sudo().search([
        ('company_id', '=', company.id),
        ('type_tax_use', '=', 'purchase'),
        ('amount', '=', 10.0),
        ('active', '=', True),
    ], order='id asc', limit=1)
    product = env['product.product'].sudo().search([
        ('active', '=', True),
        ('purchase_ok', '=', True),
        ('is_storable', '=', True),
        ('standard_price', '>', 0),
        '|', ('company_id', '=', False), ('company_id', '=', company.id),
    ], order='id asc', limit=1) or env['product.product'].sudo().search([
        ('active', '=', True),
        ('purchase_ok', '=', True),
        ('is_storable', '=', True),
        '|', ('company_id', '=', False), ('company_id', '=', company.id),
    ], order='id asc', limit=1)
    return {
        'env': env, 'company': company, 'users': users,
        'warehouse': warehouse, 'cash_journal': cash_journal, 'bank_journal': bank_journal,
        'supplier': supplier, 'customer': customer,
        'purchase_tax_10': purchase_tax_10, 'product': product,
    }


def _make_room(ctx):
    env, company, manager = ctx['env'], ctx['company'], ctx['users']['manager']
    return env['homestay.room'].with_user(manager).with_company(company).create({
        'code': 'PV' + uuid4().hex[:5].upper(),
        'name': f'[VAS] Phòng test {uuid4().hex[:4]}',
        'room_type': 'single', 'floor': 1, 'capacity': 2,
        'price_per_hour': 120000, 'price_per_night': 350000, 'price_per_day': 500000,
        'company_id': company.id,
    })


def _finish_housekeeping_4_4(ctx, booking):
    hk = booking.housekeeping_ids.with_user(ctx['users']['housekeeping'])
    hk.action_start()
    _expect_error(
        'Chặn hoàn thành dọn phòng khi thiếu 4/4 checklist',
        UserError, lambda: hk.action_done(), ctx['env'],
    )
    hk.write({
        'checklist_bed': True, 'checklist_bathroom': True,
        'checklist_amenities': True, 'checklist_equipment': True,
    })
    hk.action_done()
    assert hk.state == 'done'


def _checkout_booking(ctx, guest_label):
    env, company, reception = ctx['env'], ctx['company'], ctx['users']['reception']
    room = _make_room(ctx)
    now = datetime.utcnow().replace(microsecond=0)
    booking = env['homestay.booking'].with_user(reception).with_company(company).create({
        'guest_name': guest_label,
        'partner_id': ctx['customer'].id,
        'company_id': company.id,
        'room_id': room.id,
        'pricing_type': 'overnight',
        'guest_id_card': '009876543210',
        'id_card_verified': True,
        'planned_checkin_datetime': now + timedelta(hours=1),
        'planned_checkout_datetime': now + timedelta(hours=25),
    })
    booking.action_confirm()
    with patch.object(fields.Datetime, 'now', return_value=now + timedelta(hours=1)):
        booking.action_checkin()
    booking.service_line_ids = [(0, 0, {'name': '[VAS] Phụ thu dịch vụ', 'quantity': 1, 'unit_price': 50000})]
    with patch.object(fields.Datetime, 'now', return_value=now + timedelta(hours=10)):
        booking.action_checkout()
    inv = booking.invoice_ids.filtered(lambda m: m.move_type == 'out_invoice')
    assert len(inv) == 1 and inv.state == 'draft', 'Check-out phải tạo Draft Customer Invoice (state=draft)!'
    return booking, inv


def test_block_1_config(ctx):
    cash, bank, tax10, product = ctx['cash_journal'], ctx['bank_journal'], ctx['purchase_tax_10'], ctx['product']
    assert cash and bank, 'Thiếu sổ Tiền mặt (cash) hoặc Ngân hàng (bank)!'
    for j in (cash, bank):
        assert j.default_account_id, f'Sổ {j.name} thiếu Default Account!'
        assert j.suspense_account_id, f'Sổ {j.name} thiếu Bank Suspense Account!'
        in_acc = j.inbound_payment_method_line_ids.mapped('payment_account_id')
        out_acc = j.outbound_payment_method_line_ids.mapped('payment_account_id')
        assert in_acc and out_acc, f'Sổ {j.name} thiếu tài khoản trung gian (Outstanding Receipts/Payments)!'
        print(
            f'  [OK] Sổ {j.code} ({j.type}): chính={j.default_account_id.code} | '
            f'suspense={j.suspense_account_id.code} | '
            f'in_out={in_acc.mapped("code")}/{out_acc.mapped("code")}'
        )
    assert tax10, 'Thiếu thuế GTGT đầu vào 10% (purchase) đang hoạt động!'
    tax_accs = tax10.invoice_repartition_line_ids.filtered(lambda l: l.repartition_type == 'tax').account_id.mapped('code')
    assert any(c.startswith('1331') or c.startswith('133') for c in tax_accs), (
        f'Thuế mua 10% phải trỏ TK 133/1331, hiện tại: {tax_accs}'
    )
    print(f'  [OK] Thuế GTGT đầu vào 10%: {tax10.name} -> TK {tax_accs}')
    assert product, 'Thiếu sản phẩm vật tư mua vào đang hoạt động!'
    print(f'  [OK] Sản phẩm vật tư kiểm thử: {product.display_name} (giá vốn={product.standard_price:,.0f} ₫)')


def test_block_2_fi_ar_cash(ctx):
    env, company = ctx['env'], ctx['company']
    reception, accountant = ctx['users']['reception'], ctx['users']['accountant']
    booking, inv = _checkout_booking(ctx, '[VAS] Khách FI-AR Tiền mặt')
    print(f'  [AR-1] Check-out tạo hóa đơn nháp: {inv.amount_total:,.0f} ₫ (state=draft)')

    inv.with_user(reception).action_post()
    dr, cr = _print_vas_entry('FI-AR Ghi nhận doanh thu (Confirm)', inv)
    assert any(c.startswith('131') for c in dr), f'Kỳ vọng Nợ 131*, thực tế: {dr}'
    assert any(c.startswith('511') for c in cr), f'Kỳ vọng Có 511*, thực tế: {cr}'

    wiz = env['account.payment.register'].with_user(reception).with_context(
        active_model='account.move', active_ids=inv.ids,
    ).create({'journal_id': ctx['cash_journal'].id, 'amount': inv.amount_residual})
    payment = wiz._create_payments()
    inv.invalidate_recordset(['payment_state'])
    assert inv.payment_state == 'in_payment'
    p_dr, p_cr = _print_vas_entry('FI-AR Thu tiền mặt (in_payment)', payment.move_id)
    assert any(c.startswith('131') for c in p_cr), f'Kỳ vọng Có 131*, thực tế: {p_cr}'
    assert p_dr != {ctx['cash_journal'].default_account_id.code}, 'Thu tiền mặt chưa đi qua TK trung gian!'

    handover = env['homestay.cash.handover'].with_user(reception).with_company(company).create({
        'shift_name': 'morning', 'journal_id': ctx['cash_journal'].id,
    })
    handover.action_load_cash_payments()
    assert payment in handover.payment_ids, 'Bảng kê chốt ca chưa nạp khoản thu của chính Lễ tân!'
    expected = handover.expected_amount

    # Test nhánh chênh lệch quỹ: thiếu giải trình bị chặn -> trả lại -> nộp đúng
    handover.actual_amount = expected - 10000
    _expect_error(
        'Chặn nộp bảng kê lệch quỹ thiếu giải trình',
        UserError, lambda: handover.action_submit(), env,
    )
    handover.discrepancy_note = 'Thiếu 10.000đ đang đối chiếu lại'
    handover.action_submit()
    assert handover.state == 'submitted'
    _expect_error(
        'Chặn Lễ tân tự đối soát bảng kê chốt ca',
        AccessError, lambda: handover.with_user(reception).action_reconcile_handover(), env,
    )
    handover.with_user(accountant).action_return_to_draft()
    assert handover.state == 'draft'
    handover.with_user(reception).write({'actual_amount': expected, 'discrepancy_note': False})
    handover.with_user(reception).action_submit()
    handover.with_user(accountant).action_reconcile_handover()
    inv.invalidate_recordset(['payment_state'])
    assert handover.state == 'reconciled' and inv.payment_state == 'paid'
    st_move = payment.sudo().homestay_reconcile_statement_line_id.move_id
    s_dr, s_cr = _print_vas_entry('FI-AR Đối soát quỹ tiền mặt (paid)', st_move)
    assert ctx['cash_journal'].default_account_id.code in s_dr, f'Kỳ vọng Nợ {ctx["cash_journal"].default_account_id.code}, thực tế: {s_dr}'
    assert p_dr & s_cr, f'TK trung gian chưa khớp đối trừ: {p_dr} vs {s_cr}'

    _finish_housekeeping_4_4(ctx, booking)
    booking.with_user(reception).action_done()
    assert booking.state == 'done'
    print(f'  [AR-OK] Tiền mặt khép kín: {handover.name} reconciled -> inv paid -> booking done')


def test_block_3_fi_ar_bank(ctx):
    env = ctx['env']
    reception, accountant = ctx['users']['reception'], ctx['users']['accountant']
    booking, inv = _checkout_booking(ctx, '[VAS] Khách FI-AR Chuyển khoản')
    inv.with_user(reception).action_post()
    wiz = env['account.payment.register'].with_user(reception).with_context(
        active_model='account.move', active_ids=inv.ids,
    ).create({'journal_id': ctx['bank_journal'].id, 'amount': inv.amount_residual})
    payment = wiz._create_payments()
    inv.invalidate_recordset(['payment_state'])
    assert inv.payment_state == 'in_payment'
    p_dr, _ = _print_vas_entry('FI-AR Thu chuyển khoản BNK1 (in_payment)', payment.move_id)

    rec_wiz = env['homestay.reconciliation.wizard'].with_user(accountant).create({
        'payment_ids': [(6, 0, payment.ids)],
        'journal_id': ctx['bank_journal'].id,
        'statement_date': fields.Date.today(),
        'statement_ref': 'SK-VAS-AR-BNK',
    })
    _expect_error(
        'Chặn Lễ tân đối soát sao kê ngân hàng',
        AccessError, lambda: rec_wiz.with_user(reception).action_confirm_reconcile(), env,
    )
    rec_wiz.with_user(accountant).action_confirm_reconcile()
    inv.invalidate_recordset(['payment_state'])
    assert inv.payment_state == 'paid'
    st_move = payment.sudo().homestay_reconcile_statement_line_id.move_id
    s_dr, s_cr = _print_vas_entry('FI-AR Đối soát sao kê NH (paid)', st_move)
    assert ctx['bank_journal'].default_account_id.code in s_dr
    assert p_dr & s_cr
    _finish_housekeeping_4_4(ctx, booking)
    booking.with_user(reception).action_done()
    assert booking.state == 'done'
    print('  [AR-OK] Chuyển khoản NH khép kín: in_payment -> paid -> booking done')


def test_block_4_fi_ap(ctx):
    env, company = ctx['env'], ctx['company']
    manager, keeper, accountant = ctx['users']['manager'], ctx['users']['keeper'], ctx['users']['accountant']
    tax10, product, supplier = ctx['purchase_tax_10'], ctx['product'], ctx['supplier']
    # Đảm bảo sản phẩm test gắn thuế GTGT đầu vào 10% (TK 1331)
    product.sudo().with_company(company).write({'supplier_taxes_id': [Command.set([tax10.id])]})

    pr = env['homestay.purchase.request'].with_user(keeper).with_company(company).create({
        'warehouse_id': ctx['warehouse'].id,
        'needed_date': fields.Date.today(),
        'reason': '[VAS] Mua vật tư kiểm thử FI-AP',
        'line_ids': [Command.create({
            'product_id': product.id, 'qty_requested': 10,
            'vendor_id': supplier.id, 'estimated_unit_price': 5000,
        })],
    })
    pr.action_submit_for_approval()
    pr.with_user(manager).action_approve()
    pr.with_user(manager).action_create_po()
    po = pr.sudo().purchase_order_ids[0].with_user(manager)
    po.order_line.taxes_id = [Command.set([tax10.id])]
    po.button_confirm()

    picking = po.picking_ids[0].with_user(keeper)
    picking.write({'homestay_delivery_ref': 'PG-VAS-01', 'homestay_delivery_date': fields.Date.today()})
    for m in picking.move_ids:
        m.write({'homestay_delivered_qty': 10, 'homestay_accepted_qty': 10, 'homestay_inspection_note': 'Đạt'})
    picking.action_homestay_inspect()
    picking.with_context(skip_backorder=True, picking_ids_not_to_backorder=[picking.id]).button_validate()

    po.with_user(accountant).action_create_invoice()
    bill = po.invoice_ids.filtered(lambda m: m.move_type == 'in_invoice')[0].with_user(accountant)
    bill.write({'ref': 'HD-NCC-VAS-01', 'invoice_date': fields.Date.today()})

    # 3-Way Matching mismatch -> chặn Confirm
    bill.invoice_line_ids.price_unit = 4900
    bill.action_homestay_match_bill()
    assert bill.homestay_payment_stage == 'mismatch'
    _expect_error('Chặn Confirm Vendor Bill khi sai lệch 3 chiều', UserError, lambda: bill.action_post(), env)

    # Khớp giá -> Confirm -> kiểm tra bút toán VAS có TK 1331 và 331
    bill.invoice_line_ids.price_unit = 5000
    assert bill.homestay_payment_stage == 'to_match'
    bill.action_homestay_match_bill()
    assert bill.homestay_payment_stage == 'matched'
    bill.action_post()
    b_dr, b_cr = _print_vas_entry('FI-AP Ghi nhận Hóa đơn NCC (có GTGT 1331)', bill)
    assert any(c.startswith('133') for c in b_dr), f'Kỳ vọng Nợ 133* (GTGT đầu vào), thực tế: {b_dr}'
    assert any(c.startswith('331') for c in b_cr), f'Kỳ vọng Có 331* (Phải trả NCC), thực tế: {b_cr}'

    # Chặn Register Payment trước duyệt chi
    reg = env['account.payment.register'].with_user(accountant).with_context(
        active_model='account.move', active_ids=bill.ids,
    ).create({'journal_id': ctx['bank_journal'].id})
    _expect_error('Chặn Register Payment trước khi Quản lý duyệt chi', UserError, lambda: reg._create_payments(), env)

    # SoD: Kế toán gửi -> chặn tự duyệt -> Quản lý từ chối thiếu lý do bị chặn -> từ chối có lý do -> gửi lại -> duyệt
    bill.action_homestay_request_payment()
    assert bill.homestay_payment_stage == 'requested'
    _expect_error('Chặn Kế toán tự duyệt chi (SoD)', AccessError, lambda: bill.action_homestay_approve_payment(), env)
    _expect_error(
        'Chặn Quản lý từ chối thiếu lý do',
        UserError, lambda: bill.with_user(manager).action_homestay_reject_payment(), env,
    )
    bill.with_user(manager).write({'homestay_payment_note': 'Cần kiểm tra lại chứng từ gốc'})
    bill.with_user(manager).action_homestay_reject_payment()
    assert bill.homestay_payment_stage == 'rejected'
    bill.with_user(accountant).action_homestay_request_payment()
    bill.with_user(manager).action_homestay_approve_payment()
    assert bill.homestay_payment_stage == 'approved'
    _expect_error(
        'Chặn Quản lý tự Register Payment trên Vendor Bill',
        AccessError, lambda: bill.with_user(manager).action_register_payment(), env,
    )

    reg_ok = env['account.payment.register'].with_user(accountant).with_context(
        active_model='account.move', active_ids=bill.ids,
    ).create({'journal_id': ctx['bank_journal'].id})
    pay = reg_ok._create_payments()
    bill.invalidate_recordset(['payment_state', 'homestay_payment_stage'])
    assert bill.payment_state == 'in_payment' and bill.homestay_payment_stage == 'in_payment'
    p_dr, p_cr = _print_vas_entry('FI-AP Chi tiền NCC (in_payment)', pay.move_id)
    assert any(c.startswith('331') for c in p_dr), f'Kỳ vọng Nợ 331*, thực tế: {p_dr}'

    env['homestay.reconciliation.wizard'].with_user(accountant).create({
        'payment_ids': [(6, 0, pay.ids)],
        'journal_id': ctx['bank_journal'].id,
        'statement_date': fields.Date.today(),
        'statement_ref': 'SK-VAS-AP-BNK',
    }).action_confirm_reconcile()
    bill.invalidate_recordset(['payment_state', 'homestay_payment_stage'])
    assert bill.payment_state == 'paid' and bill.homestay_payment_stage == 'paid'
    st_move = pay.sudo().homestay_reconcile_statement_line_id.move_id
    s_dr, s_cr = _print_vas_entry('FI-AP Đối soát sao kê NH (paid)', st_move)
    assert ctx['bank_journal'].default_account_id.code in s_cr
    assert p_cr & s_dr
    print('  [AP-OK] FI-AP 3-Way Match + 1331 + SoD + Đối soát NH khép kín')


def test_block_5_inventory_vas_and_rbac(ctx):
    env, company = ctx['env'], ctx['company']
    manager, keeper, accountant = ctx['users']['manager'], ctx['users']['keeper'], ctx['users']['accountant']
    reception, housekeeping = ctx['users']['reception'], ctx['users']['housekeeping']
    product = ctx['product']
    loc = ctx['warehouse'].lot_stock_id
    qty = product.sudo().with_company(company).with_context(location=loc.id).qty_available
    if qty < 5:
        env['stock.quant'].with_user(keeper).with_company(company).with_context(inventory_mode=True).create({
            'product_id': product.id, 'location_id': loc.id, 'inventory_quantity': 20,
        }).action_apply_inventory()

    session = env['homestay.inventory.count'].with_user(manager).with_company(company).create({
        'warehouse_id': ctx['warehouse'].id, 'location_id': loc.id,
        'planned_at': fields.Datetime.now(),
        'counter_a_id': reception.id, 'counter_b_id': housekeeping.id,
        'line_ids': [Command.create({'product_id': product.id})],
    })
    session.action_publish_plan()
    session.with_user(keeper).action_start_count()
    cutoff = session.line_ids.cutoff_qty
    target = cutoff - 2
    for who in (reception, housekeeping):
        entry = session.sudo().entry_ids.filtered(lambda e: e.counter_id == who and e.round_no == 1)
        entry.with_user(who).write({'quantity': target, 'entered': True})
        session.with_user(who).action_submit_count()
    assert session.state == 'reconcile'
    session.line_ids.with_user(keeper).write({'explanation': '[VAS] Hao hụt kiểm kê mẫu'})
    session.with_user(keeper).action_submit_report()
    session.with_user(manager).action_approve()
    session.with_user(manager).action_apply()

    acct_sess = env['homestay.inventory.count'].with_user(accountant).with_company(company).browse(session.id)
    if acct_sess.can_create_adjustment_entry:
        act = acct_sess.action_create_adjustment_journal_entry()
        adj = env['account.move'].with_user(accountant).with_company(company).browse(act['res_id'])
        assert adj.state == 'draft', 'Bút toán điều chỉnh kiểm kê phải ở trạng thái draft!'
        a_dr, a_cr = _print_vas_entry('Điều chỉnh kiểm kê thiếu (draft)', adj)
        assert any(c.startswith('632') or c.startswith('138') for c in a_dr), f'Kỳ vọng Nợ 632/138, thực tế: {a_dr}'
        assert any(c.startswith('156') or c.startswith('152') for c in a_cr), f'Kỳ vọng Có 156/152, thực tế: {a_cr}'
        adj.action_post()
        assert adj.state == 'posted'
    acct_sess.action_accountant_mark_reviewed()
    assert acct_sess.accountant_review_state == 'reviewed'

    # Ma trận chặn RBAC chéo
    out_inv = env['account.move'].sudo().search([('move_type', '=', 'out_invoice')], limit=1)
    in_inv = env['account.move'].sudo().search([('move_type', '=', 'in_invoice')], limit=1)
    po = env['purchase.order'].sudo().search([], limit=1)
    picking = env['stock.picking'].sudo().search([('state', 'not in', ('done', 'cancel'))], limit=1)
    room = env['homestay.room'].sudo().search([('company_id', '=', company.id)], limit=1)
    if in_inv:
        _expect_error('Lễ tân đọc Hóa đơn NCC (in_invoice)', AccessError, lambda: in_inv.with_user(reception).read(['name']), env)
    if out_inv:
        _expect_error('Lễ tân xóa Hóa đơn bán (out_invoice)', AccessError, lambda: out_inv.with_user(reception).unlink(), env)
        _expect_error('Quản lý Confirm Hóa đơn bán', AccessError, lambda: out_inv.with_user(manager).action_post(), env)
        _expect_error('Quản lý xóa Hóa đơn bán', AccessError, lambda: out_inv.with_user(manager).unlink(), env)
    if po:
        _expect_error('Kế toán sửa PO', AccessError, lambda: po.with_user(accountant).write({'notes': 'hack'}), env)
    if picking:
        _expect_error('Kế toán sửa Phiếu kho', AccessError, lambda: picking.with_user(accountant).write({'note': 'hack'}), env)
    if room:
        _expect_error('Kế toán sửa Phòng', AccessError, lambda: room.with_user(accountant).write({'name': 'hack'}), env)
    print('  [RBAC-OK] Bút toán kiểm kê VAS + toàn bộ chốt chặn chéo đều PASS')


def run_vas_finance_suite(env):
    ctx = _setup_ctx(env)
    blocks = [
        ('1. Cấu hình nền VAS (Sổ Quỹ/NH, TK trung gian, Thuế 1331)', test_block_1_config),
        ('2. FI-AR Tiền mặt + Bảng kê chốt ca & chênh lệch quỹ', test_block_2_fi_ar_cash),
        ('3. FI-AR Chuyển khoản NH (BNK1) + Đối soát sao kê', test_block_3_fi_ar_bank),
        ('4. FI-AP 3-Way Match + Thuế 1331 + SoD Duyệt chi + Đối soát NH', test_block_4_fi_ap),
        ('5. Kiểm kê kho ↔ Bút toán VAS & Ma trận chặn RBAC', test_block_5_inventory_vas_and_rbac),
    ]
    results = []
    print('========================================================================')
    print('KIỂM THỬ TOÀN DIỆN KẾ TOÁN & TÀI CHÍNH CHUẨN VAS (ROLLBACK-ONLY)')
    print(f'Công ty: {ctx["company"].name} | Tiền tệ: {ctx["company"].currency_id.name}')
    print('========================================================================')
    try:
        for title, fn in blocks:
            print(f'\n>>> {title}')
            fn(ctx)
            results.append((title, 'PASS'))
    finally:
        ctx['env'].cr.rollback()
    print('\n========================================================================')
    print('TỔNG KẾT (Dữ liệu thử đã ROLLBACK sạch 0 tồn dư):')
    for title, status in results:
        print(f'  [{status}] {title}')
    print(f'Hoàn tất: {len(results)}/{len(blocks)} khối PASS')
    print('========================================================================')


run_vas_finance_suite(env)
