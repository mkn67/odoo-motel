import logging
import re
import secrets

import pytz
from urllib.parse import quote

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError


_logger = logging.getLogger(__name__)

DEMO_BANK_BIN = '970436'
DEMO_BANK_ACCOUNT = '0123456789'
DEMO_BANK_ACCOUNT_NAME = 'CONG TY TNHH PENTABUG'
PAYMENT_HOLD_MINUTES = 15


class HomestayBooking(models.Model):
    _inherit = 'homestay.booking'

    _sql_constraints = [
        ('unique_website_statement', 'unique(website_bank_statement_line_id)',
         'Dòng sao kê ngân hàng chỉ được gắn với một phiếu thuê.'),
    ]

    website_request = fields.Boolean(string='Yêu cầu từ website', readonly=True, copy=False)
    website_payment_choice = fields.Selection(
        [('deposit', 'Đặt cọc (cũ)'), ('full', 'Thanh toán toàn bộ tiền phòng (100%)')],
        string='Phương án thanh toán', readonly=True, copy=False, default='full',
    )
    website_deposit_amount = fields.Monetary(
        string='Số tiền đề nghị thanh toán', currency_field='currency_id', readonly=True, copy=False,
    )
    website_hold_until = fields.Datetime(
        string='Hạn thanh toán', readonly=True, copy=False, index=True,
    )
    website_transfer_reported_at = fields.Datetime(string='Khách báo chuyển khoản lúc', readonly=True, copy=False)
    website_demo_payment = fields.Boolean(
        string='Thanh toán mô phỏng', readonly=True, copy=False,
    )
    website_bank_statement_line_id = fields.Many2one(
        'account.bank.statement.line', string='Giao dịch ngân hàng', readonly=True, copy=False,
        check_company=True, ondelete='restrict', groups='homestay_booking.group_homestay_accountant',
    )

    def get_website_hold_deadline_iso(self):
        self.ensure_one()
        if not self.website_hold_until:
            return ''
        utc = pytz.UTC.localize(self.website_hold_until) if self.website_hold_until.tzinfo is None else self.website_hold_until.astimezone(pytz.UTC)
        return utc.strftime('%Y-%m-%dT%H:%M:%SZ')

    def is_website_payment_expired(self):
        self.ensure_one()
        return bool(
            self.website_request
            and not self.website_demo_payment
            and not self.website_bank_statement_line_id
            and self.state in ('draft', 'pending')
            and self.currency_id.is_zero(self.amount_paid)
            and self.website_hold_until
            and fields.Datetime.now() >= self.website_hold_until
        )

    def _expire_single_unpaid_booking(self):
        self.ensure_one()
        booking = self.sudo().with_company(self.company_id)
        if not booking.is_website_payment_expired():
            return False
        booking._lock_rooms()
        booking._lock_financials()
        booking.invalidate_recordset([
            'state', 'website_hold_until', 'website_demo_payment',
            'website_bank_statement_line_id', 'payment_ids', 'amount_paid',
        ])
        if not booking.is_website_payment_expired():
            return False
        booking._transition({
            'state': 'cancelled',
            'cancel_reason': _('Quá thời hạn thanh toán trực tuyến (%s phút).') % PAYMENT_HOLD_MINUTES,
        })
        booking.room_id._refresh_reservation_state()
        booking.with_context(mail_notify_force_send=False).message_post(body=_(
            'Hệ thống tự động hủy phiếu do quá hạn thanh toán trực tuyến (%s phút) và đã giải phóng phòng.'
        ) % PAYMENT_HOLD_MINUTES)
        return True

    @api.model
    def _cron_expire_unpaid_website_bookings(self):
        expired = self.sudo().search([
            ('website_request', '=', True),
            ('website_demo_payment', '=', False),
            ('state', 'in', ('draft', 'pending')),
            ('website_hold_until', '!=', False),
            ('website_hold_until', '<=', fields.Datetime.now()),
        ])
        count = 0
        for booking in expired:
            if booking._expire_single_unpaid_booking():
                count += 1
        if count:
            _logger.info('Auto-cancelled %s expired unpaid website booking(s).', count)
        return count

    @api.model_create_multi
    def create(self, vals_list):
        protected = {
            'website_transfer_reported_at', 'website_demo_payment',
            'website_bank_statement_line_id',
        }
        if any(protected & vals.keys() for vals in vals_list) or any(
            ('default_' + key) in self.env.context for key in protected
        ):
            raise AccessError(_('Thông tin thanh toán Website chỉ được cập nhật qua quy trình xác nhận.'))
        return super().create(vals_list)

    def write(self, vals):
        if {'website_transfer_reported_at', 'website_demo_payment', 'website_bank_statement_line_id'} & vals.keys():
            raise AccessError(_('Thông tin thanh toán Website chỉ được cập nhật qua quy trình xác nhận.'))
        return super().write(vals)

    def _website_demo_confirm_transfer(self):
        self.ensure_one()
        booking = self.sudo().with_company(self.company_id)
        booking._lock_rooms()
        booking._lock_financials()
        booking.invalidate_recordset([
            'state', 'website_transfer_reported_at', 'website_demo_payment',
            'website_bank_statement_line_id', 'website_deposit_amount', 'payment_ids',
            'amount_paid', 'balance_due',
        ])
        if booking.website_demo_payment:
            return booking.state == 'ready_checkin'
        if booking.is_website_payment_expired():
            booking._expire_single_unpaid_booking()
            return False
        if (
            not booking.website_request
            or booking.website_bank_statement_line_id
            or booking.website_deposit_amount <= 0
            or booking.payment_ids.filtered(lambda payment: payment.payment_type != 'refund')
            or booking.state not in ('draft', 'pending', 'confirmed')
        ):
            return False
        if not booking._check_room_availability(
            booking.room_id.id,
            booking.planned_checkin_datetime,
            booking.planned_checkout_datetime,
            booking.id,
        ):
            return False

        payment_amount = booking.currency_id.round(booking.balance_due)
        if booking.currency_id.compare_amounts(payment_amount, 0) <= 0:
            return False
        self.env['homestay.payment'].sudo().with_company(booking.company_id).create({
            'booking_id': booking.id,
            'payment_type': 'payment',
            'amount': payment_amount,
            'method': 'bank',
            'note': _('Thanh toán chuyển khoản Website (mô phỏng cổng thanh toán).'),
            'receipt_reference': 'DEMO-WEB-%s' % booking.id,
            'registration_key': 'website-demo:%s' % booking.id,
        })
        booking.invalidate_recordset(['payment_ids', 'amount_paid', 'balance_due'])
        if not booking.currency_id.is_zero(booking.balance_due):
            raise UserError(_('Không thể ghi nhận thanh toán đầy đủ cho phiếu này.'))

        booking._transition({
            'website_transfer_reported_at': fields.Datetime.now(),
            'website_demo_payment': True,
            'checkin_token': booking.checkin_token or secrets.token_urlsafe(32),
            'state': 'ready_checkin',
        })
        if booking.room_id.state == 'available':
            booking.room_id._set_operational_state('reserved')
        booking.message_post(body=_(
            'Khách xác nhận thanh toán chuyển khoản trên website (mô phỏng cổng thanh toán). '
            'Phiếu đã ghi nhận thu đủ 100% và chuyển sang Chờ Check-in.'
        ))
        return True

    def _website_require_matched_transfer(self):
        if self.sudo().filtered(
            lambda booking: (
                booking.website_request
                and not booking.website_bank_statement_line_id
                and not booking.website_demo_payment
            )
        ):
            raise UserError(_(
                'Đơn sẽ tự được xác nhận sau khi sao kê ngân hàng ghi nhận đúng mã phiếu và số tiền.'
            ))

    def action_confirm(self):
        self._website_require_matched_transfer()
        return super().action_confirm()

    def action_mark_payment_confirmed(self):
        self._website_require_matched_transfer()
        return super().action_mark_payment_confirmed()

    def action_checkin(self):
        self._website_require_matched_transfer()
        return super().action_checkin()

    def _website_register_bank_transfer(self, statement_line):
        self.ensure_one()
        booking = self.sudo().with_company(self.company_id)
        statement_line = statement_line.sudo()
        reference = (statement_line.payment_ref or '').strip()
        if (
            not booking.website_request
            or booking.website_demo_payment
            or booking.state not in ('draft', 'pending', 'confirmed', 'ready_checkin')
            or not reference
            or not re.search(
                r'(?<![A-Za-z0-9])%s(?![A-Za-z0-9])' % re.escape(booking.name),
                reference,
                flags=re.IGNORECASE,
            )
        ):
            return False
        if (
            statement_line.company_id != booking.company_id
            or statement_line.journal_id.type != 'bank'
            or statement_line.currency_id != booking.currency_id
            or statement_line.move_id.state != 'posted'
            or statement_line.is_reconciled
            or statement_line.amount <= 0
        ):
            _logger.warning(
                'Website booking %s was not auto-confirmed from statement line %s: '
                'company, journal, currency, posting state, or reconciliation does not match.',
                booking.name, statement_line.id,
            )
            return False
        if booking.currency_id.compare_amounts(
            statement_line.amount, booking.website_deposit_amount
        ):
            _logger.warning(
                'Website booking %s was not auto-confirmed from statement line %s: '
                'amount %s does not match expected amount %s.',
                booking.name, statement_line.id, statement_line.amount,
                booking.website_deposit_amount,
            )
            return False

        booking._lock_rooms()
        booking._lock_financials()
        booking.invalidate_recordset([
            'state', 'website_bank_statement_line_id', 'payment_ids',
        ])
        if booking.website_bank_statement_line_id:
            return booking.website_bank_statement_line_id == statement_line
        if not booking._check_room_availability(
            booking.room_id.id,
            booking.planned_checkin_datetime,
            booking.planned_checkout_datetime,
            booking.id,
        ):
            _logger.warning(
                'Website booking %s received a matching transfer in statement line %s, '
                'but its room is no longer available.',
                booking.name, statement_line.id,
            )
            return False

        receipt_key = 'portal-full:%s' % booking.id
        receipts = booking.payment_ids.filtered(lambda item: item.payment_type != 'refund')
        legacy_receipt = receipts.filtered(lambda item: item.registration_key == receipt_key)
        if receipts and (
            len(legacy_receipt) != 1
            or receipts != legacy_receipt
            or legacy_receipt.account_payment_id
            or booking.currency_id.compare_amounts(
                legacy_receipt.amount, booking.website_deposit_amount
            )
        ):
            _logger.warning(
                'Website booking %s received a matching transfer in statement line %s, '
                'but its receipt history does not match the expected web payment.',
                booking.name, statement_line.id,
            )
            return False

        receipt_values = {
            'note': _('Tự động khớp giao dịch ngân hàng: %s') % reference,
            'receipt_reference': 'BANK-%s' % statement_line.id,
        }
        if legacy_receipt:
            legacy_receipt.write(receipt_values)
        else:
            self.env['homestay.payment'].sudo().with_company(booking.company_id).create({
                'booking_id': booking.id,
                'payment_type': 'payment',
                'amount': booking.website_deposit_amount,
                'method': 'bank',
                'registration_key': receipt_key,
                **receipt_values,
            })

        booking._transition({
            'website_transfer_reported_at': booking.website_transfer_reported_at or fields.Datetime.now(),
            'website_bank_statement_line_id': statement_line.id,
            'checkin_token': booking.checkin_token or secrets.token_urlsafe(32),
            'state': 'ready_checkin',
        })
        if booking.room_id.state == 'available':
            booking.room_id._set_operational_state('reserved')
        booking.message_post(body=_(
            'Hệ thống tự xác nhận thanh toán từ sao kê ngân hàng. Phiếu đã chuyển sang Chờ Check-in.'
        ))
        return True

    def get_local_datetime_display(self, value):
        self.ensure_one()
        if not value:
            return ''
        utc = pytz.UTC.localize(value) if value.tzinfo is None else value.astimezone(pytz.UTC)
        local = utc.astimezone(pytz.timezone('Asia/Ho_Chi_Minh'))
        return local.strftime('%d/%m/%Y %H:%M')

    def get_demo_qr_url(self, amount=None):
        self.ensure_one()
        amount = int(round(amount if amount is not None else self.balance_due or 0))
        if (
            amount <= 0 or amount > 9999999999999
        ):
            return False
        payload = '|'.join((
            'PAYMENT-DEMO-NOT-REAL',
            'BANK=Vietcombank',
            'BIN=%s' % DEMO_BANK_BIN,
            'ACCOUNT=%s' % DEMO_BANK_ACCOUNT,
            'ACCOUNT_NAME=%s' % DEMO_BANK_ACCOUNT_NAME,
            'AMOUNT=%s' % amount,
            'MEMO=%s' % self.name,
        ))
        return '/report/barcode/?barcode_type=QR&value=%s&width=360&height=360' % quote(payload, safe='')

    def get_demo_transfer_details(self):
        return {
            'bank_name': 'Vietcombank',
            'bank_account': DEMO_BANK_ACCOUNT,
            'account_name': DEMO_BANK_ACCOUNT_NAME,
        }


class AccountBankStatementLine(models.Model):
    _inherit = 'account.bank.statement.line'

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._homestay_process_website_booking_transfers()
        return lines

    def write(self, vals):
        result = super().write(vals)
        if {'payment_ref', 'amount', 'date', 'journal_id', 'statement_id'} & vals.keys():
            self._homestay_process_website_booking_transfers()
        return result

    def _homestay_process_website_booking_transfers(self):
        Booking = self.env['homestay.booking'].sudo()
        for line in self.sudo():
            line.invalidate_recordset(['company_id', 'currency_id', 'is_reconciled', 'move_id'])
            if line.move_id:
                line.move_id.invalidate_recordset(['state'])
            if (
                not line.payment_ref
                or line.amount <= 0
                or line.journal_id.type != 'bank'
                or line.move_id.state != 'posted'
                or line.is_reconciled
            ):
                continue
            candidates = Booking.search([
                ('website_request', '=', True),
                ('company_id', '=', line.company_id.id),
                ('state', 'in', ('draft', 'pending', 'confirmed', 'ready_checkin')),
            ])
            matching = candidates.filtered(lambda booking: re.search(
                r'(?<![A-Za-z0-9])%s(?![A-Za-z0-9])' % re.escape(booking.name),
                line.payment_ref,
                flags=re.IGNORECASE,
            ))
            if len(matching) == 1:
                matching._website_register_bank_transfer(line)
