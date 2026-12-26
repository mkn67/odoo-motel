from odoo import api, models
from odoo.exceptions import AccessError


def _warehouse_access_denial(records, operation):
    if operation not in ('create', 'write', 'unlink') or records.env.su:
        return None

    user = records.env.user
    if (
        user.has_group('homestay_booking.group_homestay_accountant')
        and not user.has_group('homestay_booking.group_homestay_manager')
        and not user.has_group('stock.group_stock_user')
    ):
        # Stock accounting grants additional model permissions to invoicing users.
        return records, lambda: AccessError(records.env._(
            'Kế toán được tra cứu chứng từ kho. Chỉ Thủ kho hoặc Quản lý được thay đổi chứng từ này.'
        ))

    return None


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def _check_access(self, operation):
        return _warehouse_access_denial(self, operation) or super()._check_access(operation)


class StockMove(models.Model):
    _inherit = 'stock.move'

    def _check_access(self, operation):
        return _warehouse_access_denial(self, operation) or super()._check_access(operation)


class StockMoveLine(models.Model):
    _inherit = 'stock.move.line'

    def _check_access(self, operation):
        return _warehouse_access_denial(self, operation) or super()._check_access(operation)

    @api.model_create_multi
    def create(self, vals_list):
        self.check_access('create')
        return super().create(vals_list)

    def write(self, vals):
        # Stock move lines can update reservations or post messages before the ORM writes.
        self.check_access('write')
        return super().write(vals)

    def unlink(self):
        self.check_access('unlink')
        return super().unlink()
