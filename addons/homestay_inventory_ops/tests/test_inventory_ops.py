from odoo import fields
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.exceptions import AccessError, UserError, ValidationError


class TestHomestayInventoryOps(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.manager = cls.env['res.users'].create({
            'name': 'Manager Inv Test',
            'login': 'mgr_inv_test',
            'email': 'manager-inventory@example.invalid',
            'groups_id': [(6, 0, [cls.env.ref('homestay_booking.group_homestay_manager').id])],
        })
        cls.keeper = cls.env['res.users'].create({
            'name': 'Keeper Inv Test',
            'login': 'keeper_inv_test',
            'groups_id': [(6, 0, [cls.env.ref('homestay_booking.group_homestay_warehouse_keeper').id])],
        })
        cls.housekeeper = cls.env['res.users'].create({
            'name': 'Housekeeper Inv Test',
            'login': 'hk_inv_test',
            'groups_id': [(6, 0, [cls.env.ref('homestay_booking.group_homestay_housekeeping').id])],
        })
        cls.warehouse = cls.env['stock.warehouse'].search([('company_id', '=', cls.company.id)], limit=1)
        if not cls.warehouse:
            cls.warehouse = cls.env['stock.warehouse'].create({
                'name': 'Test Warehouse', 'code': 'TSTW', 'company_id': cls.company.id,
            })
        cls.minibar_loc = cls.env['stock.location'].create({
            'name': 'Minibar Test',
            'usage': 'internal',
            'location_id': cls.warehouse.view_location_id.id,
            'company_id': cls.company.id,
        })
        cls.vendor = cls.env['res.partner'].create({
            'name': 'NCC Inv Test',
            'supplier_rank': 1,
            'company_id': cls.company.id,
        })
        cls.water = cls.env['product.product'].create({
            'name': 'Nước suối Test',
            'type': 'consu',
            'is_storable': True,
            'standard_price': 5000,
            'list_price': 10000,
            'sale_ok': True,
            'purchase_ok': True,
            'company_id': cls.company.id,
            'taxes_id': [(5, 0, 0)],
            'supplier_taxes_id': [(5, 0, 0)],
        })
        cls.env['product.supplierinfo'].create({
            'partner_id': cls.vendor.id,
            'product_tmpl_id': cls.water.product_tmpl_id.id,
            'price': 5000,
            'company_id': cls.company.id,
        })

    def _set_stock(self, product, qty, location=None):
        loc = location or self.warehouse.lot_stock_id
        quant = self.env['stock.quant'].with_context(inventory_mode=True).create({
            'product_id': product.id,
            'location_id': loc.id,
            'inventory_quantity': qty,
        })
        quant.action_apply_inventory()

    def test_purchase_request_to_po_and_receipt(self):
        pr = self.env['homestay.purchase.request'].with_user(self.housekeeper).create({
            'warehouse_id': self.warehouse.id,
            'reason': 'Sắp hết nước suối',
            'line_ids': [(0, 0, {
                'product_id': self.water.id,
                'qty_requested': 10,
                'vendor_id': self.vendor.id,
                'estimated_unit_price': 5000,
            })],
        })
        pr.action_submit_warehouse()
        self.assertEqual(pr.state, 'warehouse_check')
        with self.assertRaises(AccessError):
            pr.with_user(self.housekeeper).action_warehouse_confirm()
        pr.with_user(self.keeper).action_warehouse_confirm()
        self.assertEqual(pr.state, 'to_approve')
        with self.assertRaises(AccessError):
            pr.with_user(self.keeper).action_approve()
        pr.with_user(self.manager).action_approve()
        self.assertEqual(pr.state, 'approved')
        pr.with_user(self.manager).action_create_po()
        self.assertEqual(pr.state, 'po_created')
        self.assertEqual(len(pr.purchase_order_ids), 1)
        po = pr.purchase_order_ids[0]
        self.assertEqual(po.origin, pr.name)
        self.assertEqual(po.state, 'draft')
        po.with_user(self.manager).button_confirm()
        picking = po.picking_ids[0].with_user(self.keeper)
        picking.action_assign()
        for move in picking.move_ids:
            move.quantity = move.product_uom_qty
        picking.button_validate()
        self.assertEqual(picking.state, 'done')
        qty = self.water.with_context(location=self.warehouse.lot_stock_id.id).qty_available
        self.assertGreaterEqual(qty, 10)
        po = po.with_user(self.manager)
        po.action_create_invoice()
        bill = po.invoice_ids
        self.assertEqual(len(bill), 1)
        self.assertEqual(bill.amount_total, 50000)
        bill.invoice_date = fields.Date.today()
        bill.action_post()
        register = self.env['account.payment.register'].with_user(self.manager).with_context(
            active_model='account.move', active_ids=bill.ids,
        ).create({'journal_id': self.company_data['default_journal_bank'].id})
        payments = register._create_payments()
        self.assertEqual(len(payments), 1)
        self.assertEqual(bill.amount_residual, 0)

    def test_stock_request_quota_and_full_minibar_transfer(self):
        self._set_stock(self.water, 20)
        sr_over = self.env['homestay.stock.request'].with_user(self.housekeeper).create({
            'warehouse_id': self.warehouse.id,
            'issue_type': 'minibar',
            'source_location_id': self.warehouse.lot_stock_id.id,
            'dest_location_id': self.minibar_loc.id,
            'line_ids': [(0, 0, {
                'product_id': self.water.id,
                'max_quota': 5,
                'qty_requested': 8,
            })],
        })
        with self.assertRaises(ValidationError):
            sr_over.action_submit()

        sr = self.env['homestay.stock.request'].with_user(self.housekeeper).create({
            'warehouse_id': self.warehouse.id,
            'issue_type': 'minibar',
            'source_location_id': self.warehouse.lot_stock_id.id,
            'dest_location_id': self.minibar_loc.id,
            'line_ids': [(0, 0, {
                'product_id': self.water.id,
                'max_quota': 10,
                'qty_requested': 6,
            })],
        })
        sr.action_submit()
        self.assertEqual(sr.state, 'checked')
        sr.with_user(self.keeper).action_issue_full()
        self.assertEqual(sr.state, 'waiting_transfer')
        self.assertEqual(sr.line_ids.qty_actual, 0)
        picking = sr.picking_ids[0].with_user(self.keeper)
        for move in picking.move_ids:
            move.quantity = move.product_uom_qty
        picking.button_validate()
        self.assertEqual(sr.state, 'done')
        self.assertEqual(sr.line_ids.qty_actual, 6)
        minibar_qty = self.water.with_context(location=self.minibar_loc.id).qty_available
        self.assertEqual(minibar_qty, 6)

    def test_stock_request_shortage_three_branches(self):
        self._set_stock(self.water, 4)
        # Nhánh 1 + Nhánh 2: Xuất một phần 4 chai, sau đó chuyển Chờ nhập 6 chai còn thiếu
        sr = self.env['homestay.stock.request'].with_user(self.housekeeper).create({
            'warehouse_id': self.warehouse.id,
            'issue_type': 'minibar',
            'source_location_id': self.warehouse.lot_stock_id.id,
            'dest_location_id': self.minibar_loc.id,
            'line_ids': [(0, 0, {
                'product_id': self.water.id,
                'qty_requested': 10,
            })],
        })
        sr.action_submit()
        self.assertEqual(sr.state, 'shortage')
        sr.with_user(self.keeper).action_issue_partial()
        self.assertEqual(sr.state, 'partial')
        self.assertEqual(sr.line_ids[0].qty_issued, 4)
        sr.with_user(self.keeper).action_wait_purchase()
        self.assertEqual(sr.state, 'waiting_stock')
        self.assertEqual(len(sr.purchase_request_ids), 1)
        self.assertEqual(sr.purchase_request_ids[0].line_ids[0].qty_requested, 6)

        # Nhánh 3: Hủy yêu cầu khi thiếu hàng bắt buộc có lý do
        sr_cancel = self.env['homestay.stock.request'].with_user(self.housekeeper).create({
            'warehouse_id': self.warehouse.id,
            'issue_type': 'consumption',
            'line_ids': [(0, 0, {
                'product_id': self.water.id,
                'qty_requested': 5,
            })],
        })
        sr_cancel.action_submit()
        self.assertEqual(sr_cancel.state, 'shortage')
        with self.assertRaises(UserError):
            sr_cancel.with_user(self.keeper).action_cancel()
        sr_cancel.with_user(self.keeper).write({'cancel_reason': 'Khách không còn nhu cầu'})
        sr_cancel.with_user(self.keeper).action_cancel()
        self.assertEqual(sr_cancel.state, 'cancelled')
