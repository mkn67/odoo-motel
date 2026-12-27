from odoo import _, Command, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import float_compare, float_round

from .purchase_request import _REORDER
from .stock_request import _MINIBAR_ORDERPOINT


class StockWarehouseOrderpoint(models.Model):
    _inherit = 'stock.warehouse.orderpoint'

    def action_replenish(self, force_to_max=False):
        minibar = self.filtered(lambda rule: rule.trigger == 'manual' and rule.warehouse_id
            and rule.location_id == self.env['homestay.stock.request']._find_dest_location(
                rule.warehouse_id, 'minibar', rule.company_id,
            ))
        if minibar:
            if minibar != self:
                raise UserError(_('Chọn riêng các quy tắc Minibar để lập yêu cầu cấp phát.'))
            return minibar._homestay_replenish_minibar(force_to_max)
        manual_buy = self.filtered(lambda rule: rule.trigger == 'manual' and 'buy' in rule.rule_ids.mapped('action'))
        if not manual_buy:
            return super().action_replenish(force_to_max=force_to_max)
        if not self.env.user.has_group('homestay_booking.group_homestay_manager'):
            raise AccessError(_('Chỉ Quản lý được xác nhận đề xuất mua từ màn hình Bổ sung tồn.'))
        manual_buy.check_access('write')

        requests = manual_buy._homestay_replenishment_requests(force_to_max)
        other_rules = self - manual_buy
        native_action = other_rules and super(StockWarehouseOrderpoint, other_rules).action_replenish(
            force_to_max=force_to_max)
        if not requests:
            return native_action or False

        action = self.env['ir.actions.actions']._for_xml_id('homestay_inventory_ops.action_homestay_purchase_request')
        action['domain'] = [('id', 'in', requests.ids)]
        if len(requests) == 1:
            action.update(res_id=requests.id, views=[(False, 'form')])
        return action

    def _homestay_replenish_minibar(self, force_to_max):
        user = self.env.user
        if not any(user.has_group('homestay_booking.group_homestay_' + role) for role in ('manager', 'reception', 'housekeeping')):
            raise AccessError(_('Chỉ bộ phận nhận hoặc Quản lý được lập yêu cầu cấp bù Minibar.'))
        self.check_access('write')
        self._homestay_lock_replenishment()
        model = self.env['homestay.stock.request']
        requests = model.browse()
        for rule in self:
            previous = model.search([('minibar_orderpoint_id', '=', rule.id),
                ('state', 'not in', ('done', 'partial_done', 'cancelled'))], limit=1)
            if previous:
                requests |= previous
                continue
            quantity = rule.qty_to_order
            if force_to_max:
                quantity = float_round(rule.product_max_qty - rule.qty_forecast,
                                       precision_rounding=rule.qty_multiple or rule.product_uom.rounding,
                                       rounding_method='UP')
            if float_compare(quantity, 0, precision_rounding=rule.product_uom.rounding) <= 0:
                continue
            request = model.with_company(rule.company_id).with_context(
                _homestay_minibar_orderpoint=_MINIBAR_ORDERPOINT,
            ).create({
                'company_id': rule.company_id.id, 'warehouse_id': rule.warehouse_id.id,
                'minibar_orderpoint_id': rule.id, 'issue_type': 'minibar',
                'department': 'housekeeping' if user.has_group('homestay_booking.group_homestay_housekeeping') else 'reception',
                'source_location_id': rule.warehouse_id.lot_stock_id.id, 'dest_location_id': rule.location_id.id,
                'line_ids': [Command.create({'product_id': rule.product_id.id, 'uom_id': rule.product_uom.id,
                                             'qty_requested': quantity})],
            })
            request.action_submit()
            rule.action_remove_manual_qty_to_order()
            requests |= request
        if not requests:
            return False
        action = self.env['ir.actions.actions']._for_xml_id('homestay_inventory_ops.action_homestay_stock_request')
        action['domain'] = [('id', 'in', requests.ids)]
        if len(requests) == 1:
            action.update(res_id=requests.id, views=[(False, 'form')])
        return action

    def _homestay_lock_replenishment(self):
        # Use the orderpoint row version to serialize repeated or concurrent Order actions.
        self.flush_recordset()
        self.env.cr.execute(
            'SELECT id FROM stock_warehouse_orderpoint WHERE id IN %s ORDER BY id FOR NO KEY UPDATE',
            [tuple(self.ids)],
        )
        self.env.cr.execute('UPDATE stock_warehouse_orderpoint SET id = id WHERE id IN %s', [tuple(self.ids)])
        self.invalidate_recordset()

    def _homestay_replenishment_requests(self, force_to_max):
        self._homestay_lock_replenishment()
        request_model = self.env['homestay.purchase.request']
        open_requests = request_model.search([('orderpoint_id', 'in', self.ids)]).filtered(
            lambda req: req._has_open_supply()).grouped('orderpoint_id')
        requests = request_model.browse()
        for rule in self:
            if rule in open_requests:
                requests |= open_requests[rule]
                continue

            quantity = rule.qty_to_order
            if force_to_max:
                quantity = float_round(rule.product_max_qty - rule.qty_forecast,
                                       precision_rounding=rule.qty_multiple or rule.product_uom.rounding,
                                       rounding_method='UP')
            if float_compare(quantity, 0.0, precision_rounding=rule.product_uom.rounding) <= 0:
                continue

            request = rule._homestay_create_replenishment_request(quantity)
            request.action_submit_for_approval()
            rule.action_remove_manual_qty_to_order()
            requests |= request
        return requests

    def _homestay_create_replenishment_request(self, quantity):
        self.ensure_one()
        rule = self.with_company(self.company_id)
        product = rule.product_id
        today = fields.Date.context_today(rule)
        seller = product._homestay_select_supplier(
            rule.company_id, quantity, today, rule.product_uom, preferred=rule.supplier_id,
        )
        if not seller:
            raise UserError(_('Chưa có nhà cung cấp phù hợp cho %s. Hãy bổ sung bảng giá mua rồi thử lại.') % product.display_name)
        price = product._homestay_supplier_price(seller, rule.company_id, today, rule.product_uom)
        return rule.env['homestay.purchase.request'].with_context(_homestay_orderpoint=_REORDER).create({
            'orderpoint_id': rule.id,
            'company_id': rule.company_id.id,
            'warehouse_id': rule.warehouse_id.id,
            'needed_date': today,
            'reason': _('Bổ sung tồn cho %(product)s tại %(location)s.',
                        product=product.display_name, location=rule.location_id.display_name),
            'line_ids': [Command.create({'product_id': product.id, 'qty_requested': quantity,
                                         'vendor_id': seller.partner_id.id, 'estimated_unit_price': price})],
        })
