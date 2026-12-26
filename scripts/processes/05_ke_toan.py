"""Quy trình 05: Kế toán (5A: FI-AR Tiền mặt + Chốt ca lệch quỹ + Chuyển khoản BNK1 + Checklist 4/4 | 5B: FI-AP 3-Way Matching, TK 1331, Từ chối & Duyệt chi SoD)."""
from datetime import datetime, timedelta
from unittest.mock import patch

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError


def _complete_housekeeping_with_checklist(task, housekeeping_user):
    """Test chặn thiếu checklist 4/4, sau đó tích đủ và hoàn thành (tự động _try_auto_done)."""
    t = task.with_user(housekeeping_user)
    t.action_start()
    try:
        t.action_done()
    except UserError:
        print('  [GUARD] Thiếu checklist 4/4 -> chặn hoàn thành dọn phòng')
    else:
        raise AssertionError('Không chặn hoàn thành dọn phòng khi thiếu checklist!')
    t.write({
        'checklist_bed': True,
        'checklist_bathroom': True,
        'checklist_amenities': True,
        'checklist_equipment': True,
    })
    t.action_done()
    assert t.state == 'done'


def _create_checkout_booking(pc, guest_name, now, hour_offset=1, surcharge=50000):
    env = pc['env']
    company = pc['company']
    reception = pc['users']['reception']
    room = make_temp_room(pc)
    booking = env['homestay.booking'].with_user(reception).with_company(company).create({
        'guest_name': guest_name,
        'partner_id': pc['customer'].id,
        'company_id': company.id,
        'room_id': room.id,
        'pricing_type': 'overnight',
        'guest_id_card': '009876543210',
        'id_card_verified': True,
        'planned_checkin_datetime': now + timedelta(hours=hour_offset),
        'planned_checkout_datetime': now + timedelta(hours=hour_offset + 24),
    })
    booking.action_confirm()
    with patch.object(fields.Datetime, 'now', return_value=now + timedelta(hours=hour_offset)):
        booking.action_checkin()
    if surcharge:
        booking.service_line_ids = [(0, 0, {'name': '[PROC] Phụ thu minibar', 'quantity': 1, 'unit_price': surcharge})]
    with patch.object(fields.Datetime, 'now', return_value=now + timedelta(hours=hour_offset + 9)):
        booking.action_checkout()
    invoice = booking.invoice_ids.filtered(lambda m: m.move_type == 'out_invoice')
    assert len(invoice) == 1 and invoice.state == 'draft', 'Check-out phải tự tạo Draft Customer Invoice!'
    return booking, invoice


def run_05_ke_toan(pc):
    env = pc['env']
    company = pc['company']
    manager = pc['users']['manager']
    reception = pc['users']['reception']
    housekeeping = pc['users']['housekeeping']
    accountant = pc['users']['accountant']
    now = datetime.utcnow().replace(microsecond=0)
    today = fields.Date.today()

    # ==================== 5A-1. FI-AR TIỀN MẶT + CHỐT CA THEO NGƯỜI + CẢNH BÁO TỒN + CHÊNH LỆCH ====================
    print('  --- [5A-1] Phải thu (FI-AR) Tiền mặt & Bảng kê chốt ca ---')
    # Tạo 1 khoản thu tiền mặt tồn từ ngày hôm qua của người khác (manager) để test lọc theo người & cảnh báo tồn ca trước
    prior_booking, prior_inv = _create_checkout_booking(pc, '[PROC] Khách tồn ca trước', now, hour_offset=1, surcharge=0)
    prior_inv.with_user(manager).action_post()
    prior_wiz = env['account.payment.register'].with_user(manager).with_context(
        active_model='account.move', active_ids=prior_inv.ids,
    ).create({
        'journal_id': pc['cash_journal'].id,
        'amount': prior_inv.amount_residual,
        'payment_date': today - timedelta(days=1),
    })
    prior_pay = prior_wiz._create_payments()
    assert prior_pay.create_uid == manager and prior_pay.date == today - timedelta(days=1)

    # Booking chính của Lễ tân
    booking_cash, invoice_cash = _create_checkout_booking(pc, '[PROC] Khách FI-AR Tiền mặt', now, hour_offset=2, surcharge=50000)
    print(f'  [AR-1] Check-out tự tạo hóa đơn nháp {invoice_cash.display_name} = {invoice_cash.amount_total:,.0f} ₫ (state=draft)')

    invoice_cash.with_user(reception).action_post()
    assert invoice_cash.state == 'posted'
    wiz = env['account.payment.register'].with_user(reception).with_context(
        active_model='account.move', active_ids=invoice_cash.ids,
    ).create({'journal_id': pc['cash_journal'].id, 'amount': invoice_cash.amount_residual})
    payment_cash = wiz._create_payments()
    invoice_cash.invalidate_recordset(['payment_state'])
    assert invoice_cash.payment_state == 'in_payment'
    print(f'  [AR-2] Lễ tân Confirm & thu 100% tiền mặt -> {payment_cash.name} (in_process), hóa đơn = in_payment')

    # Test Lễ tân tạo bảng kê: bị chặn bật gom toàn bộ sổ quỹ, chỉ nạp đúng khoản thu của mình, hiện cảnh báo tồn ca trước
    handover = env['homestay.cash.handover'].with_user(reception).with_company(company).create({
        'shift_name': 'morning',
        'shift_date': today,
        'journal_id': pc['cash_journal'].id,
    })
    try:
        handover.write({'include_all_cashiers': True})
    except AccessError:
        print('  [GUARD] Chặn Lễ tân bật tùy chọn gom toàn bộ sổ quỹ')
    else:
        raise AssertionError('Không chặn Lễ tân bật include_all_cashiers!')

    handover.action_load_cash_payments()
    assert payment_cash in handover.payment_ids and prior_pay not in handover.payment_ids, \
        'Lễ tân chỉ được nạp khoản thu tiền mặt do chính mình tạo!'
    assert handover.prior_unsettled_count >= 1, 'Phải cảnh báo khoản thu tồn đọng từ ca trước!'
    print(f'  [AR-2B] Nạp đúng khoản thu của Lễ tân ({payment_cash.name}); cảnh báo tồn ca trước: {handover.prior_unsettled_count} khoản ({handover.prior_unsettled_amount:,.0f} ₫)')

    # Test chênh lệch quỹ: thiếu giải trình bị chặn; có giải trình nộp được -> Kế toán trả lại -> đối soát
    expected = handover.expected_amount
    handover.write({'actual_amount': expected - 10000, 'discrepancy_note': False})
    assert handover.has_discrepancy
    try:
        handover.action_submit()
    except UserError:
        print('  [GUARD] Chênh lệch quỹ không giải trình -> chặn nộp bảng kê')
    else:
        raise AssertionError('Không chặn nộp bảng kê lệch quỹ thiếu giải trình!')

    handover.write({'discrepancy_note': 'Thiếu 10.000đ tiền lẻ, đã đối chiếu camera và lập biên bản.'})
    handover.action_submit()
    assert handover.state == 'submitted'
    try:
        handover.with_user(reception).action_reconcile_handover()
    except AccessError:
        print('  [GUARD] Chặn Lễ tân tự đối soát bảng kê chốt ca')
    else:
        raise AssertionError('Không chặn Lễ tân tự đối soát quỹ!')

    # Kế toán trả lại Lễ tân kiểm tra -> draft, sau đó nộp lại và xác nhận đối soát kèm giải trình
    handover.with_user(accountant).action_return_to_draft()
    assert handover.state == 'draft' and not prior_pay.homestay_handover_id and not payment_cash.homestay_handover_id
    print('  [AR-2C] Kế toán trả lại bảng kê cho Lễ tân kiểm tra thành công')

    handover.with_user(reception).action_submit()
    handover.with_user(accountant).action_reconcile_handover()
    invoice_cash.invalidate_recordset(['payment_state'])
    assert invoice_cash.payment_state == 'paid' and handover.state == 'reconciled'

    # Checklist 4/4 dọn phòng + tự động done (_try_auto_done) + idempotent action_done()
    _complete_housekeeping_with_checklist(booking_cash.housekeeping_ids, housekeeping)
    booking_cash.invalidate_recordset(['state'])
    assert booking_cash.state == 'done', 'Đủ điều kiện tài chính + dọn phòng 4/4 phải tự động done!'
    booking_cash.with_user(reception).action_done()  # idempotent check
    assert booking_cash.state == 'done'
    print(f'  [AR-3] Kế toán đối soát bảng kê lệch có giải trình {handover.name} -> paid -> dọn 4/4 -> tự động done (idempotent OK)')

    # ==================== 5A-2. FI-AR CHUYỂN KHOẢN (BNK1 + RECONCILIATION WIZARD) ====================
    print('  --- [5A-2] Phải thu (FI-AR) Chuyển khoản ngân hàng (BNK1) ---')
    booking_bank, invoice_bank = _create_checkout_booking(pc, '[PROC] Khách FI-AR Chuyển khoản', now, hour_offset=3, surcharge=30000)
    invoice_bank.with_user(reception).action_post()
    wiz_bank = env['account.payment.register'].with_user(reception).with_context(
        active_model='account.move', active_ids=invoice_bank.ids,
    ).create({'journal_id': pc['bank_journal'].id, 'amount': invoice_bank.amount_residual})
    payment_bank = wiz_bank._create_payments()
    invoice_bank.invalidate_recordset(['payment_state'])
    assert invoice_bank.payment_state == 'in_payment'
    rec_ar = env['homestay.reconciliation.wizard'].with_user(accountant).create({
        'payment_ids': [Command.set(payment_bank.ids)],
        'journal_id': pc['bank_journal'].id,
        'statement_date': today,
        'statement_ref': 'SK-PROC-AR-BNK1',
    })
    rec_ar.action_confirm_reconcile()
    invoice_bank.invalidate_recordset(['payment_state'])
    assert invoice_bank.payment_state == 'paid'
    _complete_housekeeping_with_checklist(booking_bank.housekeeping_ids, housekeeping)
    booking_bank.invalidate_recordset(['state'])
    assert booking_bank.state == 'done'
    print(f'  [AR-4] Thu CK {payment_bank.name} -> đối soát BNK1 -> {invoice_bank.name} paid -> tự động done')

    # ==================== 5B. FI-AP — 3-WAY MATCHING, THUẾ GTGT 1331, TỪ CHỐI & DUYỆT CHI SoD ====================
    print('  --- [5B] Phải trả nhà cung cấp (FI-AP 3-Way Matching, TK 1331 & SoD) ---')
    water = pc['water']
    assert water.active and water.purchase_ok, 'Sản phẩm vật tư FI-AP phải đang hoạt động!'
    assert water.supplier_taxes_id.filtered(lambda t: t.company_id == company and t.amount == 10.0), \
        'Sản phẩm vật tư FI-AP phải gắn thuế mua vào 10% (TK 1331)!'
    pr = create_approved_pr(pc, product=water, qty=10, price=5000)
    pr.with_user(manager).action_create_po()
    po = pr.sudo().purchase_order_ids[0].with_user(manager)
    po.button_confirm()
    validate_receipt(pc, inspect_receipt(pc, po.picking_ids[0], delivered=10, accepted=10, ref='PG-AP-01'))
    po.with_user(accountant).action_create_invoice()
    bill = po.invoice_ids.filtered(lambda m: m.move_type == 'in_invoice')[0].with_user(accountant)
    bill.ref = 'HD-NCC-PROC-01'
    bill.invoice_date = today

    bill.invoice_line_ids.price_unit = 4900
    bill.action_homestay_match_bill()
    assert bill.homestay_payment_stage == 'mismatch'
    try:
        bill.action_post()
    except UserError:
        print('  [GUARD] Sai lệch giá (4,900 vs 5,000) -> chặn Confirm Vendor Bill')
    else:
        raise AssertionError('Không chặn Confirm khi hóa đơn mismatch!')

    bill.invoice_line_ids.price_unit = 5000
    assert bill.homestay_payment_stage == 'to_match'
    bill.action_homestay_match_bill()
    assert bill.homestay_payment_stage == 'matched'
    bill.action_post()

    # Kiểm tra bút toán chuẩn VAS có TK 1331 & TK 3311
    line_codes = {
        (line.account_id.code or ''): (line.debit, line.credit)
        for line in bill.sudo().line_ids
    }
    tax_1331 = [l for l in bill.sudo().line_ids if (l.account_id.code or '').startswith('1331') and l.debit > 0]
    ap_3311 = [l for l in bill.sudo().line_ids if (l.account_id.code or '').startswith('3311') and l.credit > 0]
    assert tax_1331, f'Vendor Bill thiếu định khoản Nợ TK 1331! Lines={line_codes}'
    assert ap_3311 and ap_3311[0].credit == bill.amount_total, f'Vendor Bill thiếu/sai TK 3311! Lines={line_codes}'
    print(f'  [AP-1] Khớp 3 chiều & Confirm {bill.name}: Nợ 1331 = {tax_1331[0].debit:,.0f} ₫, Có 3311 = {ap_3311[0].credit:,.0f} ₫ (tổng {bill.amount_total:,.0f} ₫)')

    register = env['account.payment.register'].with_user(accountant).with_context(
        active_model='account.move', active_ids=bill.ids,
    ).create({'journal_id': pc['bank_journal'].id})
    try:
        register._create_payments()
    except UserError:
        print('  [GUARD] Chặn Register Payment trước khi Quản lý duyệt chi')
    else:
        raise AssertionError('Không chặn thanh toán trước duyệt chi!')

    bill.action_homestay_request_payment()
    assert bill.homestay_payment_stage == 'requested'
    try:
        bill.action_homestay_approve_payment()
    except AccessError:
        print('  [GUARD] Chặn Kế toán tự duyệt chi thay Quản lý (SoD)')
    else:
        raise AssertionError('Không chặn Kế toán tự duyệt chi!')

    # Nhánh Quản lý TỪ CHỐI đề nghị chi
    bill_mgr = bill.with_user(manager)
    bill_mgr.write({'homestay_payment_note': False})
    try:
        bill_mgr.action_homestay_reject_payment()
    except UserError:
        print('  [GUARD] Quản lý từ chối thiếu lý do -> bị chặn')
    else:
        raise AssertionError('Không chặn Quản lý từ chối đề nghị chi thiếu lý do!')

    bill_mgr.write({'homestay_payment_note': 'Cần kiểm tra lại bản scan hóa đơn đỏ NCC.'})
    bill_mgr.action_homestay_reject_payment()
    assert bill.homestay_payment_stage == 'rejected'
    print('  [AP-1B] Quản lý từ chối có lý do -> stage=rejected, trả lại Kế toán')

    # Kế toán gửi lại & Quản lý duyệt
    bill.with_user(accountant).action_homestay_request_payment()
    assert bill.homestay_payment_stage == 'requested'
    bill_mgr.action_homestay_approve_payment()
    assert bill.homestay_payment_stage == 'approved'

    register_paid = env['account.payment.register'].with_user(accountant).with_context(
        active_model='account.move', active_ids=bill.ids,
    ).create({'journal_id': pc['bank_journal'].id})
    payments = register_paid._create_payments()
    bill.invalidate_recordset(['payment_state', 'homestay_payment_stage'])
    assert len(payments) == 1 and bill.payment_state == 'in_payment' and bill.homestay_payment_stage == 'in_payment'
    print(f'  [AP-2] Gửi lại -> Quản lý duyệt chi -> Kế toán chi NCC -> stage=in_payment (treo TK 1132)')

    rec_wiz = env['homestay.reconciliation.wizard'].with_user(accountant).create({
        'payment_ids': [(6, 0, payments.ids)],
        'journal_id': pc['bank_journal'].id,
        'statement_date': today,
        'statement_ref': 'SK-PROC-AP-01',
    })
    rec_wiz.action_confirm_reconcile()
    bill.invalidate_recordset(['payment_state', 'homestay_payment_stage'])
    assert bill.payment_state == 'paid' and bill.homestay_payment_stage == 'paid'
    print('  [AP-3] Kế toán đối soát sao kê ngân hàng -> payment_state=paid, stage=paid')


execute_process(_PC, 'QUY TRÌNH 05 — KẾ TOÁN (FI-AR & FI-AP)', run_05_ke_toan)
