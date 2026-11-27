"""Áp dụng mẫu kế toán Việt Nam cho công ty Pentabug chưa có kế toán."""
company = env['res.company'].browse(3).exists()
if not company or company.name != 'Pentabug' or company.currency_id.name != 'VND':
    raise ValueError('Cần công ty Pentabug ID 3 dùng VND.')
env = env(context=dict(env.context, allowed_company_ids=[company.id]))
company = env['res.company'].browse(company.id)
if env['ir.module.module'].sudo().search_count([('name', '=', 'l10n_vn'), ('state', '=', 'installed')]) != 1:
    raise ValueError('Module l10n_vn chưa cài xong.')
accounts = env['account.account'].sudo().with_company(company)
if 'company_ids' in accounts._fields:
    account_domain = [('company_ids', 'in', [company.id])]
else:
    account_domain = [('company_id', '=', company.id)]
if company.chart_template or accounts.search_count(account_domain):
    raise ValueError('Pentabug đã có mẫu hoặc tài khoản kế toán; dừng để tránh ghi đè.')
if env['account.move'].sudo().search_count([('company_id', '=', company.id)]):
    raise ValueError('Pentabug đã có chứng từ kế toán; dừng để kiểm tra trước.')
if env['account.journal'].sudo().with_context(active_test=False).search_count([('company_id', '=', company.id)]):
    raise ValueError('Pentabug đã có sổ nhật ký; dừng để kiểm tra trước.')
try:
    env['account.chart.template'].with_company(company).try_loading('vn', company)
    env.flush_all()
    journals = env['account.journal'].sudo().search([('company_id', '=', company.id)])
    types = set(journals.mapped('type'))
    count = accounts.search_count(account_domain)
    if not count or not {'sale', 'purchase'}.issubset(types):
        raise ValueError('Chưa có đủ tài khoản và sổ mua/bán; kiểm tra cấu hình.')
    print('Pentabug: mẫu %s, %s tài khoản.' % (company.chart_template, count))
    for journal in journals:
        print('Sổ: %s | %s | %s' % (journal.code, journal.name, journal.type))
    env.cr.commit()
    print('Hoàn tất cấu hình kế toán Pentabug.')
except Exception:
    env.cr.rollback()
    raise
