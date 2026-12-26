from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError


class HomestayCashHandover(models.Model):
    _name = 'homestay.cash.handover'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Bảng kê chốt ca / Phiếu nộp quỹ tiền mặt'
    _order = 'shift_date desc, id desc'
    _check_company_auto = True

    name = fields.Char(
        string='Mã bảng kê', required=True, copy=False, readonly=True, default='New', index=True,
    )
    company_id = fields.Many2one(
        'res.company', string='Công ty', required=True, default=lambda self: self.env.company,
    )
    currency_id = fields.Many2one(
        'res.currency', related='company_id.currency_id', store=True, readonly=True,
    )
    shift_date = fields.Date(
        string='Ngày chốt ca', required=True, default=fields.Date.context_today, tracking=True,
    )
    shift_name = fields.Selection(
        [
            ('morning', 'Ca sáng'),
            ('afternoon', 'Ca chiều'),
            ('night', 'Ca đêm'),
        ],
        string='Ca làm việc', required=True, default='morning', tracking=True,
    )
    journal_id = fields.Many2one(
        'account.journal', string='Sổ quỹ tiền mặt', required=True, check_company=True,
        domain="[('type', '=', 'cash'), ('company_id', '=', company_id)]",
        default=lambda self: self._default_cash_journal(),
    )
    receptionist_id = fields.Many2one(
        'res.users', string='Lễ tân bàn giao', required=True, readonly=True,
        default=lambda self: self.env.user,
    )
    include_all_cashiers = fields.Boolean(
        string='Gom toàn bộ sổ quỹ (Quản lý/Kế toán)', default=False, tracking=True,
        help='Chỉ Quản lý hoặc Kế toán được phép bật để gom khoản thu tiền mặt của tất cả nhân viên trên sổ quỹ này.',
    )
    accountant_id = fields.Many2one(
        'res.users', string='Kế toán nhận quỹ', readonly=True, copy=False,
    )
    reconciled_at = fields.Datetime(
        string='Thời điểm đối soát', readonly=True, copy=False,
    )
    payment_ids = fields.Many2many(
        'account.payment',
        'homestay_cash_handover_payment_rel',
        'handover_id',
        'payment_id',
        string='Các khoản thu tiền mặt trong ca',
        domain="[('company_id', '=', company_id), ('journal_id', '=', journal_id), ('payment_type', '=', 'inbound'), ('state', '=', 'in_process'), ('is_matched', '=', False), ('homestay_handover_id', '=', False)]",
    )
    expected_amount = fields.Monetary(
        string='Tổng theo hệ thống', compute='_compute_amounts', store=True, currency_field='currency_id',
    )
    actual_amount = fields.Monetary(
        string='Tiền mặt thực nộp', currency_field='currency_id', tracking=True,
    )
    difference_amount = fields.Monetary(
        string='Chênh lệch (Thực nộp - Hệ thống)', compute='_compute_amounts', store=True, currency_field='currency_id',
    )
    has_discrepancy = fields.Boolean(
        string='Có chênh lệch quỹ', compute='_compute_amounts', store=True,
    )
    discrepancy_note = fields.Text(
        string='Giải trình chênh lệch quỹ', tracking=True,
        help='Bắt buộc nhập khi Tiền mặt thực nộp khác Tổng theo hệ thống.',
    )
    prior_unsettled_count = fields.Integer(
        string='Số khoản tồn từ ca trước', compute='_compute_prior_unsettled', compute_sudo=True,
    )
    prior_unsettled_amount = fields.Monetary(
        string='Tổng tiền tồn ca trước', compute='_compute_prior_unsettled', compute_sudo=True,
        currency_field='currency_id',
    )
    state = fields.Selection(
        [
            ('draft', 'Nháp'),
            ('submitted', 'Chờ Kế toán nhận quỹ'),
            ('reconciled', 'Đã đối soát quỹ'),
            ('cancelled', 'Đã hủy'),
        ],
        string='Trạng thái', required=True, default='draft', copy=False, index=True, tracking=True,
    )
    statement_id = fields.Many2one(
        'account.bank.statement', string='Bảng kê quỹ (Statement)', readonly=True, copy=False,
    )
    note = fields.Text(string='Ghi chú')

    @api.model
    def _default_cash_journal(self):
        return self.env['account.journal'].search([
            ('company_id', '=', self.env.company.id), ('type', '=', 'cash'),
        ], order='id asc', limit=1)

    def _is_manager_or_accountant(self):
        if self.env.su:
            return True
        user = self.env.user
        return (
            user.has_group('homestay_booking.group_homestay_accountant')
            or user.has_group('homestay_booking.group_homestay_manager')
        )

    @api.depends('payment_ids.amount', 'actual_amount', 'currency_id')
    def _compute_amounts(self):
        for rec in self:
            expected = sum(rec.payment_ids.mapped('amount'))
            diff = rec.actual_amount - expected
            rec.expected_amount = expected
            rec.difference_amount = diff
            currency = rec.currency_id or rec.company_id.currency_id
            rec.has_discrepancy = bool(currency and currency.compare_amounts(diff, 0) != 0)

    @api.depends('company_id', 'journal_id', 'shift_date', 'payment_ids')
    def _compute_prior_unsettled(self):
        Payment = self.env['account.payment'].sudo()
        for rec in self:
            if not (rec.company_id and rec.journal_id and rec.shift_date):
                rec.prior_unsettled_count = 0
                rec.prior_unsettled_amount = 0.0
                continue
            domain = [
                ('company_id', '=', rec.company_id.id),
                ('journal_id', '=', rec.journal_id.id),
                ('payment_type', '=', 'inbound'),
                ('state', '=', 'in_process'),
                ('is_matched', '=', False),
                ('homestay_handover_id', '=', False),
                ('date', '<', rec.shift_date),
            ]
            if rec.payment_ids:
                domain.append(('id', 'not in', rec.payment_ids.ids))
            prior = Payment.search(domain)
            rec.prior_unsettled_count = len(prior)
            rec.prior_unsettled_amount = sum(prior.mapped('amount'))

    @api.model_create_multi
    def create(self, vals_list):
        seq = self.env['ir.sequence']
        for vals in vals_list:
            if vals.get('include_all_cashiers') and not self._is_manager_or_accountant():
                raise AccessError(_('Chỉ Quản lý hoặc Kế toán được phép bật tùy chọn gom toàn bộ sổ quỹ.'))
            if vals.get('name', 'New') == 'New':
                vals['name'] = seq.next_by_code('homestay.cash.handover') or 'New'
            vals['state'] = 'draft'
            vals['receptionist_id'] = self.env.uid
        return super().create(vals_list)

    def write(self, vals):
        if any(rec.state == 'reconciled' for rec in self):
            raise UserError(_('Bảng kê đã đối soát quỹ không thể chỉnh sửa.'))
        if {'state', 'accountant_id', 'reconciled_at', 'statement_id'} & vals.keys() and not self.env.su:
            raise AccessError(_('Hãy dùng nút nghiệp vụ để chuyển trạng thái bảng kê nộp quỹ.'))
        if vals.get('include_all_cashiers') and not self._is_manager_or_accountant():
            raise AccessError(_('Chỉ Quản lý hoặc Kế toán được phép bật tùy chọn gom toàn bộ sổ quỹ.'))
        return super().write(vals)

    def action_load_cash_payments(self):
        self.ensure_one()
        if self.state != 'draft':
            raise UserError(_('Chỉ nạp khoản thu khi bảng kê ở trạng thái Nháp.'))
        if not (
            self.env.user.has_group('homestay_booking.group_homestay_reception')
            or self.env.user.has_group('homestay_booking.group_homestay_manager')
            or self.env.user.has_group('homestay_booking.group_homestay_accountant')
        ):
            raise AccessError(_('Bạn không có quyền lập bảng kê chốt ca.'))
        if self.include_all_cashiers and not self._is_manager_or_accountant():
            raise AccessError(_('Chỉ Quản lý hoặc Kế toán được phép gom toàn bộ sổ quỹ.'))
        domain = [
            ('company_id', '=', self.company_id.id),
            ('journal_id', '=', self.journal_id.id),
            ('payment_type', '=', 'inbound'),
            ('state', '=', 'in_process'),
            ('is_matched', '=', False),
            ('homestay_handover_id', '=', False),
        ]
        if not self.include_all_cashiers:
            domain.append(('create_uid', '=', self.receptionist_id.id))
        payments = self.env['account.payment'].search(domain, order='date asc, id asc')
        super().write({
            'payment_ids': [(6, 0, payments.ids)],
            'actual_amount': sum(payments.mapped('amount')),
        })
        return True

    def action_submit(self):
        self.ensure_one()
        if not (
            self.env.user.has_group('homestay_booking.group_homestay_reception')
            or self.env.user.has_group('homestay_booking.group_homestay_manager')
        ):
            raise AccessError(_('Chỉ Lễ tân hoặc Quản lý được nộp bảng kê chốt ca.'))
        if self.state != 'draft':
            raise UserError(_('Chỉ bảng kê Nháp mới được gửi Kế toán.'))
        if not self.payment_ids:
            raise UserError(_('Hãy nạp ít nhất một khoản thu tiền mặt trước khi gửi nộp quỹ.'))
        invalid = self.payment_ids.filtered(
            lambda p: p.payment_type != 'inbound' or p.journal_id != self.journal_id
            or p.state != 'in_process' or p.is_matched
        )
        if invalid:
            raise UserError(_('Bảng kê chứa khoản thu không hợp lệ hoặc đã đối soát: %s') % ', '.join(invalid.mapped('name')))
        already_linked = self.payment_ids.filtered(
            lambda p: p.homestay_handover_id and p.homestay_handover_id != self
        )
        if already_linked:
            raise UserError(_('Khoản thu đã thuộc bảng kê khác: %s') % ', '.join(already_linked.mapped('name')))
        if self.currency_id.compare_amounts(self.actual_amount, 0) < 0:
            raise UserError(_('Số tiền mặt thực nộp không được âm.'))
        has_diff = self.currency_id.compare_amounts(self.actual_amount, self.expected_amount) != 0
        if has_diff and not (self.discrepancy_note or '').strip():
            raise UserError(_(
                'Có chênh lệch quỹ (%s ₫). Bắt buộc nhập Giải trình chênh lệch quỹ trước khi nộp cho Kế toán.'
            ) % f'{self.difference_amount:,.0f}')
        self.payment_ids.sudo().write({'homestay_handover_id': self.id})
        super().write({'state': 'submitted'})
        body = _('Lễ tân đã nộp bảng kê chốt ca %s: hệ thống %s, thực nộp %s.') % (
            self.name, f'{self.expected_amount:,.0f}', f'{self.actual_amount:,.0f}',
        )
        if has_diff:
            body += _(' Chênh lệch: %s. Giải trình: %s') % (
                f'{self.difference_amount:,.0f}', self.discrepancy_note.strip(),
            )
        self.sudo().with_context(mail_notify_force_send=False).message_post(body=body)
        return True

    def action_return_to_draft(self):
        self.ensure_one()
        if not self._is_manager_or_accountant():
            raise AccessError(_('Chỉ Kế toán hoặc Quản lý mới được trả lại bảng kê cho Lễ tân.'))
        if self.state != 'submitted':
            raise UserError(_('Chỉ trả lại được bảng kê đang chờ nhận quỹ.'))
        reason = (self.discrepancy_note or self.note or '').strip()
        if not reason:
            raise UserError(_('Vui lòng nhập lý do/giải trình vào ô "Giải trình chênh lệch quỹ" trước khi trả lại Lễ tân.'))
        linked = self.payment_ids.filtered(lambda p: p.homestay_handover_id == self)
        if linked:
            linked.sudo().write({'homestay_handover_id': False})
        super().write({'state': 'draft'})
        self.sudo().with_context(mail_notify_force_send=False).message_post(
            body=_('Đã trả lại bảng kê %s cho Lễ tân kiểm tra lại. Lý do: %s') % (self.name, reason)
        )
        return True

    def action_reconcile_handover(self):
        self.ensure_one()
        if not self._is_manager_or_accountant():
            raise AccessError(_('Chỉ Kế toán hoặc Quản lý mới được xác nhận nhận quỹ và đối soát bảng kê tiền mặt.'))
        if self.state != 'submitted':
            raise UserError(_('Chỉ bảng kê đang chờ Kế toán nhận quỹ mới được đối soát.'))
        has_diff = self.currency_id.compare_amounts(self.actual_amount, self.expected_amount) != 0
        if has_diff and not (self.discrepancy_note or '').strip():
            raise UserError(_(
                'Tiền mặt thực nộp (%s) không khớp tổng hệ thống (%s). '
                'Vui lòng nhập "Giải trình chênh lệch quỹ" để xác nhận đối soát hoặc bấm "Trả lại Lễ tân kiểm tra".'
            ) % (f'{self.actual_amount:,.0f}', f'{self.expected_amount:,.0f}'))
        is_accountant = self.env.su or self.env.user.has_group('homestay_booking.group_homestay_accountant')
        env_stmt = self.env if is_accountant else self.env(su=True)
        statement = env_stmt['account.bank.statement'].with_company(self.company_id).create({
            'name': self.name,
            'journal_id': self.journal_id.id,
            'date': self.shift_date,
        })
        for payment in self.payment_ids:
            pay_rec = payment if is_accountant else payment.sudo()
            pay_rec._homestay_reconcile_with_statement(
                self.shift_date,
                f'{self.name} - {payment.name}',
                statement=statement,
            )
        super().write({
            'state': 'reconciled',
            'accountant_id': self.env.uid,
            'reconciled_at': fields.Datetime.now(),
            'statement_id': statement.id,
        })
        body = _('Đã nhận quỹ và đối soát bảng kê %s (Statement: %s).') % (self.name, statement.name)
        if has_diff:
            body += _(' Ghi nhận chênh lệch: %s (Thực nộp %s / Hệ thống %s). Giải trình: %s') % (
                f'{self.difference_amount:,.0f}', f'{self.actual_amount:,.0f}',
                f'{self.expected_amount:,.0f}', self.discrepancy_note.strip(),
            )
        self.sudo().with_context(mail_notify_force_send=False).message_post(body=body)
        return True

    def action_cancel(self):
        self.ensure_one()
        if self.state == 'reconciled':
            raise UserError(_('Không thể hủy bảng kê đã đối soát quỹ.'))
        if self.state == 'draft':
            if not (
                self.env.user.has_group('homestay_booking.group_homestay_reception')
                or self.env.user.has_group('homestay_booking.group_homestay_manager')
            ):
                raise AccessError(_('Bạn không có quyền hủy bảng kê Nháp này.'))
        elif self.state == 'submitted':
            if not (
                self.env.user.has_group('homestay_booking.group_homestay_accountant')
                or self.env.user.has_group('homestay_booking.group_homestay_manager')
            ):
                raise AccessError(_('Chỉ Kế toán hoặc Quản lý được hủy/trả lại bảng kê đã nộp.'))
        linked = self.payment_ids.filtered(lambda p: p.homestay_handover_id == self)
        if linked:
            linked.sudo().write({'homestay_handover_id': False})
        super().write({'state': 'cancelled'})
        return True
