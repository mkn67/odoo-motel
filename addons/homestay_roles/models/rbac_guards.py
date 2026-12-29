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


def _is_pure_manager(env):
    """True nếu user là Quản lý thuần (không kiêm Lễ tân, Buồng phòng, Thủ kho, Kế toán hoặc Admin)."""
    if env.su:
        return False
    user = env.user
    return (
        user.has_group('homestay_booking.group_homestay_manager')
        and not user.has_group('homestay_booking.group_homestay_accountant')
        and not user.has_group('homestay_booking.group_homestay_reception')
        and not user.has_group('homestay_booking.group_homestay_warehouse_keeper')
        and not user.has_group('base.group_system')
    )


class AccountMove(models.Model):
    _inherit = 'account.move'

    _MANAGER_MSG = 'Quản lý chỉ được xem chứng từ kế toán và phê duyệt đề nghị chi NCC, không được tự lập/ghi sổ/thanh toán hóa đơn.'

    @api.model_create_multi
    def create(self, vals_list):
        if _is_pure_manager(self.env):
            raise AccessError(_(self._MANAGER_MSG))
        return super().create(vals_list)

    def write(self, vals):
        if _is_pure_manager(self.env):
            if (set(vals) - {'homestay_payment_note'}) or any(m.move_type != 'in_invoice' for m in self):
                raise AccessError(_(self._MANAGER_MSG))
            # Core account.move.write() triggers _sync_dynamic_lines which writes internal dirty flags.
            return super(AccountMove, self.sudo()).write(vals)
        return super().write(vals)

    def unlink(self):
        if _is_pure_manager(self.env):
            raise AccessError(_(self._MANAGER_MSG))
        return super().unlink()

    def action_post(self):
        if _is_pure_manager(self.env):
            raise AccessError(_(self._MANAGER_MSG))
        return super().action_post()

    def button_draft(self):
        if _is_pure_manager(self.env):
            raise AccessError(_(self._MANAGER_MSG))
        return super().button_draft()

    def button_cancel(self):
        if _is_pure_manager(self.env):
            raise AccessError(_(self._MANAGER_MSG))
        return super().button_cancel()

    def action_register_payment(self):
        if _is_pure_manager(self.env):
            raise AccessError(_(self._MANAGER_MSG))
        return super().action_register_payment()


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
        if _is_pure_manager(self.env):
            return super(PurchaseOrder, self.sudo()).button_confirm()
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
        if _is_pure_manager(self.env):
            raise AccessError(_('Quản lý không được xác nhận nhập/xuất kho thay Thủ kho.'))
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
