"""Tạo tài khoản demo Pentabug. Chỉ in mật khẩu mới ra stdout một lần."""
import secrets

company = env['res.company'].browse(3).exists()
if not company or company.name != 'Pentabug':
    raise ValueError('Không tìm thấy công ty Pentabug ID 3.')
module = env['ir.module.module'].search([('name', '=', 'homestay_roles'), ('state', '=', 'installed')], limit=1)
if not module:
    raise ValueError('Cần cài homestay_roles trước khi tạo tài khoản.')
roles = [
    ('quanly', 'Quản lý', 'homestay_booking.group_homestay_manager'),
    ('letan', 'Lễ tân', 'homestay_booking.group_homestay_reception'),
    ('buongphong', 'Buồng phòng', 'homestay_booking.group_homestay_housekeeping'),
    ('thukho', 'Thủ kho', 'homestay_booking.group_homestay_warehouse_keeper'),
    ('ketoan', 'Kế toán', 'homestay_booking.group_homestay_accountant'),
]
try:
    for key, label, role in roles:
        login = 'demo.%s@hoaphuong.invalid' % key
        xmlid = 'pentabug_demo_roles.user_' + key
        known = env.ref(xmlid, raise_if_not_found=False)
        if known:
            if known._name != 'res.users' or known.login != login:
                raise ValueError('Mã tài khoản %s không hợp lệ, dừng để kiểm tra.' % key)
            print('%s | %s | Đã tồn tại, không thay đổi mật khẩu hoặc quyền.' % (label, login))
            continue
        if env['res.users'].with_context(active_test=False).search_count([('login', '=', login)]):
            raise ValueError('Tên đăng nhập %s đã được sử dụng; dừng để tránh ghi đè.' % login)
        password = secrets.token_urlsafe(18)
        user = env['res.users'].with_context(no_reset_password=True).create({
            'name': '[DEMO] ' + label, 'login': login, 'email': login, 'password': password,
            'company_id': company.id, 'company_ids': [(6, 0, [company.id])],
            'groups_id': [(6, 0, [env.ref('base.group_user').id, env.ref(role).id])],
        })
        env['ir.model.data'].create({'module': 'pentabug_demo_roles', 'name': 'user_' + key,
                                     'model': 'res.users', 'res_id': user.id, 'noupdate': True})
        print('%s | %s | %s' % (label, login, password))
    env.flush_all()
    env.cr.commit()
    print('Đã tạo xong tài khoản demo. Mật khẩu chỉ xuất một lần, không gửi file này cho người khác.')
except Exception:
    env.cr.rollback()
    raise
