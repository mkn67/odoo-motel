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
    invoice_count = fields.Integer(compute='_compute_invoice_count', compute_sudo=True)

    @api.depends('invoice_ids')
    def _compute_invoice_count(self):
        for booking in self:
            booking.invoice_count = len(booking.invoice_ids.filtered(lambda inv: inv.move_type == 'out_invoice'))

    financial_state = fields.Selection([
        ('no_invoice', 'Chưa lập hóa đơn'),
        ('draft', 'Hóa đơn nháp'),
        ('pending_receipts', 'Còn khoản thu chờ đối soát'),
        ('open', 'Còn công nợ'),
        ('in_payment', 'Chờ đối soát quỹ/NH'),
        ('settled', 'Đã thanh toán & đối soát'),
        ('needs_review', 'Cần kế toán kiểm tra'),
        ('no_charge', 'Không phát sinh tiền'),
    ], string='Tình trạng tài chính', compute='_compute_financial_state', compute_sudo=True)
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

    def _receipts_to_reconcile(self):
        self.ensure_one()
        refunds = self.payment_ids.filtered(lambda item: item.payment_type == 'refund')
        return self.payment_ids - refunds - refunds.refund_of_id

    @api.depends(
        'payment_ids.amount', 'payment_ids.payment_type', 'payment_ids.account_payment_id',
        'invoice_ids.state', 'invoice_ids.move_type', 'invoice_ids.amount_total', 'invoice_ids.amount_residual',
    )
    def _compute_payment_totals(self):
        for booking in self:
            refunds = booking.payment_ids.filtered(lambda payment: payment.payment_type == 'refund')
            refunded = sum(refunds.mapped('amount'))
            booking.deposit = sum(
                booking.payment_ids.filtered(lambda item: item.payment_type == 'deposit').mapped('amount')
            ) - refunded
            unlinked_payments = (booking.payment_ids - refunds).filtered(lambda p: not p.account_payment_id)
            unlinked_refunds = refunds.filtered(lambda p: not p.account_payment_id)
            unlinked_paid = sum(unlinked_payments.mapped('amount')) - sum(unlinked_refunds.mapped('amount'))
            posted_invoices = booking.invoice_ids.filtered(
                lambda inv: inv.move_type == 'out_invoice' and inv.state == 'posted'
            )
            invoice_paid = sum(inv.amount_total - inv.amount_residual for inv in posted_invoices)
            booking.amount_paid = max(0.0, unlinked_paid + invoice_paid)

    @api.depends('total_amount', 'amount_paid', 'invoice_ids.state', 'invoice_ids.amount_residual',
                 'invoice_ids.payment_state', 'payment_ids.account_payment_id', 'payment_ids.refund_of_id')
    def _compute_financial_state(self):
        for booking in self:
            invoices = booking.invoice_ids.filtered(
                lambda inv: inv.move_type == 'out_invoice' and inv.state != 'cancel'
            )
            if not invoices:
                booking.financial_state = 'no_charge' if all(booking.currency_id.is_zero(amount) for amount in (
                    booking.total_amount, booking.amount_paid,
                )) else 'no_invoice'
            elif len(invoices) != 1 or invoices.payment_state == 'reversed':
                booking.financial_state = 'needs_review'
            elif invoices.state == 'draft':
                booking.financial_state = 'draft'
            elif invoices.payment_state == 'paid':
                booking.financial_state = 'settled'
            elif invoices.payment_state == 'in_payment':
                booking.financial_state = 'in_payment'
            elif booking._receipts_to_reconcile().filtered(lambda item: not item.account_payment_id):
                booking.financial_state = 'pending_receipts'
            elif not booking.currency_id.is_zero(invoices.amount_residual):
                booking.financial_state = 'open'
            else:
                booking.financial_state = 'settled'

    def _check_financial_completion(self):
        self.ensure_one()
        invoices = self.invoice_ids.filtered(
            lambda invoice: invoice.move_type == 'out_invoice' and invoice.state != 'cancel'
        )
        if len(invoices) != 1:
            raise UserError(_('Cần đúng một hóa đơn bán đã xác nhận trước khi hoàn tất phiếu.'))
        invoice = invoices[0]
        if invoice.state != 'posted':
            raise UserError(_('Hãy xác nhận hóa đơn bán trước khi hoàn tất phiếu.'))
        if (
            invoice.payment_state not in ('in_payment', 'paid')
            or not invoice.currency_id.is_zero(invoice.amount_residual)
        ):
            raise UserError(_('Cần thu đủ 100% số dư hóa đơn trước khi hoàn tất phiếu.'))

    def _get_default_invoice_product(self):
        self.ensure_one()
        if self.invoice_product_id:
            return self.invoice_product_id
        param = self.env['ir.config_parameter'].sudo().get_param('homestay_account.default_room_product_id')
        if param and str(param).isdigit():
            product = self.env['product.product'].sudo().with_company(self.company_id).browse(int(param)).exists()
            if product and product.sale_ok:
                return product
        product = self.env['product.product'].sudo().with_company(self.company_id).search([
            ('sale_ok', '=', True),
            ('type', '=', 'service'),
            '|', ('company_id', '=', False), ('company_id', '=', self.company_id.id),
        ], order='company_id desc, id asc', limit=1)
        if not product:
            raise UserError(_('Chưa cấu hình sản phẩm dịch vụ phòng để lập hóa đơn bán.'))
        return product

    def _ensure_invoice_partner(self):
        self.ensure_one()
        if self.partner_id:
            return self.partner_id
        Partner = self.env['res.partner'].sudo().with_company(self.company_id)
        domain = [('name', '=', self.guest_name)]
        if (self.guest_phone or '').strip():
            domain = ['|', ('phone', '=', self.guest_phone.strip()), ('mobile', '=', self.guest_phone.strip()),
                      ('name', '=', self.guest_name)]
        partner = Partner.search(domain, limit=1)
        if not partner:
            partner = Partner.create({
                'name': self.guest_name,
                'phone': self.guest_phone or False,
                'company_id': self.company_id.id,
            })
        super(HomestayBooking, self.sudo()).write({'partner_id': partner.id})
        return partner

    def _prepare_checkout_invoice_lines(self, product):
        self.ensure_one()
        lines = []
        if self.billing_units > 0 and self.room_rate >= 0:
            lines.append((0, 0, {
                'product_id': product.id,
                'name': _('Tiền phòng %s') % self.room_id.display_name,
                'quantity': self.billing_units,
                'price_unit': self.room_rate,
            }))
        for line in self.service_line_ids:
            line_product = line.service_id.invoice_product_id or product
            lines.append((0, 0, {
                'product_id': line_product.id,
                'name': line.name,
                'quantity': line.quantity,
                'price_unit': line.unit_price,
            }))
        return lines

    def _create_draft_checkout_invoice(self):
        """Tạo Hóa đơn bán nháp (state='draft') sau khi Check-out. KHÔNG BAO GIỜ tự action_post()."""
        self.ensure_one()
        existing = self.env['account.move'].sudo().search([
            ('homestay_booking_id', '=', self.id),
            ('move_type', '=', 'out_invoice'),
            ('state', '!=', 'cancel'),
        ], limit=1)
        if existing:
            return existing
        partner = self._ensure_invoice_partner()
        product = self._get_default_invoice_product()
        if not self.invoice_product_id:
            super(HomestayBooking, self.sudo()).write({'invoice_product_id': product.id})
        lines = self._prepare_checkout_invoice_lines(product)
        if not lines:
            return self.env['account.move']
        invoice = self.env['account.move'].sudo().with_company(self.company_id).create({
            'move_type': 'out_invoice',
            'partner_id': partner.id,
            'company_id': self.company_id.id,
            'currency_id': self.currency_id.id,
            'homestay_booking_id': self.id,
            'invoice_origin': self.name,
            'invoice_date': fields.Date.context_today(self),
            'invoice_line_ids': lines,
        })
        return invoice

    def _sync_draft_invoice(self):
        """Đồng bộ lại dòng tiền phòng + phụ phí sang Hóa đơn bán nếu vẫn đang ở draft."""
        for booking in self:
            if booking.state not in ('checkout',):
                continue
            draft_invoices = self.env['account.move'].sudo().search([
                ('homestay_booking_id', '=', booking.id),
                ('move_type', '=', 'out_invoice'),
                ('state', '=', 'draft'),
            ])
            if len(draft_invoices) != 1:
                continue
            product = booking._get_default_invoice_product()
            lines = booking._prepare_checkout_invoice_lines(product)
            if lines:
                draft_invoices.with_company(booking.company_id).write({
                    'invoice_line_ids': [(5, 0, 0)] + lines,
                })

    def _is_paid_for_housekeeping_notify(self):
        self.ensure_one()
        invoices = self.invoice_ids.filtered(
            lambda inv: inv.move_type == 'out_invoice' and inv.state != 'cancel'
        )
        if not invoices:
            return self.currency_id.is_zero(self.total_amount) or super()._is_paid_for_housekeeping_notify()
        if len(invoices) == 1 and invoices.state == 'posted':
            return (
                invoices.payment_state in ('in_payment', 'paid')
                and invoices.currency_id.is_zero(invoices.amount_residual)
            )
        if all(inv.state == 'draft' for inv in invoices):
            return self.currency_id.compare_amounts(self.balance_due, 0) <= 0
        return False

    def action_checkout(self):
        result = super().action_checkout()
        for booking in self:
            booking._compute_amounts()
            booking._sync_draft_invoice()
            if booking.currency_id.compare_amounts(booking.total_amount, 0) > 0:
                booking._create_draft_checkout_invoice()
            booking._try_notify_housekeeping_cleaning()
        return result

    def action_create_invoice(self):
        self.ensure_one()
        self.check_access('read')
        if not (
            self.env.user.has_group('homestay_booking.group_homestay_reception')
            or self.env.user.has_group('homestay_booking.group_homestay_accountant')
            or self.env.user.has_group('homestay_booking.group_homestay_manager')
        ):
            raise AccessError(_('Chỉ lễ tân, kế toán hoặc quản lý được lập hóa đơn nháp.'))
        if self.state not in ('checkout', 'done'):
            raise UserError(_('Chỉ lập hóa đơn sau khi khách trả phòng.'))
        self._lock_financials()
        existing = self.env['account.move'].sudo().search([
            ('homestay_booking_id', '=', self.id),
            ('move_type', '=', 'out_invoice'),
            ('state', '!=', 'cancel'),
        ], limit=1)
        if existing:
            return {
                'type': 'ir.actions.act_window', 'res_model': 'account.move',
                'res_id': existing.id, 'view_mode': 'form', 'target': 'current',
            }
        invoice = self._create_draft_checkout_invoice()
        if not invoice:
            raise UserError(_('Phiếu không có dòng tiền phòng hoặc phụ phí để lập hóa đơn.'))
        return {
            'type': 'ir.actions.act_window', 'res_model': 'account.move',
            'res_id': invoice.id, 'view_mode': 'form', 'target': 'current',
        }

    def action_view_booking_invoices(self):
        self.ensure_one()
        self.check_access('read')
        self.env['account.move'].check_access('read')
        invoices = self.invoice_ids.filtered(lambda inv: inv.move_type == 'out_invoice')
        if len(invoices) == 1:
            return {
                'name': _('Hóa đơn của phiếu thuê'), 'type': 'ir.actions.act_window',
                'res_model': 'account.move', 'res_id': invoices.id,
                'view_mode': 'form', 'target': 'current',
            }
        return {
            'name': _('Hóa đơn của phiếu thuê'), 'type': 'ir.actions.act_window',
            'res_model': 'account.move', 'view_mode': 'list,form',
            'domain': [('id', 'in', invoices.ids)], 'context': {'create': False},
        }

    def action_sync_receipts(self):
        """Post recorded booking receipts to the posted customer invoice."""
        self.ensure_one()
        self.check_access('read')
        if not (self.env.user.has_group('homestay_booking.group_homestay_reception')
                or self.env.user.has_group('homestay_booking.group_homestay_accountant')
                or self.env.user.has_group('homestay_booking.group_homestay_manager')):
            raise AccessError(_('Bạn không có quyền ghi nhận khoản thu lên hóa đơn.'))
        self._lock_financials()
        invoices = self.env['account.move'].search([
            ('homestay_booking_id', '=', self.id), ('move_type', '=', 'out_invoice'),
            ('state', '=', 'posted'),
        ])
        if len(invoices) != 1:
            raise UserError(_('Cần đúng một hóa đơn khách hàng đã xác nhận để đối soát.'))
        invoice = invoices[0]
        receipts = self._receipts_to_reconcile().sorted(key=lambda item: (item.payment_datetime, item.id))
        pending = receipts.filtered(lambda item: not item.account_payment_id)
        if not pending:
            raise UserError(_('Không có khoản thu nào chờ đối soát.'))
        expected_residual = invoice.amount_total - sum(receipts.filtered('account_payment_id').mapped('amount'))
        if self.currency_id.compare_amounts(invoice.amount_residual, expected_residual):
            raise UserError(_('Số dư hóa đơn đã thay đổi ngoài hệ thống nhà nghỉ. Hãy đối chiếu thủ công trước.'))
        if self.currency_id.compare_amounts(sum(pending.mapped('amount')), invoice.amount_residual) > 0:
            raise UserError(_('Khoản thu vượt số dư hóa đơn. Hãy xử lý tiền thừa trước.'))
        for receipt in pending:
            journal_type = 'cash' if receipt.method == 'cash' else 'bank'
            statement = receipt._homestay_reference_statement_line()
            journal_model = self.env['account.journal'].with_company(self.company_id)
            journals = journal_model.browse(statement.journal_id.id) if statement else journal_model.search([
                ('company_id', '=', self.company_id.id), ('type', '=', journal_type),
            ])
            if len(journals) != 1 or len(journals.inbound_payment_method_line_ids) != 1:
                raise UserError(_('Cần đúng một sổ %s và một phương thức thu để đối soát tự động.') % journal_type)
            wizard = self.env['account.payment.register'].sudo().with_company(self.company_id).with_context(
                active_model='account.move',
                active_ids=invoice.ids,
                _homestay_skip_auto_done=True,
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
            super(HomestayPayment, receipt.sudo()).write({'account_payment_id': payments.id})
        self._try_notify_housekeeping_cleaning()
        self._try_auto_done()
        return True

    def action_done(self):
        for booking in self.filtered(lambda b: b.state == 'checkout'):
            invoices = self.env['account.move'].sudo().search([
                ('homestay_booking_id', '=', booking.id),
                ('move_type', '=', 'out_invoice'),
                ('state', '=', 'posted'),
            ])
            if len(invoices) == 1:
                inv = invoices[0]
                pending = booking._receipts_to_reconcile().filtered(lambda p: not p.account_payment_id)
                if pending and booking.currency_id.compare_amounts(sum(pending.mapped('amount')), inv.amount_residual) <= 0:
                    booking.with_context(_homestay_skip_auto_done=True).action_sync_receipts()
        return super().action_done()

    def action_open_checkout_payment(self):
        self.ensure_one()
        self.check_access('read')
        if not (
            self.env.user.has_group('homestay_booking.group_homestay_reception')
            or self.env.user.has_group('homestay_booking.group_homestay_manager')
        ):
            raise AccessError(_('Chỉ lễ tân hoặc quản lý được ghi nhận thanh toán trả phòng.'))
        if self.state != 'checkout':
            raise UserError(_('Chỉ ghi nhận thanh toán sau khi khách trả phòng.'))

        self._compute_amounts()
        self._sync_draft_invoice()
        invoice = self.env['account.move'].sudo().search([
            ('homestay_booking_id', '=', self.id),
            ('move_type', '=', 'out_invoice'),
            ('state', '!=', 'cancel'),
        ], limit=1)
        if not invoice:
            invoice = self._create_draft_checkout_invoice()
        if not invoice:
            raise UserError(_('Phiếu không có dòng tiền phòng hoặc phụ phí để lập hóa đơn.'))
        if invoice.state == 'draft':
            return {
                'name': _('Rà soát và xác nhận hóa đơn trả phòng'),
                'type': 'ir.actions.act_window',
                'res_model': 'account.move',
                'res_id': invoice.id,
                'view_mode': 'form',
                'target': 'current',
            }
        if invoice.state != 'posted':
            raise UserError(_('Hóa đơn chưa được xác nhận. Hãy nhờ kế toán kiểm tra hóa đơn.'))

        pending_receipts = self._receipts_to_reconcile().filtered(
            lambda payment: not payment.account_payment_id
        )
        if pending_receipts:
            self.action_sync_receipts()

        if self.currency_id.compare_amounts(self.balance_due, 0) <= 0:
            return {
                'name': _('Hóa đơn của phiếu thuê'),
                'type': 'ir.actions.act_window',
                'res_model': 'account.move',
                'res_id': invoice.id,
                'view_mode': 'form',
                'target': 'current',
            }
        return {
            'name': _('Ghi nhận tiền trả phòng'),
            'type': 'ir.actions.act_window',
            'res_model': 'homestay.payment.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_booking_id': self.id,
                'default_payment_type': 'payment',
            },
        }

    def _check_uninvoiced(self):
        # Chỉ chặn khi hóa đơn bán ĐÃ GHI SỔ (posted). Nếu còn draft thì cho sửa phụ phí và tự đồng bộ.
        if self.env['account.move'].sudo().search_count([
            ('homestay_booking_id', 'in', self.ids),
            ('move_type', '=', 'out_invoice'),
            ('state', '=', 'posted'),
        ], limit=1):
            raise UserError(_('Hóa đơn bán đã được xác nhận (posted). Không thể thay đổi dịch vụ/phụ phí.'))


class HomestayService(models.Model):
    _inherit = 'homestay.service'
    _check_company_auto = True

    invoice_product_id = fields.Many2one(
        'product.product', string='Sản phẩm trên hóa đơn', check_company=True,
        domain="[('sale_ok', '=', True), '|', ('company_id', '=', False), ('company_id', '=', company_id)]",
    )


class HomestayServiceLine(models.Model):
    _inherit = 'homestay.service.line'

    def write(self, vals):
        self.mapped('booking_id')._check_uninvoiced()
        result = super().write(vals)
        bookings = self.mapped('booking_id')
        bookings._check_uninvoiced()
        bookings._sync_draft_invoice()
        return result

    def unlink(self):
        bookings = self.mapped('booking_id')
        bookings._check_uninvoiced()
        result = super().unlink()
        bookings._sync_draft_invoice()
        return result

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        bookings = records.mapped('booking_id')
        bookings._check_uninvoiced()
        bookings._sync_draft_invoice()
        return records


class HomestayPaymentWizard(models.TransientModel):
    _inherit = 'homestay.payment.wizard'

    def action_confirm_payment(self):
        result = super().action_confirm_payment()
        for wizard in self:
            if wizard.booking_id.state == 'checkout':
                wizard.booking_id.action_sync_receipts()
        return result


class HomestayPayment(models.Model):
    _inherit = 'homestay.payment'

    account_payment_id = fields.Many2one(
        'account.payment', string='Thanh toán Odoo', copy=False, readonly=True,
        ondelete='restrict', index=True,
    )

    def _homestay_reference_statement_line(self):
        self.ensure_one()
        return self.env['account.bank.statement.line']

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


class HomestayComplaint(models.Model):
    _inherit = 'homestay.complaint'

    def action_view_invoices(self):
        self.ensure_one()
        self.check_access('read')
        self.env['account.move'].check_access('read')
        self.booking_id.check_access('read')
        return {
            'name': _('Hóa đơn của lượt thuê'), 'type': 'ir.actions.act_window', 'res_model': 'account.move',
            'view_mode': 'list,form', 'domain': [('id', 'in', self.booking_id.invoice_ids.ids)],
            'context': {'create': False},
        }
