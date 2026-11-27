from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError


class AccountMove(models.Model):
    _inherit = 'account.move'

    homestay_booking_id = fields.Many2one(
        'homestay.booking', string='Phiếu thuê', copy=False, ondelete='restrict', index=True,
        check_company=True,
    )


class HomestayBooking(models.Model):
    _inherit = 'homestay.booking'

    invoice_ids = fields.One2many('account.move', 'homestay_booking_id', string='Hóa đơn')
    invoice_product_id = fields.Many2one(
        'product.product', string='Sản phẩm lập hóa đơn',
        domain="[('sale_ok', '=', True), ('type', '=', 'service'), '|', ('company_id', '=', False), ('company_id', '=', company_id)]",
        help='Chọn sản phẩm dịch vụ có tài khoản doanh thu và thuế phù hợp.',
        check_company=True,
    )

    def write(self, vals):
        user = self.env.user
        if (not self.env.su and user.has_group('homestay_booking.group_homestay_accountant')
                and not user.has_group('homestay_booking.group_homestay_reception')
                and set(vals) - {'invoice_product_id'}):
            raise AccessError(_('Kế toán chỉ được chọn sản phẩm lập hóa đơn trên phiếu.'))
        return super().write(vals)

    def action_create_invoice(self):
        self.ensure_one()
        if not (self.env.user.has_group('homestay_booking.group_homestay_accountant')
                or self.env.user.has_group('homestay_booking.group_homestay_manager')):
            raise AccessError(_('Chỉ kế toán hoặc quản lý được tạo hóa đơn.'))
        if self.state not in ('checkout', 'done'):
            raise UserError(_('Chỉ lập hóa đơn sau khi khách trả phòng.'))
        if not self.partner_id:
            raise UserError(_('Hãy chọn khách hàng trên phiếu thuê trước khi lập hóa đơn.'))
        if not self.invoice_product_id:
            raise UserError(_('Hãy chọn sản phẩm dịch vụ dùng để lập hóa đơn.'))
        # Serialize concurrent requests so one booking cannot create two active invoices.
        self.env.cr.execute('UPDATE homestay_booking SET id = id WHERE id = %s RETURNING id', [self.id])
        existing = self.env['account.move'].search([
            ('homestay_booking_id', '=', self.id), ('move_type', '=', 'out_invoice'),
            ('state', '!=', 'cancel'),
        ], limit=1)
        if existing:
            raise UserError(_('Phiếu đã có hóa đơn chưa hủy: %s') % existing.display_name)
        if self.currency_id.compare_amounts(self.amount_paid, self.total_amount) > 0:
            raise UserError(_('Khoản thu vượt tổng phiếu. Hãy xử lý tiền thừa trước khi lập hóa đơn.'))
        product = self.invoice_product_id
        lines = [(0, 0, {'product_id': product.id, 'name': _('Tiền phòng %s') % self.room_id.display_name,
                         'quantity': self.billing_units, 'price_unit': self.room_rate})]
        for line in self.service_line_ids:
            lines.append((0, 0, {'product_id': product.id, 'name': line.name,
                                  'quantity': line.quantity, 'price_unit': line.unit_price}))
        invoice = self.env['account.move'].with_company(self.company_id).create({
            'move_type': 'out_invoice', 'partner_id': self.partner_id.id,
            'company_id': self.company_id.id, 'currency_id': self.currency_id.id,
            'homestay_booking_id': self.id, 'invoice_origin': self.name,
            'invoice_line_ids': lines,
        })
        if self.currency_id.compare_amounts(invoice.amount_total, self.total_amount):
            raise UserError(_('Tổng hóa đơn khác tổng phiếu thuê. Kiểm tra cấu hình thuế của sản phẩm trước khi tiếp tục.'))
        return {'type': 'ir.actions.act_window', 'res_model': 'account.move',
                'res_id': invoice.id, 'view_mode': 'form', 'target': 'current'}

    def action_sync_receipts(self):
        """Ghi các khoản đã thu vào hóa đơn đã ghi sổ bằng wizard Odoo."""
        self.ensure_one()
        if not (self.env.user.has_group('homestay_booking.group_homestay_accountant')
                or self.env.user.has_group('homestay_booking.group_homestay_manager')):
            raise AccessError(_('Chỉ kế toán hoặc quản lý được đối soát khoản thu.'))
        self.env.cr.execute('UPDATE homestay_booking SET id = id WHERE id = %s RETURNING id', [self.id])
        invoices = self.env['account.move'].search([
            ('homestay_booking_id', '=', self.id), ('move_type', '=', 'out_invoice'),
            ('state', '=', 'posted'),
        ])
        if len(invoices) != 1:
            raise UserError(_('Cần đúng một hóa đơn khách hàng đã xác nhận để đối soát.'))
        invoice = invoices[0]
        receipts = self.payment_ids.sorted(key=lambda item: (item.payment_datetime, item.id))
        pending = receipts.filtered(lambda item: not item.account_payment_id)
        if not pending:
            raise UserError(_('Không có khoản thu nào chờ đối soát.'))
        # Do not create a second payment when someone has registered one directly.
        expected_residual = invoice.amount_total - sum(receipts.filtered('account_payment_id').mapped('amount'))
        if self.currency_id.compare_amounts(invoice.amount_residual, expected_residual):
            raise UserError(_('Số dư hóa đơn đã thay đổi ngoài hệ thống nhà nghỉ. Hãy đối chiếu thủ công trước.'))
        if self.currency_id.compare_amounts(sum(pending.mapped('amount')), invoice.amount_residual) > 0:
            raise UserError(_('Khoản thu vượt số dư hóa đơn. Hãy xử lý tiền thừa trước.'))
        for receipt in pending:
            journal_type = 'cash' if receipt.method == 'cash' else 'bank'
            journals = self.env['account.journal'].with_company(self.company_id).search([
                ('company_id', '=', self.company_id.id), ('type', '=', journal_type),
            ])
            if len(journals) != 1 or len(journals.inbound_payment_method_line_ids) != 1:
                raise UserError(_('Cần đúng một sổ %s và một phương thức thu để đối soát tự động.') % journal_type)
            wizard = self.env['account.payment.register'].with_company(self.company_id).with_context(
                active_model='account.move', active_ids=invoice.ids,
            ).create({
                'journal_id': journals.id, 'amount': receipt.amount,
                'payment_date': fields.Datetime.context_timestamp(receipt, receipt.payment_datetime).date(),
                'payment_method_line_id': journals.inbound_payment_method_line_ids.id,
            })
            previous_residual = invoice.amount_residual
            payments = wizard._create_payments()
            invoice.invalidate_recordset(['amount_residual'])
            if len(payments) != 1 or self.currency_id.compare_amounts(
                    previous_residual - invoice.amount_residual, receipt.amount):
                raise UserError(_('Odoo chưa cấn trừ đúng khoản thu. Kiểm tra cấu hình sổ và tài khoản trung gian.'))
            # The accountant may read receipts but cannot edit them generally.
            super(HomestayPayment, receipt.sudo()).write({'account_payment_id': payments.id})
        return True

    def _check_uninvoiced(self):
        # Only check whether an invoice exists; the caller does not need
        # permission to read accounting entries or their contents.
        if self.env['account.move'].sudo().search_count([
            ('homestay_booking_id', 'in', self.ids),
            ('move_type', '=', 'out_invoice'), ('state', '!=', 'cancel'),
        ], limit=1):
            raise UserError(_('Phiếu đã có hóa đơn. Hãy xử lý hóa đơn trước khi thay đổi dịch vụ.'))


class HomestayServiceLine(models.Model):
    _inherit = 'homestay.service.line'

    def write(self, vals):
        self.mapped('booking_id')._check_uninvoiced()
        result = super().write(vals)
        self.mapped('booking_id')._check_uninvoiced()
        return result

    def unlink(self):
        self.mapped('booking_id')._check_uninvoiced()
        return super().unlink()

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records.mapped('booking_id')._check_uninvoiced()
        return records


class HomestayPayment(models.Model):
    _inherit = 'homestay.payment'

    account_payment_id = fields.Many2one(
        'account.payment', string='Thanh toán Odoo', copy=False, readonly=True,
        ondelete='restrict', index=True,
    )

    @api.model_create_multi
    def create(self, vals_list):
        if any(vals.get('account_payment_id') for vals in vals_list):
            raise UserError(_('Không thể gắn chứng từ thanh toán thủ công.'))
        return super().create(vals_list)

    def write(self, vals):
        if 'account_payment_id' in vals or self.filtered('account_payment_id'):
            raise UserError(_('Khoản thu đã đối soát không thể sửa trực tiếp. Hãy xử lý chứng từ kế toán trước.'))
        return super().write(vals)

    def unlink(self):
        if self.filtered('account_payment_id'):
            raise UserError(_('Không thể xóa khoản thu đã đối soát.'))
        return super().unlink()
