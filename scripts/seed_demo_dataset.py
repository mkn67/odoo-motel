"""Seed dữ liệu mẫu diện rộng cho công ty Pentabug (nhà nghỉ Hoa Phượng).

Chạy qua `odoo shell`, toàn bộ trong một giao dịch:

    SEED_COMMIT=1 SEED_SECTIONS=ABCD odoo shell ... < scripts/seed_demo_dataset.py

Mặc định KHÔNG lưu (rollback) để kiểm tra trước; bật SEED_COMMIT=1 mới ghi thật.
Mỗi phần có mốc `pentabug_seed.seed_demo_<phan>` để chạy lại không nhân đôi dữ liệu.
"""
import os
import random
import traceback
from datetime import datetime, time, timedelta

from odoo import Command, fields
from odoo.models import BaseModel

COMMIT = os.environ.get('SEED_COMMIT') == '1'
SECTIONS = set((os.environ.get('SEED_SECTIONS') or 'ABCD').upper())
RNG = random.Random(20261224)

BOOKING_TARGET = 150
GUEST_TARGET = 42
COMPLAINT_TOTAL = 16
MAINTENANCE_TOTAL = 8
AR_INVOICE_TOTAL = 20
FAILURES = []

company = env['res.company'].search([('name', 'ilike', 'Pentabug')], limit=1)
if not company or company.currency_id.name != 'VND':
    raise ValueError('Không tìm thấy công ty Pentabug dùng VND; dừng để tránh ghi nhầm.')

ctx = dict(
    env.context,
    allowed_company_ids=[company.id],
    tracking_disable=True,
    mail_notrack=True,
    mail_create_nosubscribe=True,
)
env = env(context=ctx)
company = env['res.company'].browse(company.id)

users = {}
for key, xmlid in (
    ('manager', 'quanly'),
    ('reception', 'letan'),
    ('housekeeping', 'buongphong'),
    ('keeper', 'thukho'),
    ('accountant', 'ketoan'),
    ('maintenance', 'kythuat'),
    ('warehouse', 'thukho'),
    ('accounting', 'ketoan'),
):
    user = env.ref('pentabug_demo_roles.user_' + xmlid, raise_if_not_found=False)
    if not user:
        raise ValueError('Thiếu user demo %s; chạy create_demo_roles.py trước.' % xmlid)
    users[key] = user

warehouse = env['stock.warehouse'].sudo().search([('company_id', '=', company.id)], limit=1)
if not warehouse:
    raise ValueError('Công ty Pentabug chưa có kho.')
stock_loc = warehouse.lot_stock_id
minibar_loc = env['stock.location'].sudo().search([
    ('company_id', '=', company.id), ('usage', '=', 'internal'), ('name', 'ilike', 'minibar'),
], limit=1)

NOW = fields.Datetime.now()
TODAY = fields.Date.today()

created_keys = []


def seed(key, model, values, company_bound=True):
    xmlid = 'pentabug_seed.' + key
    record = env.ref(xmlid, raise_if_not_found=False)
    if record:
        if record._name != model:
            raise ValueError('%s trỏ sai model.' % xmlid)
        return record
    vals = dict(values)
    if company_bound and 'company_id' in env[model]._fields:
        vals['company_id'] = company.id
    record = env[model].sudo().with_company(company).create(vals)
    env['ir.model.data'].sudo().create({
        'module': 'pentabug_seed', 'name': key, 'model': model,
        'res_id': record.id, 'noupdate': True,
    })
    created_keys.append(xmlid)
    return record


def has_marker(key):
    return bool(env.ref('pentabug_seed.' + key, raise_if_not_found=False))


def set_marker(key):
    if not has_marker(key):
        env['ir.model.data'].sudo().create({
            'module': 'pentabug_seed', 'name': key, 'model': 'res.company',
            'res_id': company.id, 'noupdate': True,
        })


def guarded(label, fn):
    try:
        with env.cr.savepoint():
            return fn()
    except Exception as exc:  # noqa: BLE001 - ghi nhận lỗi rồi đi tiếp
        detail = '%s: %s' % (type(exc).__name__, str(exc).split('\n')[0][:200])
        FAILURES.append('%s -> %s' % (label, detail))
        print('  [LOI] %s -> %s' % (label, detail))
        return None


item_water = seed('item_water', 'product.product', {
    'name': '[DEMO] Nước uống đóng chai',
    'type': 'consu', 'is_storable': True, 'purchase_ok': True, 'sale_ok': True,
    'standard_price': 5000, 'list_price': 12000,
    'taxes_id': [Command.clear()], 'supplier_taxes_id': [Command.clear()],
})
item_towel = seed('item_towel', 'product.product', {
    'name': '[DEMO] Khăn tắm',
    'type': 'consu', 'is_storable': True, 'purchase_ok': True, 'sale_ok': True,
    'standard_price': 45000, 'list_price': 90000,
    'taxes_id': [Command.clear()], 'supplier_taxes_id': [Command.clear()],
})
item_amenity = seed('item_amenity', 'product.product', {
    'name': '[DEMO] Bộ vệ sinh cá nhân',
    'type': 'consu', 'is_storable': True, 'purchase_ok': True, 'sale_ok': True,
    'standard_price': 15000, 'list_price': 35000,
    'taxes_id': [Command.clear()], 'supplier_taxes_id': [Command.clear()],
})
room_product = seed('product_room_service', 'product.product', {
    'name': '[DEMO] Dịch vụ lưu trú Hoa Phượng',
    'type': 'service', 'sale_ok': True, 'purchase_ok': False, 'list_price': 0,
    'taxes_id': [Command.clear()], 'supplier_taxes_id': [Command.clear()],
})
supplier = seed('supplier_hoa_phuong', 'res.partner', {
    'name': '[DEMO] Nhà cung cấp vật tư Hoa Phượng',
    'supplier_rank': 1, 'phone': '02838220001',
    'street': '12 Nguyễn Trãi', 'city': 'Quận 5',
})

if not item_water.seller_ids:
    env['product.supplierinfo'].sudo().create([
        {'partner_id': supplier.id, 'product_tmpl_id': item_water.product_tmpl_id.id,
         'price': 5000, 'min_qty': 1, 'company_id': company.id},
        {'partner_id': supplier.id, 'product_tmpl_id': item_towel.product_tmpl_id.id,
         'price': 45000, 'min_qty': 1, 'company_id': company.id},
        {'partner_id': supplier.id, 'product_tmpl_id': item_amenity.product_tmpl_id.id,
         'price': 15000, 'min_qty': 1, 'company_id': company.id},
    ])

legacy_codes = ['DEMO-NUOC', 'DEMO-KHAN', 'DEMO-VESINH']
legacy = env['product.product'].sudo().search([('default_code', 'in', legacy_codes)])
for prod in legacy:
    vals = {'active': False}
    if not prod.name.endswith('(ngưng dùng)'):
        vals['name'] = prod.name + ' (ngưng dùng)'
    prod.write(vals)
for prod, code in ((item_water, 'HP-NUOC'), (item_towel, 'HP-KHAN'), (item_amenity, 'HP-VESINH')):
    if not prod.default_code:
        prod.write({'default_code': code})

services = env['homestay.service'].sudo().search([('company_id', '=', company.id), ('unit_price', '>', 0)])
if not services:
    env['homestay.service'].sudo().create([
        {'name': '[DEMO] Giặt ủi', 'unit_price': 40000, 'company_id': company.id},
        {'name': '[DEMO] Nước uống đóng chai', 'unit_price': 12000, 'company_id': company.id},
        {'name': '[DEMO] Thuê xe máy', 'unit_price': 150000, 'company_id': company.id},
        {'name': '[DEMO] Ăn sáng', 'unit_price': 60000, 'company_id': company.id},
    ])
    services = env['homestay.service'].sudo().search([('company_id', '=', company.id), ('unit_price', '>', 0)])

rooms = env['homestay.room'].sudo().search([('company_id', '=', company.id)], order='code')
if not rooms:
    raise ValueError('Chưa có phòng nào trong công ty Pentabug.')
for room in rooms:
    if not room.price_per_day:
        room.sudo().write({'price_per_day': room.price_per_night})

GUEST_LAST = ['Nguyễn', 'Trần', 'Lê', 'Phạm', 'Hoàng', 'Vũ', 'Đặng', 'Bùi', 'Đỗ', 'Ngô', 'Dương', 'Lý']
GUEST_MID = ['Văn', 'Thị', 'Hữu', 'Minh', 'Thanh', 'Quốc', 'Ngọc', 'Anh', 'Thu', 'Hồng', 'Đức', 'Kim']
GUEST_FIRST = ['An', 'Bình', 'Chi', 'Dũng', 'Giang', 'Hà', 'Hải', 'Hiếu', 'Hoa', 'Hùng', 'Lan', 'Linh',
               'Long', 'Mai', 'Nam', 'Nga', 'Nhung', 'Phong', 'Quân', 'Sơn', 'Tâm', 'Thảo', 'Trang', 'Tuấn',
               'Vy', 'Yến', 'Khoa', 'My', 'Nhân', 'Oanh', 'Phúc', 'Quyên', 'Tú', 'Uyên', 'Vinh']
CANCEL_REASONS = [
    'Khách thay đổi lịch trình gia đình',
    'Khách chuyển sang khách sạn đối tác',
    'Đặt trùng, khách xác nhận hủy',
    'Thời tiết xấu, khách hoãn chuyến',
    'Khách báo kế hoạch công tác thay đổi',
]
COMPLAINT_TEXTS = [
    ('cleanliness', 'housekeeping', 'Khăn tắm còn ẩm và chưa thay ga giường đúng giờ.'),
    ('cleanliness', 'housekeeping', 'Nhà tắm có mùi, cần vệ sinh lại và khử khuẩn.'),
    ('equipment', 'maintenance', 'Điều hòa kêu to và không mát sau 30 phút.'),
    ('equipment', 'maintenance', 'Vòi sen rò nước, sàn phòng tắm bị đọng nước.'),
    ('equipment', 'maintenance', 'Ổ cắm cạnh giường không có điện.'),
    ('billing', 'accounting', 'Hóa đơn tính thêm 1 đêm do hiểu nhầm giờ trả phòng.'),
    ('billing', 'accounting', 'Phí minibar bị cộng trùng hai lần.'),
    ('amenities', 'warehouse', 'Thiếu dép đi trong phòng và bàn chải đánh răng.'),
    ('amenities', 'warehouse', 'Minibar chỉ còn 1 chai nước, cần bổ sung.'),
    ('service', 'reception', 'Lễ tân giao phòng chậm 25 phút so với giờ hẹn.'),
    ('service', 'reception', 'Nhân viên chưa hướng dẫn rõ giờ ăn sáng.'),
    ('other', 'reception', 'Phòng bên cạnh mở nhạc to sau 23 giờ.'),
]
MAINTENANCE_TEXTS = [
    ('equipment', 'Bóng đèn hành lang kiệt, cần thay mới.'),
    ('equipment', 'Cửa sổ kẹt, không đóng khít được.'),
    ('equipment', 'Bình nóng lạnh chập chờn, cần kiểm tra CB.'),
    ('equipment', 'Khóa cửa điện tử báo pin yếu.'),
    ('cleanliness', 'Trần nhà xuất hiện vết thấm, cần xử lý chống dột.'),
    ('equipment', 'Quạt thông gió nhà tắm không quay.'),
    ('equipment', 'Đầu thu truyền hình mất tín hiệu từng lúc.'),
    ('cleanliness', 'Mối làm hỏng chân tủ quần áo.'),
]

print('=== SEED DEMO HOA PHUONG ===')
print('commit=%s sections=%s phong=%d users=%d' % (COMMIT, ''.join(sorted(SECTIONS)), len(rooms), len(users)))


def make_payment(booking, amount, when, label):
    amount = round(amount / 1000.0) * 1000.0
    if amount <= 0:
        return None
    return env['homestay.payment'].sudo().with_company(company).create({
        'booking_id': booking.id,
        'payment_type': 'deposit' if label == 'deposit' else 'payment',
        'amount': amount,
        'payment_datetime': min(when, NOW),
        'method': RNG.choice(['cash', 'bank']),
        'receipt_reference': 'SEED-%s-%s' % (booking.id, label),
        'note': '[SEED] %s' % label,
    })


def add_service_lines(booking):
    if not services or RNG.random() > 0.38:
        return
    picks = RNG.sample(list(services), k=min(len(services), RNG.randint(1, 2)))
    for svc in picks:
        env['homestay.service.line'].sudo().create({
            'booking_id': booking.id,
            'service_id': svc.id,
            'name': svc.name,
            'quantity': RNG.randint(1, 3),
            'unit_price': svc.unit_price,
        })
    booking.invalidate_recordset(['service_line_ids', 'service_amount', 'total_amount', 'balance_due'])


def handle_housekeeping(booking):
    task = booking.sudo().housekeeping_ids[:1] or env['homestay.housekeeping'].sudo().create(
        {'booking_id': booking.id})
    checklist = {
        'checklist_bed': True, 'checklist_bathroom': True,
        'checklist_amenities': True, 'checklist_equipment': True,
        'note': '[SEED] Dọn theo checklist 4 bước',
    }
    t = task.with_user(users['manager'])
    t.write(checklist)
    if booking.room_id._active_checkin_exists():
        # Phòng đang có khách của lượt thuê hiện tại: luồng nghiệp vụ chặn đóng công việc
        # dọn của quá khứ, nên ghi thẳng để dữ liệu lịch sử vẫn nhất quán.
        BaseModel.write(task, dict(checklist, state='done', completed_at=fields.Datetime.now(),
                                   completed_by=users['manager'].id))
        booking._mark_housekeeping_done()
        return task
    t.action_start()
    t.action_done()
    return task


def run_section_a():
    marker = 'seed_demo_hospitality'
    print('[A] Khách hàng, phiếu thuê, thanh toán ...')

    guests = []
    for idx in range(GUEST_TARGET):
        guests.append(seed('guest_%02d' % idx, 'res.partner', {
            'name': '%s %s %s' % (RNG.choice(GUEST_LAST), RNG.choice(GUEST_MID), RNG.choice(GUEST_FIRST)),
            'phone': '09%08d' % RNG.randint(0, 99999999),
            'email': 'seed.guest%02d@hoaphuong.example' % idx,
            'street': '%d Lê Lợi' % RNG.randint(1, 240),
            'city': RNG.choice(['Quận 1', 'Quận 3', 'Quận 5', 'Bình Thạnh', 'Phú Nhuận']),
            'customer_rank': 1,
            'homestay_id_card': '0%011d' % RNG.randint(0, 99999999999),
        }))

    start_date = TODAY - timedelta(days=175)
    end_date = TODAY + timedelta(days=21)
    touched = 0
    skipped = 0
    future_count = 0
    per_room_target = max(20, int(round(float(BOOKING_TARGET) / len(rooms))) + 1)
    room_plan = []
    for room in rooms:
        existing = env['homestay.booking'].sudo().search_count([('room_id', '=', room.id)])
        if existing >= 15:
            continue
        room_plan.append((room, max(per_room_target - existing, 10)))
    if not room_plan:
        print('[A] Mọi phòng đã có dữ liệu; bỏ qua (đã seed trước đó).')
        set_marker(marker)
        return
    for room_i, (room, room_quota) in enumerate(room_plan):
        room_created = 0
        cursor = start_date + timedelta(days=RNG.randint(0, 12) + room_i)
        seq = 0
        while cursor < end_date:
            seq += 1
            key = 'booking_%s_%02d' % (room.code.replace(' ', '').replace('Đ', 'D').lower(), seq)
            nights = RNG.choices([1, 2, 3, 4], weights=[3, 4, 2, 1])[0]
            checkin_raw = datetime.combine(cursor, time(RNG.choice([13, 14, 15, 16])))
            checkout_raw = datetime.combine(cursor + timedelta(days=nights), time(RNG.choice([10, 11, 12])))
            checkin_dt = fields.Datetime.to_datetime(checkin_raw)
            checkout_dt = fields.Datetime.to_datetime(checkout_raw)
            guest = guests[touched % len(guests)]

            if checkin_dt <= NOW <= checkout_dt:
                target = 'checkin'
            elif checkin_dt > NOW:
                future_count += 1
                target = 'draft' if future_count % 5 == 0 else 'confirmed'
            elif RNG.random() < 0.07:
                target = 'cancelled'
            elif RNG.random() < 0.16:
                target = 'checkout'
            else:
                target = 'done'

            cursor = cursor + timedelta(days=nights + RNG.randint(2, 6))
            if env.ref('pentabug_seed.' + key, raise_if_not_found=False):
                continue
            if room_created >= room_quota:
                break
            room_created += 1
            touched += 1

            conflict = env['homestay.booking'].sudo().search_count([
                ('room_id', '=', room.id),
                ('state', 'in', ('confirmed', 'checkin')),
                ('occupied_from', '<', checkout_dt),
                ('planned_checkout_datetime', '>', checkin_dt),
            ], limit=1)
            if conflict:
                skipped += 1
                continue

            def build(target=target, guest=guest, room=room, key=key,
                      checkin_dt=checkin_dt, checkout_dt=checkout_dt):
                booking = seed(key, 'homestay.booking', {
                    'partner_id': guest.id,
                    'guest_name': guest.name,
                    'guest_phone': guest.phone,
                    'guest_id_card': guest.homestay_id_card,
                    'room_id': room.id,
                    'pricing_type': 'overnight',
                    'planned_checkin_datetime': checkin_dt,
                    'planned_checkout_datetime': checkout_dt,
                }, company_bound=False)

                if target == 'draft':
                    return booking

                add_service_lines(booking)
                total = booking.total_amount
                if target == 'cancelled':
                    booking.sudo()._transition({
                        'state': 'cancelled',
                        'cancel_reason': RNG.choice(CANCEL_REASONS),
                    })
                    return booking

                booking.sudo()._transition({'state': 'confirmed'})
                deposit = round(total * RNG.choice([0.3, 0.5]) / 1000.0) * 1000.0
                make_payment(booking, deposit, checkin_dt - timedelta(days=RNG.randint(1, 5)), 'deposit')
                if target == 'confirmed':
                    return booking

                booking.sudo()._transition({
                    'state': 'checkin',
                    'actual_checkin_datetime': checkin_dt + timedelta(minutes=RNG.randint(0, 45)),
                })
                if target == 'checkin':
                    return booking

                booking.sudo()._transition({
                    'state': 'checkout',
                    'actual_checkout_datetime': checkout_dt + timedelta(minutes=RNG.randint(-20, 25)),
                })
                if target == 'checkout':
                    env['homestay.housekeeping'].sudo().create({'booking_id': booking.id})
                    return booking

                handle_housekeeping(booking)
                balance = total - booking.amount_paid
                if booking.currency_id.compare_amounts(balance, 0) > 0:
                    make_payment(booking, balance, checkout_dt + timedelta(hours=2), 'payment')
                booking.sudo()._transition({'state': 'done'})
                return booking

            guarded('phieu thue %s (%s)' % (key, target), build)

    print('[A] Đã xử lý %d phiếu thuê mới cho %d phòng, bỏ qua %d khung giờ trùng lịch có sẵn.'
          % (touched, len(room_plan), skipped))
    set_marker(marker)


def run_section_b():
    marker = 'seed_demo_service_ops'
    if has_marker(marker):
        print('[B] Bỏ qua: đã seed trước đó.')
        return
    print('[B] Dọn phòng, khiếu nại, bảo trì ...')

    hk_done = 0
    todo_tasks = env['homestay.housekeeping'].sudo().search([
        ('company_id', '=', company.id), ('state', '=', 'todo'),
    ], order='id desc')
    for task in todo_tasks[3:]:
        if guarded('don phong %s' % task.booking_id.name,
                   lambda t=task: handle_housekeeping(t.booking_id)):
            hk_done += 1

    hk_progress = 0
    for task in env['homestay.housekeeping'].sudo().search([
        ('state', '=', 'todo'), ('company_id', '=', company.id),
    ], order='id desc', limit=2):
        def progress(task=task):
            t = task.with_user(users['manager'])
            t.write({'checklist_bed': True, 'note': '[SEED] Đang dọn ca chiều'})
            t.action_start()
            return t
        if guarded('bat dau don %s' % task.booking_id.name, progress):
            hk_progress += 1
    print('[B] Dọn phòng: hoàn tất %d, đang dọn %d' % (hk_done, hk_progress))

    candidates = env['homestay.booking'].sudo().search([
        ('company_id', '=', company.id), ('state', 'in', ('done', 'checkin')),
        ('partner_id', '!=', False),
    ], order='planned_checkin_datetime desc', limit=COMPLAINT_TOTAL)
    made = 0
    for idx, booking in enumerate(candidates):
        category, department, text = COMPLAINT_TEXTS[idx % len(COMPLAINT_TEXTS)]
        state = ['new', 'assigned', 'in_progress', 'resolved', 'closed'][idx % 5]
        blocking = idx % 9 == 3

        def build(booking=booking, category=category, department=department, text=text,
                  state=state, blocking=blocking, idx=idx):
            ticket = env['homestay.complaint'].sudo().with_user(users['reception']).create({
                'ticket_type': 'complaint',
                'booking_id': booking.id,
                'partner_id': booking.partner_id.id,
                'room_id': booking.room_id.id,
                'category': category,
                'department': department,
                'description': '[SEED] ' + text,
                'priority': ['0', '1', '2'][idx % 3],
                'severity': 'high' if blocking else 'low',
                'blocks_room': blocking,
                'deadline': NOW + timedelta(days=2),
                'cost_amount': 0,
                'assigned_user_id': users.get(department, users['reception']).id,
            })
            t = ticket.with_user(users['manager'])
            if state in ('assigned', 'in_progress', 'resolved', 'closed'):
                t.action_assign()
            if state in ('in_progress', 'resolved', 'closed'):
                t.action_start()
            if state in ('resolved', 'closed'):
                t.resolution = '[SEED] Đã xử lý và xác nhận với khách.'
                t.action_resolve()
            if state == 'closed':
                t.action_close()
            return ticket
        if guarded('khieu nai %s' % booking.name, build):
            made += 1

    busy_room_ids = set(env['homestay.booking'].sudo().search([
        ('company_id', '=', company.id), ('state', 'in', ('confirmed', 'checkin')),
    ]).mapped('room_id').ids)
    pending_hk_room_ids = set(env['homestay.housekeeping'].sudo().search([
        ('company_id', '=', company.id), ('state', '!=', 'done'),
        ('booking_id.state', '=', 'checkout'),
    ]).mapped('room_id').ids)
    quiet_rooms = rooms.filtered(lambda r: r.id not in busy_room_ids and r.id not in pending_hk_room_ids) or rooms
    quiet_rooms = list(quiet_rooms)
    made_maint = 0
    for idx in range(MAINTENANCE_TOTAL):
        room = quiet_rooms[idx % len(quiet_rooms)]
        category, text = MAINTENANCE_TEXTS[idx % len(MAINTENANCE_TEXTS)]
        state = ['new', 'assigned', 'in_progress', 'resolved', 'closed'][idx % 5]
        blocking = idx == 0

        def build(room=room, category=category, text=text, state=state, blocking=blocking, idx=idx):
            ticket = env['homestay.complaint'].sudo().with_user(users['housekeeping']).create({
                'ticket_type': 'maintenance',
                'room_id': room.id,
                'category': category,
                'department': 'maintenance',
                'description': '[SEED] ' + text,
                'priority': ['0', '1', '2'][idx % 3],
                'severity': 'high' if blocking else 'low',
                'blocks_room': blocking,
                'deadline': NOW + timedelta(days=3),
                'cost_amount': RNG.choice([0, 150000, 320000, 750000]),
                'assigned_user_id': users['maintenance'].id,
            })
            t = ticket.with_user(users['manager'])
            if state in ('assigned', 'in_progress', 'resolved', 'closed'):
                t.action_assign()
            if state in ('in_progress', 'resolved', 'closed'):
                t.action_start()
            if state in ('resolved', 'closed'):
                t.resolution = '[SEED] Kỹ thuật đã khắc phục, nghiệm thu đạt.'
                t.action_resolve()
            if state == 'closed':
                t.action_close()
            return ticket
        if guarded('bao tri %s' % room.code, build):
            made_maint += 1
    print('[B] Khiếu nại: %d, bảo trì: %d' % (made, made_maint))
    if not FAILURES:
        set_marker(marker)


def set_stock(product, qty, location=None):
    loc = location or stock_loc
    quant = env['stock.quant'].with_user(users['keeper']).with_company(company).with_context(
        inventory_mode=True,
    ).create({'product_id': product.id, 'location_id': loc.id, 'inventory_quantity': qty})
    quant.action_apply_inventory()


def inspect_receipt(picking, ref):
    p = picking.with_user(users['keeper'])
    p.write({
        'homestay_delivery_ref': ref,
        'homestay_delivery_date': TODAY,
        'homestay_supplier_followup': '[SEED] Theo dõi giao bù nếu thiếu',
    })
    for move in p.move_ids:
        move.write({
            'homestay_delivered_qty': move.product_uom_qty,
            'homestay_accepted_qty': move.product_uom_qty,
            'homestay_inspection_note': '[SEED] Kiểm tra quy cách đạt',
        })
    p.action_homestay_inspect()
    return p


def validate_picking(picking):
    p = picking.with_user(users['keeper'])
    action = p.button_validate()
    if isinstance(action, dict) and action.get('res_model') == 'stock.backorder.confirmation':
        wizard = env[action['res_model']].with_user(users['keeper']).with_context(**action['context']).create({})
        wizard.process()
    return p


def run_section_c():
    marker = 'seed_demo_procurement'
    if has_marker(marker):
        print('[C] Bỏ qua: đã seed trước đó.')
        return
    print('[C] Đề xuất mua, RFQ/PO, nhập kho, hóa đơn NCC ...')

    plan = [
        ('draft', item_water, 50),
        ('warehouse_check', item_towel, 20),
        ('warehouse_check', item_amenity, 60),
        ('to_approve', item_water, 120),
        ('approved', item_towel, 30),
        ('po_created', item_amenity, 80),
        ('po_created', item_water, 60),
        ('rejected', item_water, 200),
    ]
    prs = []
    for idx, (target, product, qty) in enumerate(plan):
        def build(idx=idx, target=target, product=product, qty=qty):
            pr = env['homestay.purchase.request'].with_user(users['housekeeping']).with_company(company).create({
                'warehouse_id': warehouse.id,
                'request_date': TODAY - timedelta(days=20 - idx * 2),
                'needed_date': TODAY + timedelta(days=5 + idx),
                'reason': '[SEED] Bổ sung vật tư buồng phòng đợt %d' % (idx + 1),
                'line_ids': [Command.create({
                    'product_id': product.id,
                    'uom_id': product.uom_id.id,
                    'qty_requested': qty,
                    'vendor_id': supplier.id,
                    'estimated_unit_price': product.standard_price,
                    'note': '[SEED]',
                })],
            })
            if target == 'draft':
                return pr
            pr.action_submit_warehouse()
            if target == 'warehouse_check':
                return pr
            pr.with_user(users['keeper']).action_warehouse_confirm()
            if target == 'to_approve':
                return pr
            if target == 'rejected':
                pr.with_user(users['manager']).reject_reason = '[SEED] Vượt ngân sách tháng này'
                pr.with_user(users['manager']).action_reject()
                return pr
            pr.with_user(users['manager']).action_approve()
            if target == 'approved':
                return pr
            pr.with_user(users['manager']).action_create_po()
            return pr
        pr = guarded('PR %d (%s)' % (idx + 1, target), build)
        if pr:
            prs.append(pr)

    po_done = 0
    receipts = 0
    for pr in prs:
        for po in pr.sudo().purchase_order_ids:
            order = guarded('xac nhan PO %s' % po.name, lambda o=po: o.with_user(users['manager']).button_confirm() and o)
            if not order:
                continue
            po_done += 1
            if po_done > 2:
                continue
            for picking in order.picking_ids:
                def receive(picking=picking, po_index=po_done):
                    inspect_receipt(picking, 'PG-SEED-%02d' % po_index)
                    validate_picking(picking)
                    return picking
                if guarded('nhap kho %s' % picking.name, receive):
                    receipts += 1

            def make_bill(order=order, po_index=po_done):
                bill = env['account.move'].with_user(users['accountant']).with_company(company).create({
                    'move_type': 'in_invoice',
                    'partner_id': order.partner_id.id,
                    'currency_id': company.currency_id.id,
                    'invoice_date': TODAY - timedelta(days=po_index),
                    'ref': 'HD-SEED-%03d' % po_index,
                    'invoice_origin': order.name,
                    'invoice_line_ids': [Command.create({
                        'product_id': line.product_id.id,
                        'name': line.name,
                        'quantity': line.product_qty,
                        'price_unit': line.price_unit,
                        'purchase_line_id': line.id,
                    }) for line in order.order_line],
                })
                bill.action_post()
                return bill
            guarded('hoa don NCC %s' % order.name, make_bill)

    print('[C] PR: %d, PO xác nhận: %d, phiếu nhập: %d' % (len(prs), po_done, receipts))
    if not FAILURES:
        set_marker(marker)


def run_section_d():
    marker = 'seed_demo_inventory'
    if has_marker(marker):
        print('[D] Bỏ qua: đã seed trước đó.')
        return
    print('[D] Yêu cầu xuất kho, kiểm kê, hóa đơn AR ...')

    set_stock(item_water, 260, stock_loc)
    set_stock(item_towel, 90, stock_loc)
    set_stock(item_amenity, 140, stock_loc)
    dest = minibar_loc or stock_loc

    def build_issue(target, product, qty):
        sr = env['homestay.stock.request'].with_user(users['housekeeping']).with_company(company).create({
            'warehouse_id': warehouse.id,
            'issue_type': 'minibar' if dest != stock_loc else 'consumption',
            'source_location_id': stock_loc.id,
            'dest_location_id': dest.id,
            'department': 'housekeeping',
            'line_ids': [Command.create({
                'product_id': product.id, 'uom_id': product.uom_id.id,
                'qty_requested': qty, 'note': '[SEED]',
            })],
        })
        if target == 'draft':
            return sr
        sr.action_submit()
        if target == 'warehouse_review':
            return sr
        sr.with_user(users['keeper']).action_check_availability()
        if target == 'shortage':
            return sr
        if target == 'cancelled':
            sr.cancel_reason = '[SEED] Hủy do đổi kế hoạch buồng phòng'
            sr.action_cancel()
            return sr
        sr.with_user(users['keeper']).action_issue_full()
        picking = sr.sudo().picking_ids.with_user(users['keeper'])
        picking.action_homestay_prepare_issue()
        sr.with_user(users['housekeeping']).action_confirm_handover()
        picking.button_validate()
        return sr

    issue_plan = [
        ('draft', item_water, 12),
        ('warehouse_review', item_towel, 8),
        ('checked', item_amenity, 20),
        ('shortage', item_water, 5000),
        ('cancelled', item_water, 10),
        ('done', item_water, 24),
        ('done', item_towel, 6),
        ('done', item_amenity, 18),
    ]
    issued = 0
    for idx, (target, product, qty) in enumerate(issue_plan):
        if guarded('YCXK %d (%s)' % (idx + 1, target), lambda t=target, p=product, q=qty: build_issue(t, p, q)):
            issued += 1

    counter_group = env.ref('homestay_inventory_ops.group_inventory_counter')
    counters = []
    for idx in range(2):
        counters.append(seed('counter_%d' % idx, 'res.users', {
            'name': '[SEED] Kiểm đếm viên %d' % (idx + 1),
            'login': 'seed.counter%d@hoaphuong.example' % (idx + 1),
            'email': 'seed.counter%d@hoaphuong.example' % (idx + 1),
            'company_id': company.id,
            'company_ids': [Command.set([company.id])],
            'groups_id': [Command.set([env.ref('base.group_user').id, counter_group.id])],
        }))
    counters = env['res.users'].browse([c.id for c in counters])

    sessions = 0
    for idx, target in enumerate(['draft', 'planned', 'done']):
        def build_count(target=target, idx=idx):
            session = env['homestay.inventory.count'].with_user(users['manager']).with_company(company).create({
                'warehouse_id': warehouse.id,
                'location_id': stock_loc.id,
                'planned_at': NOW - timedelta(days=30 - idx * 12),
                'counter_a_id': counters[0].id,
                'counter_b_id': counters[1].id,
                'line_ids': [Command.create({'product_id': product.id})
                             for product in (item_water, item_towel, item_amenity)],
            })
            if target == 'draft':
                return session
            session.action_publish_plan()
            if target == 'planned':
                return session

            session.with_user(users['keeper']).action_start_count()
            for who in counters:
                mine = session.sudo().entry_ids.filtered(
                    lambda entry, who=who: entry.counter_id == who and entry.round_no == session.round_no
                )
                for entry in mine:
                    line = session.sudo().line_ids.filtered(lambda l, e=entry: l.product_id == e.product_id)
                    counted = max(line.cutoff_qty - 1, 0) if line.product_id == item_water else line.cutoff_qty
                    entry.with_user(who).write({'quantity': counted, 'entered': True})
                session.with_user(who).action_submit_count()
            for line in session.sudo().line_ids:
                if line.difference:
                    line.with_user(users['keeper']).write({'explanation': '[SEED] Hao hụt khi kiểm đếm'})
            session.with_user(users['keeper']).action_submit_report()
            session.with_user(users['manager']).action_approve()
            session.with_user(users['manager']).action_apply()
            return session
        if guarded('kiem ke %d (%s)' % (idx + 1, target), build_count):
            sessions += 1

    invoices = 0
    done_bookings = env['homestay.booking'].sudo().search([
        ('company_id', '=', company.id), ('state', '=', 'done'),
    ], order='actual_checkout_datetime desc', limit=AR_INVOICE_TOTAL)
    for booking in done_bookings:
        def make_invoice(booking=booking):
            if booking.sudo().invoice_ids.filtered(lambda m: m.state != 'cancel'):
                return None
            booking.sudo().invoice_product_id = room_product.id
            booking.sudo()._transition({'state': 'checkout'})
            booking.with_user(users['accountant']).action_create_invoice()
            invoice = booking.sudo().invoice_ids.filtered(lambda m: m.state != 'cancel')[:1]
            invoice.action_post()
            booking.with_user(users['accountant']).action_sync_receipts()
            booking.sudo()._transition({'state': 'done'})
            return invoice
        if guarded('hoa don AR %s' % booking.name, make_invoice):
            invoices += 1

    print('[D] YCXK: %d, phiên kiểm kê: %d, hóa đơn AR: %d' % (issued, sessions, invoices))
    if not FAILURES:
        set_marker(marker)


def finalize_rooms():
    print('[...] Đồng bộ trạng thái phòng ...')
    for room in rooms:
        def refresh(room=room):
            room.invalidate_recordset(['state'])
            blocking = env['homestay.complaint'].sudo().search_count([
                ('room_id', '=', room.id), ('state', 'not in', ('resolved', 'closed')),
                '|', ('blocks_room', '=', True), ('severity', '=', 'high'),
            ], limit=1)
            pending_tasks = env['homestay.housekeeping'].sudo().search([
                ('room_id', '=', room.id), ('state', 'in', ('todo', 'in_progress')),
            ])
            active = env['homestay.booking'].sudo().search_count([
                ('room_id', '=', room.id), ('state', 'in', ('checked_in', 'checkin')),
            ], limit=1)
            reserved = env['homestay.booking'].sudo().search_count([
                ('room_id', '=', room.id), ('state', '=', 'confirmed'),
                ('planned_checkout_datetime', '>', NOW),
            ], limit=1)
            target = (
                'occupied' if active
                else 'maintenance' if blocking
                else 'cleaning' if pending_tasks.filtered(lambda task: task.state == 'in_progress')
                else 'to_clean' if pending_tasks
                else 'reserved' if reserved
                else 'available'
            )

            if room.state == target:
                return room.state
            if room.state == 'maintenance' and target != 'maintenance' and target != 'occupied':
                return room.state
            room._set_operational_state(target)
            return target
        guarded('trang thai %s' % room.code, refresh)


for code, fn in (('A', run_section_a), ('B', run_section_b), ('C', run_section_c), ('D', run_section_d)):
    if code in SECTIONS:
        before = len(FAILURES)
        fn()
        if len(FAILURES) > before:
            print('[CANH BAO] Phần %s có %d lỗi; xem danh sách cuối.' % (code, len(FAILURES) - before))

finalize_rooms()
env.flush_all()

summary = {
    'khach hang': env['res.partner'].search_count([('customer_rank', '>', 0), '|', ('company_id', '=', company.id), ('company_id', '=', False)]),
    'phieu thue': env['homestay.booking'].search_count([('company_id', '=', company.id)]),
    'don phong': env['homestay.housekeeping'].search_count([('company_id', '=', company.id)]),
    'khieu nai': env['homestay.complaint'].search_count([('company_id', '=', company.id), ('ticket_type', '=', 'complaint')]),
    'bao tri': env['homestay.complaint'].search_count([('company_id', '=', company.id), ('ticket_type', '=', 'maintenance')]),
    'de xuat mua': env['homestay.purchase.request'].search_count([('company_id', '=', company.id)]),
    'don mua': env['purchase.order'].search_count([('company_id', '=', company.id)]),
    'phieu kho': env['stock.picking'].search_count([('company_id', '=', company.id)]),
    'yeu cau xuat': env['homestay.stock.request'].search_count([('company_id', '=', company.id)]),
    'phien kiem ke': env['homestay.inventory.count'].search_count([('company_id', '=', company.id)]),
    'hoa don': env['account.move'].search_count([('company_id', '=', company.id), ('move_type', 'in', ('out_invoice', 'in_invoice'))]),
}
print('=== TONG HOP SAU SEED ===')
for key, value in summary.items():
    print('  %-16s %s' % (key, value))

print('=== PHIEU THUE THEO TRANG THAI ===')
for state in ('draft', 'confirmed', 'checkin', 'checkout', 'done', 'cancelled'):
    print('  %-10s %s' % (state, env['homestay.booking'].search_count([
        ('company_id', '=', company.id), ('state', '=', state)])))
rooms.invalidate_recordset()
print('=== PHONG ===')
for room in rooms:
    print('  %-10s %-10s %s' % (room.code, room.state, room.price_per_night))

if FAILURES:
    print('=== %d LOI CAN XU LY ===' % len(FAILURES))
    for line in FAILURES[:40]:
        print('  - %s' % line)
else:
    print('=== Không có lỗi trong các bước đã chạy ===')

if COMMIT and not FAILURES:
    env.cr.commit()
    print('=== DA LUU (SEED_COMMIT=1) ===')
else:
    env.cr.rollback()
    if COMMIT:
        print('=== KHONG LUU vi con loi; da rollback ===')
    else:
        print('=== DRY-RUN: da rollback, chua ghi du lieu ===')
