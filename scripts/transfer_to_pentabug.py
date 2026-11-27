"""Chuyển dữ liệu nhà nghỉ sang công ty Pentabug trong Odoo shell."""

company = env['res.company'].browse(3).exists()
old_company = env['res.company'].browse(1).exists()
if not company or company.name != 'Pentabug' or company.currency_id.name != 'VND':
    raise ValueError('Công ty 3 phải là Pentabug dùng VND. Không thực hiện chuyển.')
if not old_company or old_company.name != 'My Company (San Francisco)':
    raise ValueError('Công ty nguồn đã thay đổi. Không thực hiện chuyển.')

bookings = env['homestay.booking'].search([('company_id', '=', old_company.id)], limit=1)
if bookings:
    raise ValueError('Công ty nguồn đã có phiếu thuê. Cần kiểm tra trước khi chuyển.')

rooms = env['homestay.room'].with_context(active_test=False).search([('company_id', '=', old_company.id)])
services = env['homestay.service'].with_context(active_test=False).search([('company_id', '=', old_company.id)])
websites = env['website'].search([('company_id', '=', old_company.id)])
admin = env.ref('base.user_admin')
manager_group = env.ref('homestay_booking.group_homestay_manager')
shell_user = env.user
already_manager = manager_group in shell_user.groups_id

try:
    if not already_manager:
        shell_user.write({'groups_id': [(4, manager_group.id)]})
    admin.write({'company_ids': [(4, company.id)]})
    rooms.write({'company_id': company.id})
    services.write({'company_id': company.id})
    websites.write({'company_id': company.id})
    admin.write({'company_id': company.id})
    if not already_manager:
        shell_user.write({'groups_id': [(3, manager_group.id)]})
    env.flush_all()
    print('Đã chuyển %s phòng, %s dịch vụ và %s website sang Pentabug.' % (
        len(rooms), len(services), len(websites)))
    print('Đã đặt Pentabug làm công ty mặc định của admin.')
    env.cr.commit()
except Exception:
    env.cr.rollback()
    raise
