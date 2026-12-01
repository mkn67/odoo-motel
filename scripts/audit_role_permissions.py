"""Thử quyền bằng tài khoản tạm trong một giao dịch rồi rollback; không lưu user."""
from uuid import uuid4

company = env['res.company'].browse(3).exists()
if not company or company.name != 'Pentabug':
    raise ValueError('Không tìm thấy công ty Pentabug ID 3.')
roles = [
    ('Quản lý', 'homestay_booking.group_homestay_manager'),
    ('Lễ tân', 'homestay_booking.group_homestay_reception'),
    ('Buồng phòng', 'homestay_booking.group_homestay_housekeeping'),
    ('Thủ kho', 'homestay_booking.group_homestay_warehouse_keeper'),
    ('Kế toán', 'homestay_booking.group_homestay_accountant'),
]
models = [
    ('Phòng', 'homestay.room'), ('Phiếu thuê', 'homestay.booking'),
    ('Dịch vụ', 'homestay.service'), ('Yêu cầu mua', 'homestay.purchase.request'),
    ('Yêu cầu xuất', 'homestay.stock.request'), ('Kho', 'stock.picking'),
    ('Mua hàng', 'purchase.order'), ('Hóa đơn', 'account.move'),
]
try:
    print('Ký hiệu: Đ = đọc; T = tạo; S = sửa; X = xóa; - = không có quyền ở cấp model.')
    print('Kiểm thử dùng tài khoản tạm, không giữ lại sau khi chạy.')
    for label, xmlid in roles:
        group = env.ref(xmlid)
        user = env['res.users'].with_context(no_reset_password=True).create({
            'name': '[KIỂM THỬ] ' + label,
            'login': 'audit_' + uuid4().hex + '@example.invalid',
            'company_id': company.id,
            'company_ids': [(6, 0, [company.id])],
            'groups_id': [(6, 0, [env.ref('base.group_user').id, group.id])],
        })
        print('\n' + label + ':')
        for model_label, model_name in models:
            model = env[model_name].with_user(user).with_company(company)
            flags = ''.join(letter if model.check_access_rights(op, raise_exception=False) else '-'
                            for letter, op in [('Đ', 'read'), ('T', 'create'), ('S', 'write'), ('X', 'unlink')])
            print('  %-14s %s' % (model_label, flags))
    print('\nĐây là quyền cấp model; chưa chứng minh được quyền theo từng bản ghi hay thao tác trên giao diện.')
finally:
    env.cr.rollback()
    print('Đã rollback các tài khoản kiểm thử.')
