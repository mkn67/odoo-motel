"""Thiết lập dịch vụ Web Push Notification & Discuss Inbox chuẩn Odoo 18 (idempotent).

Chạy qua `odoo shell`:
    odoo shell -c /etc/odoo/odoo.conf --no-http -d neondb ... < scripts/setup_odoo_push_service.py
"""
import os

COMMIT = os.environ.get('PUSH_COMMIT', '1') == '1'
PUBLIC_BASE_URL = os.environ.get('PUSH_BASE_URL', 'https://70-153-136-111.sslip.io').rstrip('/')

ICP = env['ir.config_parameter'].sudo()
print('=== SETUP ODOO 18 WEB PUSH SERVICE ===')

# 1. Đảm bảo web.base.url dùng HTTPS (bắt buộc cho Service Worker & Web Push API)
current_url = ICP.get_param('web.base.url') or ''
if not current_url.startswith('https://'):
    ICP.set_param('web.base.url', PUBLIC_BASE_URL)
    print(f'[SETUP] Cập nhật web.base.url -> {PUBLIC_BASE_URL}')
else:
    print(f'[OK] web.base.url = {current_url} (freeze={ICP.get_param("web.base.url.freeze")})')

# 2. Sinh / kiểm tra cặp khóa VAPID bằng API chuẩn Odoo 18 (mail.push.device)
PushDevice = env['mail.push.device'].sudo()
vapid_public = PushDevice.get_web_push_vapid_public_key()
vapid_private = ICP.get_param('mail.web_push_vapid_private_key')
if not vapid_public or not vapid_private:
    raise RuntimeError('Không thể khởi tạo cặp khóa VAPID cho Odoo 18 Web Push.')
print(f'[OK] VAPID public key đã sẵn sàng (len={len(vapid_public)})')
print(f'[OK] VAPID private key đã sẵn sàng (len={len(vapid_private)})')

# 3. Đảm bảo cron gửi Web Push đang hoạt động
cron = env['ir.cron'].sudo().with_context(active_test=False).search([
    ('model_id.model', '=', 'mail.push'),
], limit=1)
if not cron:
    print('[WARN] Không tìm thấy ir.cron cho model mail.push')
else:
    if not cron.active:
        cron.active = True
        print(f'[SETUP] Đã bật ir.cron #{cron.id}: {cron.name}')
    else:
        print(f'[OK] ir.cron #{cron.id} ({cron.name}) đang active=True')

# 4. Đảm bảo nhân viên Buồng phòng nhận thông báo qua Inbox / Discuss (không gửi email .invalid)
hk_group = env.ref('homestay_booking.group_homestay_housekeeping', raise_if_not_found=False)
if hk_group:
    for user in hk_group.sudo().users.filtered('active'):
        if user.notification_type != 'inbox':
            old_type = user.notification_type
            user.notification_type = 'inbox'
            print(f'[SETUP] User {user.login}: notification_type {old_type} -> inbox')
        else:
            print(f'[OK] User {user.login}: notification_type = inbox')

# 5. Đảm bảo có thể đọc được số thiết bị đã đăng ký push
device_count = PushDevice.search_count([])
print(f'[INFO] Số thiết bị trình duyệt đã đăng ký Web Push (mail.push.device): {device_count}')
if device_count == 0:
    print('[NOTE] Nhân viên Buồng phòng cần đăng nhập HTTPS và bấm Allow Notifications trên trình duyệt để đăng ký thiết bị.')

if COMMIT:
    env.cr.commit()
    print('=== ĐÃ LƯU CẤU HÌNH WEB PUSH SERVICE ===')
else:
    env.cr.rollback()
    print('=== DRY-RUN: ĐÃ ROLLBACK ===')
