"""Quy trình 01: Bán hàng (Đặt phòng -> Xác nhận -> Cọc/Dịch vụ -> Check-in QT-04 -> Check-out -> Dọn phòng -> Hủy QT-05)."""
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

    # --- Nhánh chính: Đặt phòng -> Check-in -> Check-out -> Dọn phòng ---
    booking = env['homestay.booking'].with_user(reception).with_company(company).create({
        'guest_name': '[PROC] Nguyễn Văn Demo',
        'partner_id': pc['customer'].id,
        'company_id': company.id,
        'room_id': room.id,
        'pricing_type': 'overnight',
        'planned_checkin_datetime': now - timedelta(hours=1),
        'planned_checkout_datetime': now + timedelta(hours=3),
    })
    booking.action_confirm()
    assert booking.state == 'confirmed' and room.state == 'reserved'
    print(f'  [2] Xác nhận phiếu thuê {booking.name} -> phòng chuyển Đã đặt')

    booking.payment_ids = [(0, 0, {'payment_type': 'deposit', 'amount': 300000, 'method': 'cash'})]
    booking.service_line_ids = [(0, 0, {'name': '[PROC] Giặt ủi', 'quantity': 1, 'unit_price': 50000})]
    print('  [3] Ghi nhận tiền cọc 300,000 ₫ + dịch vụ 50,000 ₫')

    # Guardrail QT-04: chặn Check-in khi thiếu CCCD
    try:
        with patch.object(fields.Datetime, 'now', return_value=now - timedelta(minutes=5)):
            booking.action_checkin()
    except ValidationError as exc:
        assert 'QT-04' in str(exc)
        print(f'  [GUARD] QT-04 chặn Check-in thiếu CCCD: {exc}')
    else:
        raise AssertionError('QT-04 không chặn Check-in thiếu CCCD!')

    booking.write({'guest_id_card': '001234567890', 'id_card_verified': True})
    with patch.object(fields.Datetime, 'now', return_value=now - timedelta(minutes=5)):
        booking.action_checkin()
    assert booking.state == 'checkin' and room.state == 'occupied'
    print('  [4] Nhập CCCD & xác minh -> Check-in thành công, phòng chuyển Đang có khách')

    with patch.object(fields.Datetime, 'now', return_value=now):
        booking.action_checkout()
    booking.invalidate_recordset()
    assert booking.state == 'checkout' and room.state == 'cleaning'
    assert booking.currency_id.compare_amounts(booking.total_amount, 400000) == 0
    assert booking.currency_id.compare_amounts(booking.balance_due, 100000) == 0
    print('  [5] Check-out thành công: tổng 400,000 ₫ | còn thiếu 100,000 ₫ | phòng -> Đang dọn')

    # Buồng phòng nhận việc, tick 4 tiêu chuẩn vệ sinh và hoàn tất
    task = booking.housekeeping_ids.with_user(housekeeping)
    assert task, 'Checkout chưa tự sinh công việc dọn phòng!'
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
    print('  [6] Buồng phòng hoàn tất checklist 4 mục -> phòng trở lại Sẵn sàng')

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
