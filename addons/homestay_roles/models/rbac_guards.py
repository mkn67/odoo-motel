from odoo import _, api, models
from odoo.exceptions import AccessError


_PO_BILLING_FIELDS = {'invoice_ids', 'invoice_count', 'invoice_status'}
_PO_LINE_BILLING_FIELDS = {'invoice_lines', 'qty_invoiced'}


def _is_pure_accountant(env):
    """True nếu user là Kế toán thuần (không phải Quản lý, không phải superuser)."""
    if env.su:
        return False
    user = env.user
    return (
        user.has_group('homestay_booking.group_homestay_accountant')
        and not user.has_group('homestay_booking.group_homestay_manager')
    )


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    def _check_accountant_po_readonly(self):
        if _is_pure_accountant(self.env) and not self.env.user.has_group('purchase.group_purchase_user'):
            raise AccessError(_('Kế toán chỉ được xem Đơn mua hàng (PO) để đối chiếu 3 chiều, không được tạo, sửa hoặc xác nhận PO.'))

    @api.model_create_multi
    def create(self, vals_list):
        self._check_accountant_po_readonly()
        return super().create(vals_list)

    def write(self, vals):
        if _is_pure_accountant(self.env) and not self.env.user.has_group('purchase.group_purchase_user'):
            if set(vals) - _PO_BILLING_FIELDS:
                raise AccessError(_('Kế toán chỉ được xem Đơn mua hàng (PO) để đối chiếu 3 chiều, không được chỉnh sửa PO.'))
        return super().write(vals)

    def unlink(self):
        self._check_accountant_po_readonly()
        return super().unlink()

    def button_confirm(self):
        self._check_accountant_po_readonly()
        return super().button_confirm()

    def button_cancel(self):
        self._check_accountant_po_readonly()
        return super().button_cancel()


class PurchaseOrderLine(models.Model):
    _inherit = 'purchase.order.line'

    def _check_accountant_po_line_readonly(self):
        if _is_pure_accountant(self.env) and not self.env.user.has_group('purchase.group_purchase_user'):
            raise AccessError(_('Kế toán chỉ được xem dòng Đơn mua hàng (PO), không được tạo, sửa hoặc xóa.'))

    @api.model_create_multi
    def create(self, vals_list):
        self._check_accountant_po_line_readonly()
        return super().create(vals_list)

    def write(self, vals):
        if _is_pure_accountant(self.env) and not self.env.user.has_group('purchase.group_purchase_user'):
            if set(vals) - _PO_LINE_BILLING_FIELDS:
                raise AccessError(_('Kế toán chỉ được xem dòng Đơn mua hàng (PO), không được chỉnh sửa.'))
        return super().write(vals)

    def unlink(self):
        self._check_accountant_po_line_readonly()
        return super().unlink()


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def _check_accountant_picking_readonly(self):
        if _is_pure_accountant(self.env) and not self.env.user.has_group('stock.group_stock_user'):
            raise AccessError(_('Kế toán chỉ được xem Phiếu nhập kho để đối chiếu, không được tạo, sửa hoặc xác thực phiếu kho.'))

    @api.model_create_multi
    def create(self, vals_list):
        self._check_accountant_picking_readonly()
        return super().create(vals_list)

    def write(self, vals):
        self._check_accountant_picking_readonly()
        return super().write(vals)

    def unlink(self):
        self._check_accountant_picking_readonly()
        return super().unlink()

    def button_validate(self):
        self._check_accountant_picking_readonly()
        return super().button_validate()


class StockMove(models.Model):
    _inherit = 'stock.move'

    def _check_accountant_move_readonly(self):
        if _is_pure_accountant(self.env) and not self.env.user.has_group('stock.group_stock_user'):
            raise AccessError(_('Kế toán chỉ được xem chi tiết dịch chuyển kho để đối chiếu, không được tạo, sửa hoặc xóa.'))

    @api.model_create_multi
    def create(self, vals_list):
        self._check_accountant_move_readonly()
        return super().create(vals_list)

    def write(self, vals):
        self._check_accountant_move_readonly()
        return super().write(vals)

    def unlink(self):
        self._check_accountant_move_readonly()
        return super().unlink()
