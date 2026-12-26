"""Kiểm thử nghiệp vụ bằng bản ghi tạm, sau mỗi luồng rollback toàn bộ giao dịch."""
from datetime import datetime, timedelta
from unittest.mock import patch
from uuid import uuid4
from odoo import Command, fields

company = env['res.company'].search([('name', 'ilike', 'Pentabug'), ('currency_id.name', '=', 'VND')], limit=1)
if not company:
    raise ValueError('Không tìm thấy công ty Pentabug dùng VND.')
ctx = dict(env.context, allowed_company_ids=[company.id], tracking_disable=True,
           mail_notrack=True, mail_create_nosubscribe=True)
env = env(context=ctx)
company = env['res.company'].browse(company.id)


def user_for(key, group):
    user = env.ref('pentabug_demo_roles.user_%s' % key, raise_if_not_found=False)
    if user and company in user.company_ids:
        return user
    login = 'smoke.%s.%s' % (key, uuid4().hex[:6])
    return env['res.users'].with_context(no_reset_password=True).create({
        'name': '[TEST] %s' % key, 'login': login, 'email': '%s@example.invalid' % login,
        'company_id': company.id, 'company_ids': [Command.set(company.ids)],
        'groups_id': [Command.set(env.ref('homestay_booking.group_homestay_%s' % group).ids)],
    })


def record_for(xmlid, model, vals):
    record = env.ref('pentabug_seed.%s' % xmlid, raise_if_not_found=False)
    if record and (not record.company_id or record.company_id == company):
        return record
    return env[model].with_company(company).create(dict(vals, company_id=company.id))


manager = user_for('quanly', 'manager')
reception = user_for('letan', 'reception')
housekeeping = user_for('buongphong', 'housekeeping')
keeper = user_for('thukho', 'warehouse_keeper')
accountant = user_for('ketoan', 'accountant')
customer = record_for('customer_demo', 'res.partner', {'name': '[TEST] Khách tạm'})
supplier = record_for('supplier_demo', 'res.partner', {'name': '[TEST] NCC tạm', 'supplier_rank': 1})
water = record_for('product_water', 'product.product', {
    'name': '[TEST] Nước suối', 'type': 'consu', 'is_storable': True,
    'purchase_ok': True, 'purchase_method': 'receive', 'supplier_taxes_id': [Command.clear()],
})
service_product = record_for('product_room_service', 'product.product', {
    'name': '[TEST] Tiền phòng', 'type': 'service', 'taxes_id': [Command.clear()],
})
failed = []


class RollbackScenario(Exception):
    pass


def run(label, task):
    print('\n=== %s ===' % label, flush=True)
    try:
        with env.cr.savepoint():
            task()
            raise RollbackScenario
    except RollbackScenario:
        pass
    except Exception as exc:
        failed.append(label)
        import traceback
        traceback.print_exc()
        print('LỖI %s: %s: %s' % (label, type(exc).__name__, exc), flush=True)
    finally:
        env.invalidate_all()
        print('Đã rollback dữ liệu thử của luồng %s.' % label, flush=True)

def sale():
    now = datetime.utcnow().replace(microsecond=0)
    code = 'T-' + uuid4().hex[:8].upper()
    room = env['homestay.room'].with_user(manager).with_company(company).create({
        'code': code, 'name': 'Phòng kiểm thử tạm', 'company_id': company.id,
        'price_per_hour': 100000, 'price_per_night': 350000,
    })
    booking = env['homestay.booking'].with_user(reception).with_company(company).create({
        'guest_name': '[TEST] Khách tạm', 'partner_id': customer.id,
        'guest_id_card': '000000000001', 'id_card_verified': True,
        'company_id': company.id, 'room_id': room.id, 'pricing_type': 'overnight',
        'planned_checkin_datetime': now - timedelta(hours=1),
        'planned_checkout_datetime': now + timedelta(hours=3),
    })
    booking.action_confirm()
    print('OK: tạo và xác nhận phiếu bằng lễ tân', flush=True)
    booking.payment_ids = [(0, 0, {'payment_type': 'deposit', 'amount': 300000, 'method': 'cash'})]
    booking.service_line_ids = [(0, 0, {'name': '[TEST] Giặt ủi', 'quantity': 1, 'unit_price': 50000})]
    print('OK: lễ tân ghi cọc và dịch vụ', flush=True)
    with patch.object(fields.Datetime, 'now', return_value=now - timedelta(minutes=5)):
        booking.action_checkin()
    with patch.object(fields.Datetime, 'now', return_value=now):
        booking.action_checkout()
    booking.invalidate_recordset()
    if booking.currency_id.compare_amounts(booking.total_amount, 400000):
        raise ValueError('Tổng sau checkout không bằng 400.000 VND.')
    if booking.currency_id.compare_amounts(booking.balance_due, 100000):
        raise ValueError('Số dư sau cọc không bằng 100.000 VND.')
    print('OK: check-in/checkout; tổng 400.000, còn thiếu 100.000 VND', flush=True)
    acct_booking = booking.with_user(accountant)
    acct_booking.write({'invoice_product_id': service_product.id})
    action = acct_booking.action_create_invoice()
    invoice = env['account.move'].with_user(accountant).browse(action['res_id'])
    if booking.currency_id.compare_amounts(invoice.amount_total, 400000):
        raise ValueError('Tổng hóa đơn không khớp phiếu.')
    print('OK: kế toán tạo hóa đơn nháp khớp tổng phiếu', flush=True)
    invoice.action_post()
    acct_booking.action_sync_receipts()
    invoice.invalidate_recordset(['amount_residual'])
    if booking.currency_id.compare_amounts(invoice.amount_residual, 100000):
        raise ValueError('Số dư hóa đơn sau đối soát không bằng 100.000 VND.')
    print('OK: xác nhận hóa đơn, đối soát cọc; còn thiếu 100.000 VND', flush=True)
    from odoo.exceptions import UserError
    try:
        acct_booking.action_sync_receipts()
    except UserError:
        print('OK: chặn đối soát lại khoản cọc', flush=True)
    else:
        raise ValueError('Đối soát lặp không bị chặn.')

def purchase():
    po_model = env['purchase.order'].with_user(manager).with_company(company)
    incoming = env['stock.picking.type'].with_user(manager).search([
        ('company_id', '=', company.id), ('code', '=', 'incoming'), ('warehouse_id', '!=', False),
    ], limit=1)
    if not incoming:
        raise ValueError('Không tìm thấy loại hoạt động nhập kho.')
    order = po_model.create({'partner_id': supplier.id, 'company_id': company.id,
        'currency_id': company.currency_id.id, 'picking_type_id': incoming.id,
        'order_line': [(0, 0, {'product_id': water.id, 'name': '[TEST] Nước uống',
            'product_qty': 2, 'product_uom': water.uom_po_id.id, 'price_unit': 5000,
            'date_planned': fields.Datetime.now(), 'taxes_id': [(5, 0, 0)]})]})
    order.button_confirm()
    print('OK: tạo và xác nhận đơn mua tạm', flush=True)
    picking = order.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel'))
    if len(picking) != 1:
        raise ValueError('Không tìm thấy đúng một phiếu nhập kho.')
    before = water.with_company(company).with_context(location=incoming.default_location_dest_id.id).qty_available
    picking.action_assign()
    for move in picking.move_ids:
        move.quantity = move.product_uom_qty
    result = picking.button_validate()
    if picking.state != 'done':
        raise ValueError('Nhập kho cần thao tác bổ sung (wizard): %s' % (result,))
    water.invalidate_recordset()
    after = water.with_company(company).with_context(location=incoming.default_location_dest_id.id).qty_available
    if abs(after - before - 2) > 0.0001:
        raise ValueError('Tồn kho không tăng đúng 2 đơn vị: %s -> %s' % (before, after))
    print('OK: xác nhận nhập, tồn kho tăng 2 đơn vị', flush=True)
    order.action_create_invoice()
    bills = order.invoice_ids.filtered(lambda move: move.move_type == 'in_invoice')
    if not bills:
        raise ValueError('Chưa tạo được hóa đơn nhà cung cấp.')
    print('OK: tạo hóa đơn nhà cung cấp (nháp)', flush=True)

def purchase_request_and_stock_ops():
    warehouse = env['stock.warehouse'].with_user(manager).search([('company_id', '=', company.id)], limit=1)
    minibar = env['stock.location'].sudo().search([
        ('company_id', '=', company.id), ('usage', '=', 'internal'), ('name', 'ilike', 'minibar'),
    ], limit=1)
    if not minibar:
        minibar = env['stock.location'].create({
            'name': '[TEST] Minibar', 'location_id': warehouse.view_location_id.id,
            'usage': 'internal', 'company_id': company.id,
        })
    # 1. Yêu cầu mua hàng (BPMN 3.3): Buồng phòng tạo -> Thủ kho check -> Quản lý duyệt -> Tạo PO
    pr = env['homestay.purchase.request'].with_user(housekeeping).with_company(company).create({
        'warehouse_id': warehouse.id,
        'reason': '[TEST] Đề xuất mua nước uống',
        'needed_date': fields.Date.today(),
        'line_ids': [(0, 0, {
            'product_id': water.id, 'qty_requested': 5, 'vendor_id': supplier.id, 'estimated_unit_price': 5000,
        })],
    })
    pr.action_submit_warehouse()
    pr.with_user(keeper).action_warehouse_confirm()
    pr.with_user(manager).action_approve()
    pr.with_user(manager).action_create_po()
    if pr.state != 'po_created' or len(pr.with_user(manager).purchase_order_ids) != 1:
        raise ValueError('Chưa tạo được PO từ yêu cầu mua hàng.')
    print('OK: luồng Yêu cầu mua hàng -> Thủ kho -> Quản lý -> PO', flush=True)

    # Thiết lập tồn đầu vào cho phép thử. Kiểm kho hai người nằm trong test của addon.
    quant = env['stock.quant'].with_user(keeper).with_company(company).with_context(inventory_mode=True).create({
        'product_id': water.id,
        'location_id': warehouse.lot_stock_id.id,
        'inventory_quantity': 6,
    })
    quant.action_apply_inventory()
    avail = water.with_company(company).with_context(location=warehouse.lot_stock_id.id).free_qty
    if avail < 6:
        raise ValueError('Kiểm kê chưa cập nhật tồn khả dụng: %s' % avail)
    print('OK: thiết lập tồn đầu vào cho yêu cầu xuất', flush=True)

    # 3. Xuất kho thiếu hàng 3 nhánh (BPMN 3.7)
    sr = env['homestay.stock.request'].with_user(housekeeping).with_company(company).create({
        'warehouse_id': warehouse.id,
        'issue_type': 'minibar',
        'source_location_id': warehouse.lot_stock_id.id,
        'dest_location_id': minibar.id,
        'line_ids': [(0, 0, {'product_id': water.id, 'qty_requested': 10})],
    })
    sr.action_submit()
    sr.with_user(keeper).action_check_availability()
    if sr.state != 'shortage':
        raise ValueError('Yêu cầu xuất không nhận diện đúng thiếu hàng.')
    sr.action_choose_partial()
    sr.with_user(keeper).action_issue_partial()
    picking = sr.with_user(keeper).picking_ids
    picking.action_homestay_prepare_issue()
    sr.action_confirm_handover()
    picking.button_validate()
    if sr.state != 'partial_done' or sr.purchase_request_ids:
        raise ValueError('Nhánh xuất một phần không đúng trạng thái hoặc đã tạo mua bù.')

    waiting = env['homestay.stock.request'].with_user(housekeeping).with_company(company).create({
        'warehouse_id': warehouse.id, 'issue_type': 'minibar', 'source_location_id': warehouse.lot_stock_id.id,
        'dest_location_id': minibar.id, 'line_ids': [(0, 0, {'product_id': water.id, 'qty_requested': 10})],
    })
    waiting.action_submit()
    waiting.with_user(keeper).action_check_availability()
    waiting.action_choose_wait()
    waiting.with_user(keeper).action_wait_purchase()
    if waiting.state != 'waiting_stock' or not waiting.purchase_request_ids:
        raise ValueError('Nhánh chờ nhập hàng chưa sinh yêu cầu mua hàng.')
    print('OK: xuất kho thiếu hàng (Xuất 1 phần + Chờ nhập lập YCMH)', flush=True)

run('BÁN PHÒNG', sale)
run('MUA HÀNG', purchase)
run('KHO & YÊU CẦU', purchase_request_and_stock_ops)
env.cr.rollback()
print('\nTỔNG KẾT: ' + ('Cần xử lý: ' + ', '.join(failed) if failed else 'Ba luồng đã qua các bước kiểm tra.'), flush=True)
if failed:
    raise RuntimeError('Có luồng kiểm thử thất bại; xem chi tiết phía trên.')
