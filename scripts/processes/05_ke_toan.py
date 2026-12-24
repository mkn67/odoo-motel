"""Quy trình 05: Kế toán (5A: Phải thu AR bán phòng & đối soát cọc | 5B: Phải trả AP 3-way matching & duyệt chi)."""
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

    # ==================== 5A. PHẢI THU (AR) — BÁN PHÒNG ====================
    print('  --- [5A] Phải thu khách hàng (AR) ---')
    room = make_temp_room(pc)
    booking = env['homestay.booking'].with_user(reception).with_company(company).create({
        'guest_name': '[PROC] Khách AR',
        'partner_id': pc['customer'].id,
        'company_id': company.id,
        'room_id': room.id,
        'pricing_type': 'overnight',
        'guest_id_card': '009876543210',
        'planned_checkin_datetime': now - timedelta(hours=1),
        'planned_checkout_datetime': now + timedelta(hours=3),
    })
    booking.action_confirm()
    booking.payment_ids = [(0, 0, {'payment_type': 'deposit', 'amount': 300000, 'method': 'cash'})]
    booking.service_line_ids = [(0, 0, {'name': '[PROC] Phụ thu minibar', 'quantity': 1, 'unit_price': 50000})]
    with patch.object(fields.Datetime, 'now', return_value=now - timedelta(minutes=5)):
        booking.action_checkin()
    with patch.object(fields.Datetime, 'now', return_value=now):
        booking.action_checkout()

    acct_booking = booking.with_user(accountant)
    acct_booking.write({'invoice_product_id': pc['service_product'].id})
    action = acct_booking.action_create_invoice()
    invoice = env['account.move'].with_user(accountant).browse(action['res_id'])
    assert booking.currency_id.compare_amounts(invoice.amount_total, 400000) == 0
    invoice.action_post()
    acct_booking.action_sync_receipts()
    invoice.invalidate_recordset(['amount_residual'])
    assert booking.currency_id.compare_amounts(invoice.amount_residual, 100000) == 0
    print(f'  [AR-1] Hóa đơn {invoice.name} = 400,000 ₫ | đã đối soát cọc 300,000 ₫ | còn nợ 100,000 ₫')

    try:
        acct_booking.action_sync_receipts()
    except UserError:
        print('  [GUARD] Chặn đối soát lặp khoản cọc đã gắn bút toán')
    else:
        raise AssertionError('Không chặn đối soát lặp!')

    # Thu nốt 100,000 ₫ và hoàn tất phiếu thuê
    booking.payment_ids = [(0, 0, {'payment_type': 'payment', 'amount': 100000, 'method': 'bank'})]
    acct_booking.action_sync_receipts()
    invoice.invalidate_recordset(['amount_residual'])
    assert booking.currency_id.is_zero(invoice.amount_residual)
    assert acct_booking.financial_state == 'settled'
    task = booking.housekeeping_ids.with_user(housekeeping)
    task.action_start()
    task.action_done()
    booking.action_done()
    assert booking.state == 'done'
    print(f'  [AR-2] Đã thu đủ 100,000 ₫ -> hóa đơn {invoice.name} settled -> phiếu thuê hoàn tất')

    # ==================== 5B. PHẢI TRẢ (AP) — 3-WAY MATCHING & DUYỆT CHI ====================
    print('  --- [5B] Phải trả nhà cung cấp (AP 3-way matching) ---')
    pr = create_approved_pr(pc, product=pc['water'], qty=10, price=5000)
    pr.with_user(manager).action_create_po()
    po = pr.sudo().purchase_order_ids[0].with_user(manager)
    po.button_confirm()
    validate_receipt(pc, inspect_receipt(pc, po.picking_ids[0], delivered=10, accepted=10, ref='PG-AP-01'))
    po.action_create_invoice()
    bill = po.invoice_ids.filtered(lambda m: m.move_type == 'in_invoice')[0].with_user(accountant)
    bill.ref = 'HD-NCC-PROC-01'
    bill.invoice_date = fields.Date.today()
    assert bill.amount_total == 50000

    # Cố tình sai đơn giá 4,900 để test đối chiếu 3 chứng từ
    bill.invoice_line_ids.price_unit = 4900
    bill.action_homestay_match_bill()
    assert bill.homestay_payment_stage == 'mismatch'
    try:
        bill.action_homestay_request_payment()
    except UserError:
        print('  [GUARD] Sai lệch giá (4,900 vs 5,000) -> chặn lập đề nghị chi')
    else:
        raise AssertionError('Không chặn đề nghị chi khi hóa đơn mismatch!')

    bill.homestay_payment_note = 'NCC đã điều chỉnh lại hóa đơn đúng giá 5,000 ₫'
    bill.invoice_line_ids.price_unit = 5000
    bill.action_homestay_match_bill()
    assert bill.homestay_payment_stage == 'matched'
    bill.action_post()
    print(f'  [AP-1] Đối chiếu 3 chứng từ khớp PO/GR/Bill ({bill.name} = 50,000 ₫)')

    # Chặn thanh toán trước khi Quản lý duyệt chi
    register = env['account.payment.register'].with_user(accountant).with_context(
        active_model='account.move', active_ids=bill.ids,
    ).create({'journal_id': pc['bank_journal'].id})
    try:
        register._create_payments()
    except UserError:
        print('  [GUARD] Chặn thanh toán NCC trước khi có phê duyệt chi')
    else:
        raise AssertionError('Không chặn thanh toán trước duyệt chi!')

    bill.action_homestay_request_payment()
    try:
        bill.action_homestay_approve_payment()
    except AccessError:
        print('  [GUARD] Chặn Kế toán tự duyệt chi thay Quản lý (đúng phân tách nhiệm vụ)')
    else:
        raise AssertionError('Không chặn Kế toán tự duyệt chi!')

    bill.with_user(manager).action_homestay_approve_payment()
    register_paid = env['account.payment.register'].with_user(accountant).with_context(
        active_model='account.move', active_ids=bill.ids,
    ).create({'journal_id': pc['bank_journal'].id})
    payments = register_paid._create_payments()
    bill.invalidate_recordset(['amount_residual', 'homestay_payment_stage'])
    assert len(payments) == 1 and bill.amount_residual == 0 and bill.homestay_payment_stage == 'paid'
    print(f'  [AP-2] Quản lý duyệt chi -> Kế toán chi tiền thành công | dư nợ = 0 | stage = paid')


execute_process(_PC, 'QUY TRÌNH 05 — KẾ TOÁN (AR & AP)', run_05_ke_toan)
