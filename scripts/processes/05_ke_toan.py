"""Quy trình 05: Kế toán (5A: FI-AR Check-out thu 100% & đối soát quỹ/NH | 5B: FI-AP 3-Way Matching, duyệt chi SoD & đối soát NH)."""
from datetime import datetime, timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import AccessError, UserError


def run_05_ke_toan(pc):
    env = pc['env']
    company = pc['company']
    manager = pc['users']['manager']
    reception = pc['users']['reception']
    housekeeping = pc['users']['housekeeping']
    accountant = pc['users']['accountant']
    now = datetime.utcnow().replace(microsecond=0)

    # ==================== 5A. PHẢI THU (FI-AR) — CHECK-OUT & ĐỐI SOÁT ====================
    print('  --- [5A] Phải thu khách hàng (FI-AR) ---')
    room = make_temp_room(pc)
    booking = env['homestay.booking'].with_user(reception).with_company(company).create({
        'guest_name': '[PROC] Khách FI-AR',
        'partner_id': pc['customer'].id,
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
    booking.service_line_ids = [(0, 0, {'name': '[PROC] Phụ thu minibar', 'quantity': 1, 'unit_price': 50000})]
    with patch.object(fields.Datetime, 'now', return_value=now + timedelta(hours=10)):
        booking.action_checkout()

    invoice = booking.invoice_ids.filtered(lambda m: m.move_type == 'out_invoice')
    assert len(invoice) == 1 and invoice.state == 'draft', 'Check-out phải tự tạo Draft Customer Invoice!'
    print(f'  [AR-1] Check-out tự tạo hóa đơn nháp {invoice.display_name} = {invoice.amount_total:,.0f} ₫ (state=draft)')

    invoice.with_user(reception).action_post()
    assert invoice.state == 'posted'
    wiz = env['account.payment.register'].with_user(reception).with_context(
        active_model='account.move', active_ids=invoice.ids,
    ).create({'journal_id': pc['cash_journal'].id, 'amount': invoice.amount_residual})
    payment = wiz._create_payments()
    invoice.invalidate_recordset(['payment_state'])
    assert invoice.payment_state == 'in_payment'
    print(f'  [AR-2] Lễ tân Confirm & thu 100% tiền mặt -> {payment.name} (in_process), hóa đơn = in_payment')

    handover = env['homestay.cash.handover'].with_user(reception).with_company(company).create({
        'shift_name': 'morning',
        'journal_id': pc['cash_journal'].id,
    })
    handover.action_load_cash_payments()
    handover.action_submit()
    try:
        handover.with_user(reception).action_reconcile_handover()
    except AccessError:
        print('  [GUARD] Chặn Lễ tân tự đối soát bảng kê chốt ca')
    else:
        raise AssertionError('Không chặn Lễ tân tự đối soát quỹ!')

    handover.with_user(accountant).action_reconcile_handover()
    invoice.invalidate_recordset(['payment_state'])
    assert invoice.payment_state == 'paid' and handover.state == 'reconciled'
    task = booking.housekeeping_ids.with_user(housekeeping)
    task.action_start()
    try:
        task.action_done()
    except UserError:
        print('  [GUARD] Chặn hoàn thành dọn phòng khi thiếu 4/4 checklist')
    else:
        raise AssertionError('Không chặn action_done() khi thiếu checklist dọn phòng!')
    task.write({
        'checklist_bed': True,
        'checklist_bathroom': True,
        'checklist_amenities': True,
        'checklist_equipment': True,
    })
    task.action_done()
    booking.with_user(reception).action_done()
    booking.with_user(reception).action_done()  # idempotent check
    print(f'  [AR-3] Kế toán đối soát bảng kê {handover.name} -> hóa đơn paid -> dọn phòng 4/4 -> hoàn tất phiếu thuê')

    # ==================== 5B. PHẢI TRẢ (FI-AP) — 3-WAY MATCHING, DUYỆT CHI SoD & ĐỐI SOÁT ====================
    print('  --- [5B] Phải trả nhà cung cấp (FI-AP 3-Way Matching & SoD) ---')
    pr = create_approved_pr(pc, product=pc['water'], qty=10, price=5000)
    pr.with_user(manager).action_create_po()
    po = pr.sudo().purchase_order_ids[0].with_user(manager)
    po.button_confirm()
    validate_receipt(pc, inspect_receipt(pc, po.picking_ids[0], delivered=10, accepted=10, ref='PG-AP-01'))
    po.with_user(accountant).action_create_invoice()
    bill = po.invoice_ids.filtered(lambda m: m.move_type == 'in_invoice')[0].with_user(accountant)
    bill.ref = 'HD-NCC-PROC-01'
    bill.invoice_date = fields.Date.today()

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
    print(f'  [AP-1] Đối chiếu 3 chiều khớp PO/GR/Bill -> Confirm {bill.name}')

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

    bill.with_user(manager).action_homestay_approve_payment()
    register_paid = env['account.payment.register'].with_user(accountant).with_context(
        active_model='account.move', active_ids=bill.ids,
    ).create({'journal_id': pc['bank_journal'].id})
    payments = register_paid._create_payments()
    bill.invalidate_recordset(['payment_state', 'homestay_payment_stage'])
    assert len(payments) == 1 and bill.payment_state == 'in_payment' and bill.homestay_payment_stage == 'in_payment'
    print(f'  [AP-2] Quản lý duyệt chi -> Kế toán chi NCC -> stage=in_payment (treo TK 1132)')

    rec_wiz = env['homestay.reconciliation.wizard'].with_user(accountant).create({
        'payment_ids': [(6, 0, payments.ids)],
        'journal_id': pc['bank_journal'].id,
        'statement_date': fields.Date.today(),
        'statement_ref': 'SK-PROC-AP-01',
    })
    rec_wiz.action_confirm_reconcile()
    bill.invalidate_recordset(['payment_state', 'homestay_payment_stage'])
    assert bill.payment_state == 'paid' and bill.homestay_payment_stage == 'paid'
    print('  [AP-3] Kế toán đối soát sao kê ngân hàng -> payment_state=paid, stage=paid')


execute_process(_PC, 'QUY TRÌNH 05 — KẾ TOÁN (FI-AR & FI-AP)', run_05_ke_toan)
