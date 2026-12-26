from odoo import _, Command, fields, models
from odoo.exceptions import AccessError
from odoo.tools import float_compare, float_round

from .purchase_request import _REORDER


class StockWarehouseOrderpoint(models.Model):
    _inherit = 'stock.warehouse.orderpoint'

    def action_replenish(self, force_to_max=False):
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

    def _homestay_replenishment_requests(self, force_to_max):
        # Use the orderpoint row version to serialize repeated or concurrent Order actions.
        self.flush_recordset()
        self.env.cr.execute(
            'SELECT id FROM stock_warehouse_orderpoint WHERE id IN %s ORDER BY id FOR NO KEY UPDATE',
            [tuple(self.ids)],
        )
        self.env.cr.execute('UPDATE stock_warehouse_orderpoint SET id = id WHERE id IN %s', [tuple(self.ids)])
        self.invalidate_recordset()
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
        seller = rule.supplier_id or product._select_seller(quantity=quantity, date=today, uom_id=rule.product_uom)
        price = product.standard_price
        if seller:
            price = seller.product_uom._compute_price(seller.price, rule.product_uom)
            price = seller.currency_id._convert(price, rule.company_id.currency_id, rule.company_id, today)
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
