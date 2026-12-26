from odoo import Command, fields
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
        cls.accountant = cls.env['res.users'].create({
            'name': 'Accountant Inv Test', 'login': 'accountant_inv_test',
            'groups_id': [Command.set([cls.env.ref('homestay_booking.group_homestay_accountant').id])],
        })
        cls.counters = cls.env['res.users'].create([
            {'name': 'Counter %s' % number, 'login': 'counter_bpmn_%s' % number,
             'groups_id': [Command.set([cls.env.ref('homestay_inventory_ops.group_inventory_counter').id])]}
            for number in (1, 2)
        ])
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

    def _purchase_request(self, quantity=10):
        return self.env['homestay.purchase.request'].with_user(self.housekeeper).create({
            'warehouse_id': self.warehouse.id,
            'reason': 'Sắp hết nước suối',
            'needed_date': fields.Date.today(),
            'line_ids': [Command.create({'product_id': self.water.id, 'qty_requested': quantity,
                                         'vendor_id': self.vendor.id, 'estimated_unit_price': 5000})],
        })

    def _purchase_order(self, pr):
        pr.with_user(pr.requester_id).action_submit_warehouse()
        pr.with_user(self.keeper).action_warehouse_confirm()
        pr.with_user(self.manager).action_approve()
        pr.with_user(self.manager).action_create_po()
        po = pr.sudo().purchase_order_ids.with_user(self.manager)
        po.button_confirm()
        return po

    def _inspect(self, picking, delivered, accepted, ref='PG-01'):
        picking = picking.with_user(self.keeper)
        picking.write({'homestay_delivery_ref': ref, 'homestay_delivery_date': fields.Date.today(),
                       'homestay_supplier_followup': 'Yêu cầu nhà cung cấp giao bổ sung'})
        picking.move_ids.write({'homestay_delivered_qty': delivered, 'homestay_accepted_qty': accepted,
                                'homestay_inspection_note': 'Kiểm tra bao bì'})
        picking.action_homestay_inspect()
        return picking

    def _confirm_receipt(self, picking):
        action = picking.button_validate()
        if isinstance(action, dict) and action.get('res_model') == 'stock.backorder.confirmation':
            wizard = self.env[action['res_model']].with_user(self.keeper).with_context(**action['context']).create({})
            wizard.process()
        self.assertEqual(picking.state, 'done')

    def _stock_request(self, quantity, quota=0):
        return self.env['homestay.stock.request'].with_user(self.housekeeper).create({
            'warehouse_id': self.warehouse.id, 'issue_type': 'minibar',
            'source_location_id': self.warehouse.lot_stock_id.id, 'dest_location_id': self.minibar_loc.id,
            'line_ids': [Command.create({'product_id': self.water.id, 'qty_requested': quantity, 'max_quota': quota})],
        })

    def _handover(self, request):
        picking = request.sudo().picking_ids.with_user(self.keeper)
        with self.assertRaises(UserError):
            picking.button_validate()
        picking.action_homestay_prepare_issue()
        with self.assertRaises(AccessError):
            request.with_user(self.keeper).action_confirm_handover()
        request.action_confirm_handover()
        picking.button_validate()
        self.assertEqual(picking.state, 'done')

    def test_purchase_correction_and_manager_rejection(self):
        request = self._purchase_request()
        request.action_submit_warehouse()
        with self.assertRaises(AccessError):
            request.with_user(self.housekeeper).action_warehouse_confirm()
        request.with_user(self.keeper).review_reason = 'Bổ sung số lượng đề nghị'
        request.with_user(self.keeper).action_return_for_correction()
        self.assertEqual(request.state, 'correction')
        request.line_ids.qty_requested = 9
        request.action_submit_warehouse()
        request.with_user(self.keeper).action_warehouse_confirm()
        request.with_user(self.manager).reject_reason = 'Vượt ngân sách'
        with self.assertRaises(AccessError):
            request.with_user(self.keeper).action_reject()
        request.with_user(self.manager).action_reject()
        with self.assertRaises(UserError):
            request.with_user(self.manager).action_create_po()
        self.assertEqual(request.state, 'rejected')

    def test_purchase_request_to_po_and_receipt(self):
        pr = self.env['homestay.purchase.request'].with_user(self.housekeeper).create({
            'warehouse_id': self.warehouse.id,
            'reason': 'Sắp hết nước suối',
            'needed_date': fields.Date.today(),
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
        pr = pr.sudo()
        self.assertEqual(pr.state, 'po_created')
        self.assertEqual(len(pr.purchase_order_ids), 1)
        po = pr.purchase_order_ids[0]
        self.assertEqual(po.origin, pr.name)
        self.assertEqual(po.state, 'draft')
        po.with_user(self.manager).button_confirm()
        picking = po.picking_ids[0].with_user(self.keeper)
        with self.assertRaises(UserError):
            picking.button_validate()
        self._confirm_receipt(self._inspect(picking, 10, 10))
        self.assertEqual(picking.state, 'done')
        qty = self.water.with_context(location=self.warehouse.lot_stock_id.id).qty_available
        self.assertGreaterEqual(qty, 10)
        po = po.with_user(self.manager)
        po.action_create_invoice()
        bill = po.invoice_ids
        self.assertEqual(len(bill), 1)
        self.assertEqual(bill.amount_total, 50000)
        bill = bill.with_user(self.accountant)
        bill.ref = 'HD NCC 01'
        bill.invoice_date = fields.Date.today()
        self.assertEqual(bill.action_homestay_view_receipts()['domain'], [('id', 'in', picking.ids)])
        bill.invoice_line_ids.price_unit = 4900
        bill.action_homestay_match_bill()
        self.assertEqual(bill.homestay_payment_stage, 'mismatch')
        with self.assertRaises(UserError):
            bill.action_homestay_request_payment()
        bill.homestay_payment_note = 'Nhà cung cấp đã gửi lại hóa đơn đúng giá'
        bill.invoice_line_ids.price_unit = 5000
        bill.action_homestay_match_bill()
        self.assertEqual(bill.homestay_payment_stage, 'matched')
        bill.action_post()
        register = self.env['account.payment.register'].with_user(self.accountant).with_context(
            active_model='account.move', active_ids=bill.ids,
        ).create({'journal_id': self.company_data['default_journal_bank'].id})
        with self.assertRaises(UserError):
            register._create_payments()
        bill.action_homestay_request_payment()
        with self.assertRaises(AccessError):
            bill.action_homestay_approve_payment()
        bill.with_user(self.manager).action_homestay_approve_payment()
        payments = register._create_payments()
        self.assertEqual(len(payments), 1)
        self.assertEqual(bill.amount_residual, 0)
        self.assertEqual(bill.homestay_payment_stage, 'paid')

    def test_receipt_rejection_partial_and_backorder(self):
        po = self._purchase_order(self._purchase_request(10))
        picking = self._inspect(po.picking_ids, 4, 0)
        self.assertEqual(picking.homestay_inspection_result, 'rejected')
        self.assertEqual(self.water.qty_available, 0)
        with self.assertRaises(UserError):
            picking.button_validate()
        self._confirm_receipt(self._inspect(picking, 5, 4, 'PG-02'))
        self.assertEqual(self.water.qty_available, 4)
        backorder = po.picking_ids.filtered(lambda receipt: receipt.backorder_id == picking)
        self.assertEqual(backorder.purchase_id, po)
        self.assertFalse(backorder.homestay_inspection_result)
        self._confirm_receipt(self._inspect(backorder, 6, 6, 'PG-03'))
        self.assertEqual(self.water.qty_available, 10)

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
        sr_over.action_submit()
        with self.assertRaises(ValidationError):
            sr_over.with_user(self.keeper).action_check_availability()
        sr_over.with_user(self.keeper).review_reason = 'Số lượng vượt định mức'
        sr_over.with_user(self.keeper).action_return_for_correction()
        sr_over.line_ids.qty_requested = 3
        sr_over.action_submit()
        sr_over.with_user(self.keeper).action_check_availability()
        self.assertEqual(sr_over.state, 'checked')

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
        self.assertFalse(self.env['stock.picking'].with_user(self.housekeeper).has_access('read'))
        self.assertEqual(sr.read(['purchase_request_count'])[0]['purchase_request_count'], 0)
        sr.action_submit()
        sr.with_user(self.keeper).action_check_availability()
        self.assertEqual(sr.state, 'checked')
        sr.with_user(self.keeper).action_issue_full()
        self.assertEqual(sr.state, 'waiting_transfer')
        self.assertEqual(sr.line_ids.qty_actual, 0)
        self._handover(sr)
        self.assertEqual(sr.state, 'done')
        self.assertEqual(sr.line_ids.qty_actual, 6)
        minibar_qty = self.water.with_context(location=self.minibar_loc.id).qty_available
        self.assertEqual(minibar_qty, 6)

    def test_stock_request_shortage_three_branches(self):
        self._set_stock(self.water, 4)
        sr = self._stock_request(10)
        sr.action_submit()
        sr.with_user(self.keeper).action_check_availability()
        self.assertEqual(sr.state, 'shortage')
        with self.assertRaises(AccessError):
            sr.with_user(self.keeper).action_choose_partial()
        sr.action_choose_partial()
        sr.with_user(self.keeper).action_issue_partial()
        self.assertEqual(sr.line_ids[0].qty_issued, 4)
        self._handover(sr)
        self.assertEqual(sr.state, 'partial_done')
        self.assertEqual(sr.line_ids.qty_actual, 4)
        self.assertFalse(sr.purchase_request_ids)

        waiting = self._stock_request(6)
        waiting.action_submit()
        waiting.with_user(self.keeper).action_check_availability()
        waiting.action_choose_wait()
        waiting.with_user(self.keeper).action_wait_purchase()
        waiting.with_user(self.keeper).action_wait_purchase()
        self.assertEqual(waiting.state, 'waiting_stock')
        self.assertEqual(len(waiting.purchase_request_ids), 1)
        self.assertEqual(waiting.purchase_request_ids.line_ids.qty_requested, 6)
        pr = waiting.sudo().purchase_request_ids
        pr.with_user(self.keeper).action_warehouse_confirm()
        pr.with_user(self.manager).action_approve()
        pr.with_user(self.manager).action_create_po()
        po = pr.purchase_order_ids.with_user(self.manager)
        po.button_confirm()
        self._confirm_receipt(self._inspect(po.picking_ids, 6, 6))
        self.assertEqual(waiting.state, 'checked')
        waiting.with_user(self.keeper).action_issue_full()
        self._handover(waiting)
        self.assertEqual(waiting.state, 'done')
        with self.assertRaises(UserError):
            waiting.with_user(self.keeper).action_issue_full()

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
        sr_cancel.with_user(self.keeper).action_check_availability()
        self.assertEqual(sr_cancel.state, 'shortage')
        with self.assertRaises(AccessError):
            sr_cancel.with_user(self.keeper).action_cancel()
        sr_cancel.cancel_reason = 'Khách không còn nhu cầu'
        sr_cancel.action_cancel()
        self.assertEqual(sr_cancel.state, 'cancelled')

    def test_complaint_waits_for_confirmed_material_handover(self):
        technician = self.env['res.users'].create({
            'name': 'Technician BPMN', 'login': 'technician_bpmn',
            'groups_id': [Command.set([self.env.ref('homestay_booking.group_homestay_maintenance').id])],
        })
        room = self.env['homestay.room'].with_user(self.manager).create({
            'name': 'BPMN 204', 'code': 'BPMN204', 'room_type': 'single',
        })
        complaint = self.env['homestay.complaint'].with_user(self.manager).create({
            'partner_id': self.vendor.id, 'room_id': room.id, 'category': 'equipment',
            'department': 'maintenance',
            'description': 'Thiết bị cần vật tư kho', 'blocks_room': True, 'assigned_user_id': technician.id,
        })
        complaint.action_assign()
        complaint = complaint.with_user(technician)
        complaint.action_start()
        action = complaint.action_view_stock_requests()
        self._set_stock(self.water, 2)
        req = self.env['homestay.stock.request'].with_user(technician).with_context(**action['context']).create({
            'warehouse_id': self.warehouse.id, 'issue_type': 'minibar',
            'source_location_id': self.warehouse.lot_stock_id.id, 'dest_location_id': self.minibar_loc.id,
            'line_ids': [Command.create({'product_id': self.water.id, 'qty_requested': 1})],
        })
        req.action_submit()
        req.with_user(self.keeper).action_check_availability()
        req.with_user(self.keeper).action_issue_full()
        complaint.resolution = 'Đã thử và bàn giao'
        with self.assertRaises(UserError):
            complaint.action_resolve()
        self._handover(req)
        self.assertEqual(req.complaint_id, complaint)
        complaint.action_resolve()
        complaint.with_user(self.manager).action_close()
        self.assertEqual(complaint.state, 'closed')

    def _create_count(self):
        session = self.env['homestay.inventory.count'].with_user(self.manager).create({
            'warehouse_id': self.warehouse.id, 'location_id': self.warehouse.lot_stock_id.id,
            'planned_at': fields.Datetime.now(), 'next_date': fields.Date.add(fields.Date.today(), months=1),
            'counter_a_id': self.counters[0].id, 'counter_b_id': self.counters[1].id,
            'line_ids': [Command.create({'product_id': self.water.id})],
        })
        session.action_publish_plan()
        session.with_user(self.keeper).action_start_count()
        return session

    def _count_as(self, session, counter, quantity):
        entry = self.env['homestay.inventory.count.entry'].with_user(counter).search([
            ('session_id', '=', session.id), ('counter_id', '=', counter.id), ('round_no', '=', session.round_no),
        ])
        self.assertEqual(len(entry), 1)
        entry.write({'quantity': quantity, 'entered': True})
        session.with_user(counter).action_submit_count()

    def test_physical_count_blind_recount_and_approval(self):
        self._set_stock(self.water, 10)
        session = self._create_count()
        first, second = self.counters
        self._count_as(session, first, 8)
        self.assertEqual(len(self.env['homestay.inventory.count.entry'].with_user(second).search([
            ('session_id', '=', session.id),
        ])), 1)
        self._count_as(session, second, 9)
        self.assertEqual(session.round_no, 2)
        self._count_as(session, second, 8)
        self._count_as(session, first, 8)
        self.assertEqual(session.state, 'reconcile')
        self.assertEqual(len(session.entry_ids), 4)
        with self.assertRaises(UserError):
            session.with_user(self.keeper).action_submit_report()
        session.line_ids.with_user(self.keeper).explanation = 'Hai chai bị hỏng trước giờ chốt'
        session.with_user(self.keeper).action_submit_report()
        quant = session.line_ids._get_quant()
        with self.assertRaises(UserError), self.env.cr.savepoint():
            quant.with_user(self.keeper).with_context(inventory_mode=True).inventory_quantity = 8
            quant.with_user(self.keeper).action_apply_inventory()
        session.action_approve()
        with self.assertRaises(AccessError):
            session.with_user(self.keeper).action_apply()
        self._confirm_receipt(self._inspect(self._purchase_order(self._purchase_request(5)).picking_ids, 5, 5))
        session.action_apply()
        self.assertEqual(session.state, 'reconcile')
        self.assertEqual(self.water.qty_available, 15)
        session.with_user(self.keeper).action_submit_report()
        session.action_approve()
        session.action_apply()
        self.assertEqual(session.state, 'done')
        self.assertEqual(self.water.qty_available, 13)
        self.assertEqual(len(session.move_ids), 1)
        with self.assertRaises(UserError):
            session.action_apply()

    def test_physical_count_no_difference_and_rejection(self):
        self._set_stock(self.water, 10)
        session = self._create_count()
        for counter in self.counters:
            self._count_as(session, counter, 10)
        session.with_user(self.keeper).action_submit_report()
        self.assertEqual(session.state, 'done')
        self.assertFalse(session.move_ids)
        rejected = self._create_count()
        for counter in self.counters:
            self._count_as(rejected, counter, 9)
        rejected.line_ids.with_user(self.keeper).explanation = 'Thiếu một chai'
        rejected.with_user(self.keeper).action_submit_report()
        rejected.approval_note = 'Chờ xác minh thêm'
        rejected.action_reject()
        self.assertEqual(rejected.state, 'rejected')
        self.assertFalse(rejected.move_ids)
        self.assertEqual(self.water.qty_available, 10)

    def test_physical_count_accounting_link_and_sod(self):
        self.water.standard_price = 5000.0
        self._set_stock(self.water, 10)
        accountant_group = self.env.ref('homestay_booking.group_homestay_accountant')
        accountant = self.env['res.users'].create({
            'name': 'Kế toán kiểm thử', 'login': 'test.accountant.count@example.invalid',
            'company_id': self.env.company.id, 'company_ids': [Command.set([self.env.company.id])],
            'groups_id': [Command.set([self.env.ref('base.group_user').id, accountant_group.id])],
        })
        session = self._create_count()

        # Blind count: Accountant cannot read session while counting
        self.assertFalse(self.env['homestay.inventory.count'].with_user(accountant).search([('id', '=', session.id)]))

        # Friendly lock error during counting
        quant = session.line_ids._get_quant()
        with self.assertRaises(UserError) as ctx, self.env.cr.savepoint():
            quant.with_user(self.keeper).with_context(inventory_mode=True).inventory_quantity = 9
            quant.with_user(self.keeper).action_apply_inventory()
        self.assertIn(session.name, str(ctx.exception))
        self.assertIn(self.warehouse.lot_stock_id.complete_name, str(ctx.exception))

        # Round 1 mismatch -> Round 2 match -> reconcile
        first, second = self.counters
        self._count_as(session, first, 8)
        self._count_as(session, second, 9)
        self.assertEqual(session.round_no, 2)
        self._count_as(session, first, 8)
        self._count_as(session, second, 8)
        self.assertEqual(session.state, 'reconcile')
        self.assertEqual(session.line_ids.unit_cost, 5000.0)
        self.assertEqual(session.line_ids.difference_value, -10000.0)
        self.assertEqual(session.shortage_value, 10000.0)
        self.assertEqual(session.net_difference_value, -10000.0)

        # Price drift after cutoff does not change frozen unit_cost
        self.water.standard_price = 9999.0
        session.line_ids.with_user(self.keeper).explanation = 'Thiếu 2 chai'
        session.with_user(self.keeper).action_submit_report()
        self.assertEqual(session.line_ids.unit_cost, 5000.0)

        # Accountant can read from reconcile onwards, cannot write/approve/apply
        acct_session = self.env['homestay.inventory.count'].with_user(accountant).browse(session.id)
        self.assertEqual(acct_session.net_difference_value, -10000.0)
        with self.assertRaises(AccessError):
            acct_session.write({'approval_note': 'Hack'})
        with self.assertRaises(AccessError):
            acct_session.action_approve()
        with self.assertRaises(AccessError):
            acct_session.action_apply()

        # SoD: counter cannot self-approve even if also holding Manager group
        manager_group = self.env.ref('homestay_booking.group_homestay_manager')
        first.write({'groups_id': [Command.link(manager_group.id)]})
        with self.assertRaises(AccessError):
            session.with_user(first).action_approve()

        session.with_user(self.manager).action_approve()
        session.with_user(self.manager).action_apply()
        self.assertEqual(session.state, 'done')
        self.assertEqual(acct_session.move_count, 1)

        # Keeper cannot create journal entry
        with self.assertRaises(AccessError):
            session.with_user(self.keeper).action_create_adjustment_journal_entry()

        # Accountant creates draft VAS adjustment journal entry (manual_periodic)
        if acct_session.can_create_adjustment_entry:
            res = acct_session.action_create_adjustment_journal_entry()
            move = self.env['account.move'].sudo().browse(res['res_id'])
            self.assertEqual(move.state, 'draft')
            self.assertEqual(move.homestay_inventory_count_id, session)
            self.assertEqual(sum(move.line_ids.mapped('debit')), 10000.0)
            self.assertEqual(sum(move.line_ids.mapped('credit')), 10000.0)
            with self.assertRaises(UserError):
                acct_session.action_create_adjustment_journal_entry()

        acct_session.action_accountant_mark_reviewed()
        self.assertEqual(acct_session.accountant_review_state, 'reviewed')
        self.assertEqual(acct_session.accountant_reviewed_by_id, accountant)
