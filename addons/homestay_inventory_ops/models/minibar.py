from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare

_MINIBAR_LINK = object()


class HomestayService(models.Model):
    _inherit = 'homestay.service'

    product_id = fields.Many2one(
        'product.product', string='Sản phẩm kho liên kết', check_company=True,
        help='Hàng Minibar/vật tư bán kèm. Khi bán dịch vụ này, tồn kho được trừ tự động.',
    )
    deduct_minibar_stock = fields.Boolean(
        string='Tự trừ tồn kho khi bán', default=False,
        help='Tạo phiếu xuất từ vị trí Minibar tới khách hàng cho mỗi dòng dịch vụ trên phiếu thuê.',
    )

    @api.onchange('product_id')
    def _onchange_product_id(self):
        if self.product_id and not self.deduct_minibar_stock:
            self.deduct_minibar_stock = True


class HomestayServiceLine(models.Model):
    _inherit = 'homestay.service.line'

    minibar_picking_id = fields.Many2one(
        'stock.picking', string='Phiếu xuất Minibar', copy=False, readonly=True, ondelete='set null',
    )

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._sync_minibar_stock()
        return lines

    def write(self, vals):
        result = super().write(vals)
        if self.env.context.get('_homestay_minibar_link') is not _MINIBAR_LINK:
            self._sync_minibar_stock()
        return result

    def unlink(self):
        pickings = self.mapped('minibar_picking_id').sudo()
        for picking in pickings:
            self.env['stock.picking'].sudo().browse(picking.id)._homestay_reverse_minibar_issue()
        return super().unlink()

    def _minibar_wanted_qty(self):
        self.ensure_one()
        service = self.service_id
        if not (service.deduct_minibar_stock and service.product_id):
            return 0.0
        if self.booking_id.state in ('done', 'cancelled'):
            return 0.0
        return self.quantity

    def _sync_minibar_stock(self):
        for line in self:
            picking = line.minibar_picking_id.sudo()
            wanted = line._minibar_wanted_qty()
            current = sum(picking.move_ids.mapped('product_uom_qty')) if picking else 0.0
            if picking and wanted and float_compare(current, wanted, precision_rounding=1e-6) == 0:
                continue
            if picking:
                picking._homestay_reverse_minibar_issue()
                line.with_context(_homestay_minibar_link=_MINIBAR_LINK).write({'minibar_picking_id': False})
            if wanted > 0:
                picking = line.sudo()._create_minibar_picking(wanted)
                line.with_context(_homestay_minibar_link=_MINIBAR_LINK).write({'minibar_picking_id': picking.id})

    def _create_minibar_picking(self, qty):
        self.ensure_one()
        product = self.service_id.product_id
        company = self.booking_id.company_id
        source = self._minibar_source_location(company)
        if not source:
            raise UserError(_('Chưa có vị trí Minibar trong kho của %s.') % company.name)
        warehouse = self.env['stock.warehouse'].sudo().search([('company_id', '=', company.id)], limit=1)
        StockPicking = self.env['stock.picking'].sudo().with_company(company).with_context(
            _homestay_minibar_link=_MINIBAR_LINK,
        )
        picking = StockPicking.create({
            'picking_type_id': warehouse.out_type_id.id,
            'location_id': source.id,
            'location_dest_id': self.env.ref('stock.stock_location_customers').id,
            'origin': self.booking_id.name,
            'company_id': company.id,
            'homestay_minibar_line_id': self.id,
            'move_ids': [(0, 0, {
                'name': self.name,
                'product_id': product.id,
                'product_uom_qty': qty,
                'product_uom': product.uom_id.id,
                'location_id': source.id,
                'location_dest_id': self.env.ref('stock.stock_location_customers').id,
                'company_id': company.id,
            })],
        })
        picking.action_confirm()
        picking.action_assign()
        available = sum(picking.move_ids.mapped('quantity'))
        if float_compare(available, qty, precision_rounding=product.uom_id.rounding) < 0:
            raise UserError(_('Không đủ hàng "%s" tại vị trí Minibar để bán.') % product.display_name)
        picking.with_context(skip_backorder=True, picking_ids_not_to_backorder=[picking.id]).button_validate()
        return picking

    def _minibar_source_location(self, company):
        Location = self.env['stock.location'].sudo()
        warehouse = self.env['stock.warehouse'].sudo().search([('company_id', '=', company.id)], limit=1)
        if not warehouse:
            return Location.browse()
        return Location.search([
            ('usage', '=', 'internal'),
            ('id', 'child_of', warehouse.view_location_id.id),
            ('name', 'ilike', 'minibar'),
        ], limit=1)


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    homestay_minibar_line_id = fields.Many2one(
        'homestay.service.line', string='Dòng dịch vụ Minibar', copy=False, readonly=True, ondelete='set null',
    )

    def _homestay_reverse_minibar_issue(self):
        self.ensure_one()
        if self.state != 'done':
            return self.env['stock.picking'].sudo().browse()
        picking = self.sudo()
        company = picking.company_id
        reverse = self.env['stock.picking'].sudo().with_company(company).create({
            'picking_type_id': picking.picking_type_id.id,
            'location_id': picking.location_dest_id.id,
            'location_dest_id': picking.location_id.id,
            'origin': _('Hoàn trả: %s') % picking.origin,
            'company_id': company.id,
            'move_ids': [(0, 0, {
                'name': _('Hoàn trả Minibar'),
                'product_id': move.product_id.id,
                'product_uom_qty': move.quantity,
                'product_uom': move.product_uom.id,
                'location_id': picking.location_dest_id.id,
                'location_dest_id': picking.location_id.id,
                'company_id': company.id,
            }) for move in picking.move_ids],
        })
        reverse.action_confirm()
        reverse.action_assign()
        reverse.with_context(skip_backorder=True, picking_ids_not_to_backorder=[reverse.id]).button_validate()
        return reverse
