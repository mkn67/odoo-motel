"""Quy trình 01: Bán hàng (Đặt phòng -> Xác nhận -> QT-04 CCCD -> Check-in không cần cọc 30% -> Phụ phí -> Check-out tự tạo Draft Invoice -> Dọn phòng -> Hủy QT-05)."""
from datetime import datetime, timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import ValidationError


def run_01_ban_hang(pc):
    env = pc['env']
    company = pc['company']
    reception = pc['users']['reception']
    housekeeping = pc['users']['housekeeping']
    now = datetime.utcnow().replace(microsecond=0)

    room = make_temp_room(pc)
    print(f'  [1] Tạo phòng mẫu: {room.code} (giá đêm {room.price_per_night:,.0f} ₫)')

    # --- Nhánh chính: Đặt phòng -> Xác nhận -> Check-in (không cần cọc 30%) -> Phụ phí -> Check-out -> Dọn phòng ---
    booking = env['homestay.booking'].with_user(reception).with_company(company).create({
        'guest_name': '[PROC] Nguyễn Văn Demo',
        'partner_id': pc['customer'].id,
        'company_id': company.id,
        'room_id': room.id,
        'pricing_type': 'overnight',
        'planned_checkin_datetime': now + timedelta(hours=1),
        'planned_checkout_datetime': now + timedelta(hours=25),
    })
    booking.action_confirm()
    assert booking.state == 'confirmed' and room.state == 'reserved'
    print(f'  [2] Xác nhận phiếu thuê {booking.name} -> phòng chuyển Đã đặt')

    # Guardrail QT-04: chặn Check-in khi thiếu CCCD
    try:
        with patch.object(fields.Datetime, 'now', return_value=now + timedelta(hours=1)):
            booking.action_checkin()
    except ValidationError as exc:
        assert 'QT-04' in str(exc)
        print(f'  [GUARD] QT-04 chặn Check-in thiếu CCCD: {exc}')
    else:
        raise AssertionError('QT-04 không chặn Check-in thiếu CCCD!')

    booking.write({'guest_id_card': '001234567890', 'id_card_verified': True})
    with patch.object(fields.Datetime, 'now', return_value=now + timedelta(hours=1)):
        booking.action_checkin()
    assert booking.state == 'checked_in' and room.state == 'occupied'
    print('  [3] Nhập CCCD & xác minh -> Check-in thẳng từ confirmed (KHÔNG cần cọc 30%), phòng chuyển Đang có khách')

    booking.service_line_ids = [(0, 0, {'name': '[PROC] Giặt ủi', 'quantity': 1, 'unit_price': 50000})]
    print('  [4] Ghi nhận dịch vụ/phụ thu: Giặt ủi 50,000 ₫')

    with patch.object(fields.Datetime, 'now', return_value=now + timedelta(hours=10)):
        booking.action_checkout()
    booking.invalidate_recordset()
    assert booking.state == 'checkout' and room.state == 'to_clean'
    assert booking.currency_id.compare_amounts(booking.total_amount, 400000) == 0
    draft_inv = booking.invoice_ids.filtered(lambda m: m.move_type == 'out_invoice')
    assert len(draft_inv) == 1 and draft_inv.state == 'draft', 'Check-out phải tự sinh Draft Customer Invoice (state=draft)!'
    assert booking.currency_id.compare_amounts(draft_inv.amount_total, 400000) == 0
    print(f'  [5] Check-out thành công: tổng 400,000 ₫ | tự tạo Draft Invoice (state=draft) | phòng -> Chờ dọn')

    # Buồng phòng nhận việc, tick 4 tiêu chuẩn vệ sinh và hoàn tất
    task = booking.housekeeping_ids.with_user(housekeeping)
    assert task, 'Checkout chưa tự sinh công việc dọn phòng!'
    task.action_start()
    room.invalidate_recordset(['state'])
    assert task.state == 'in_progress' and room.state == 'cleaning'
    task.action_start()
    task.write({
        'checklist_bed': True,
        'checklist_bathroom': True,
        'checklist_amenities': True,
        'checklist_equipment': True,
        'note': 'Đã vệ sinh và kiểm tra đủ tiêu chuẩn.',
    })
    task.action_done()
    room.invalidate_recordset(['state'])
    assert booking.housekeeping_done and room.state == 'available'
    print('  [6] Buồng phòng: todo -> in_progress (phòng Đang dọn) -> hoàn thành checklist -> phòng Sẵn sàng')

    # --- Nhánh ngoại lệ QT-05: Hủy phiếu thiếu lý do ---
    draft = env['homestay.booking'].with_user(reception).with_company(company).create({
        'guest_name': '[PROC] Khách hủy lịch',
        'partner_id': pc['customer'].id,
        'company_id': company.id,
        'room_id': room.id,
        'pricing_type': 'overnight',
        'planned_checkin_datetime': now + timedelta(days=5),
        'planned_checkout_datetime': now + timedelta(days=6),
    })
    try:
        draft.action_cancel()
    except ValidationError as exc:
        assert 'QT-05' in str(exc)
        print(f'  [GUARD] QT-05 chặn hủy thiếu lý do: {exc}')
    else:
        raise AssertionError('QT-05 không chặn hủy thiếu lý do!')

    draft.write({'cancel_reason': 'Khách thay đổi kế hoạch di chuyển'})
    draft.action_cancel()
    assert draft.state == 'cancelled'
    print(f'  [7] Đã hủy phiếu {draft.name} với lý do hợp lệ')


execute_process(_PC, 'QUY TRÌNH 01 — BÁN HÀNG', run_01_ban_hang)
