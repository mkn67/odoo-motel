"""Bổ sung địa chỉ email giả lập còn trống cho tài khoản demo được tạo bởi dự án."""
roles = ('quanly', 'letan', 'buongphong', 'thukho', 'ketoan')
try:
    changed = []
    for role in roles:
        user = env.ref('pentabug_demo_roles.user_' + role, raise_if_not_found=False)
        if not user:
            continue
        expected = 'demo.%s@hoaphuong.invalid' % role
        if user._name != 'res.users' or user.login != expected:
            raise ValueError('Tài khoản demo %s không khớp, không thay đổi.' % role)
        if not user.email:
            user.write({'email': expected})
            changed.append(role)
    env.cr.commit()
    print('Đã bổ sung email giả lập cho: %s' % (', '.join(changed) or '(không có)'))
    print('Địa chỉ .invalid chỉ phục vụ demo, không nhận hoặc gửi email thật.')
except Exception:
    env.cr.rollback()
    raise
