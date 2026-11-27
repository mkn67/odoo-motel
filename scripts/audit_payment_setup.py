"""Kiểm tra cấu hình cần cho luồng đối soát; không ghi dữ liệu."""
company = env['res.company'].browse(3).exists()
if not company or company.name != 'Pentabug':
    raise ValueError('Không tìm thấy Pentabug ID 3.')
env = env(context=dict(env.context, allowed_company_ids=[company.id]))
company = env['res.company'].browse(company.id)
print('Công ty: %s | Tiền tệ: %s' % (company.name, company.currency_id.name))
print('Sổ tiền mặt/ngân hàng và phương thức thu:')
journals = env['account.journal'].sudo().with_company(company).search([
    ('company_id', '=', company.id), ('type', 'in', ('bank', 'cash')),
], order='code')
for journal in journals:
    methods = journal.inbound_payment_method_line_ids
    print('  %s | %s | %s | phương thức: %s' % (
        journal.code, journal.name, journal.type,
        ', '.join(methods.mapped('name')) or '(chưa có)'))
if not journals:
    print('  (chưa có sổ tiền mặt/ngân hàng)')
bookings = env['homestay.booking'].sudo().with_company(company).search([('company_id', '=', company.id)])
receipts = env['homestay.payment'].sudo().search([('booking_id.company_id', '=', company.id)])
invoices = env['account.move'].sudo().search([('company_id', '=', company.id), ('move_type', '=', 'out_invoice')])
print('Số phiếu thuê: %s | Số khoản thu nội bộ: %s | Hóa đơn khách hàng: %s' % (
    len(bookings), len(receipts), len(invoices)))
print('Khoản thu theo loại:')
for method in ('cash', 'bank'):
    items = receipts.filtered(lambda p: p.method == method)
    print('  %s: %s khoản' % (method, len(items)))
print('Chỉ kiểm tra cấu hình và số lượng; không tạo, sửa hay đối soát chứng từ.')
