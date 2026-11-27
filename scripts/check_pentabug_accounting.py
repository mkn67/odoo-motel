"""Kiểm tra cấu hình kế toán Pentabug, không ghi dữ liệu."""
company = env['res.company'].browse(3).exists()
if not company or company.name != 'Pentabug':
    raise ValueError('Không tìm thấy công ty Pentabug ID 3.')
env = env(context=dict(env.context, allowed_company_ids=[company.id]))
company = env['res.company'].browse(company.id)
accounts = env['account.account'].sudo().with_company(company)
if 'company_ids' in accounts._fields:
    domain = [('company_ids', 'in', [company.id])]
elif 'company_id' in accounts._fields:
    domain = [('company_id', '=', company.id)]
else:
    domain = None
print('Công ty: %s | Tiền tệ: %s' % (company.name, company.currency_id.name))
print('Gói kế toán: %s' % (company.chart_template or '(chưa có)'))
print('Số tài khoản kế toán: %s' % (accounts.search_count(domain) if domain is not None else 'không xác định'))
for module in env['ir.module.module'].sudo().search([('name', 'in', ['account', 'l10n_vn'])], order='name'):
    print('Module %s: %s' % (module.name, module.state))
journals = env['account.journal'].sudo().with_context(active_test=False).search([('company_id', '=', company.id)], order='type, id')
print('Sổ nhật ký Pentabug:')
for journal in journals:
    print('  %s | %s | %s | %s' % (journal.code, journal.name, journal.type, 'đang dùng' if journal.active else 'đã lưu trữ'))
if not journals:
    print('  (chưa có)')
