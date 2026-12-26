"""Tiện ích dùng chung cho 5 kịch bản quy trình ERP (Bán hàng, Mua hàng, Nhập kho, Xuất kho, Kế toán).

Thiết kế để ghép nối trực tiếp với từng file 01..05 khi chạy qua `odoo shell`.
Mặc định chạy ở chế độ an toàn (savepoint + rollback). Đặt PROCESS_COMMIT=1 nếu muốn lưu dữ liệu.
"""
import os
from uuid import uuid4

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError, ValidationError


class _RollbackSentinel(Exception):
    pass


def setup_process_context(env):
    """Chuẩn bị công ty Pentabug (VND), 6 vai trò demo, kho và dữ liệu nền."""
    company = env['res.company'].search(
        [('name', 'ilike', 'Pentabug'), ('currency_id.name', '=', 'VND')],
        limit=1,
    )
    if not company:
        raise ValueError('Không tìm thấy công ty Pentabug sử dụng tiền tệ VND.')

    ctx = dict(
        env.context,
        allowed_company_ids=[company.id],
        tracking_disable=True,
        mail_notrack=True,
        mail_create_nosubscribe=True,
    )
    env = env(context=ctx)
    company = env['res.company'].browse(company.id)

    def _user_for(key, group_xmlid):
        user = env.ref(f'pentabug_demo_roles.user_{key}', raise_if_not_found=False)
        if user and user.active and company in user.company_ids:
            return user
        login = f'proc.{key}.{uuid4().hex[:6]}@example.invalid'
        return env['res.users'].with_context(no_reset_password=True).create({
            'name': f'[PROC] {key}',
            'login': login,
            'email': login,
            'company_id': company.id,
            'company_ids': [Command.set([company.id])],
            'groups_id': [Command.set([
                env.ref('base.group_user').id,
                env.ref(group_xmlid).id,
            ])],
        })

    users = {
        'manager': _user_for('quanly', 'homestay_booking.group_homestay_manager'),
        'reception': _user_for('letan', 'homestay_booking.group_homestay_reception'),
        'housekeeping': _user_for('buongphong', 'homestay_booking.group_homestay_housekeeping'),
        'keeper': _user_for('thukho', 'homestay_booking.group_homestay_warehouse_keeper'),
        'accountant': _user_for('ketoan', 'homestay_booking.group_homestay_accountant'),
        'maintenance': _user_for('kythuat', 'homestay_booking.group_homestay_maintenance'),
    }

    warehouse = env['stock.warehouse'].sudo().search(
        [('company_id', '=', company.id)], limit=1
    )
    if not warehouse:
        raise ValueError('Công ty Pentabug chưa có kho (stock.warehouse).')

    minibar_loc = env['stock.location'].sudo().search([
        ('company_id', '=', company.id),
        ('usage', '=', 'internal'),
        ('name', 'ilike', 'minibar'),
    ], limit=1)
    if not minibar_loc:
        minibar_loc = env['stock.location'].sudo().create({
            'name': '[PROC] Minibar',
            'location_id': warehouse.view_location_id.id,
            'usage': 'internal',
            'company_id': company.id,
        })

    bank_journal = env['account.journal'].sudo().search([
        ('company_id', '=', company.id),
        ('type', '=', 'bank'),
    ], order='id asc', limit=1)
    cash_journal = env['account.journal'].sudo().search([
        ('company_id', '=', company.id),
        ('type', '=', 'cash'),
    ], order='id asc', limit=1)
    if not bank_journal or not cash_journal:
        raise ValueError('Công ty Pentabug chưa có đủ sổ nhật ký Ngân hàng (bank) và Tiền mặt (cash).')

    def _record_for(xmlid, model, vals):
        rec = env.ref(f'pentabug_seed.{xmlid}', raise_if_not_found=False)
        if rec and (not rec.company_id or rec.company_id == company):
            return rec
        return env[model].sudo().with_company(company).create(dict(vals, company_id=company.id))

    customer = _record_for('customer_demo', 'res.partner', {
        'name': '[PROC] Khách hàng mẫu',
        'phone': '0900000001',
    })
    supplier = _record_for('supplier_demo', 'res.partner', {
        'name': '[PROC] Nhà cung cấp mẫu',
        'supplier_rank': 1,
    })
    # Ưu tiên sản phẩm vật tư đang hoạt động (HP-NUOC) có thuế GTGT đầu vào 10% (TK 1331)
    purchase_tax_10 = env['account.tax'].sudo().search([
        ('company_id', '=', company.id),
        ('type_tax_use', '=', 'purchase'),
        ('amount', '=', 10.0),
        ('active', '=', True),
    ], order='id asc', limit=1)
    water = env.ref('pentabug_seed.item_water', raise_if_not_found=False)
    if not (water and water.active and water.purchase_ok and (not water.company_id or water.company_id == company)):
        water = _record_for('product_water', 'product.product', {
            'name': '[PROC] Nước suối 500ml',
            'type': 'consu',
            'is_storable': True,
            'purchase_ok': True,
            'standard_price': 5000,
            'purchase_method': 'receive',
            'supplier_taxes_id': [Command.set(purchase_tax_10.ids)] if purchase_tax_10 else [Command.clear()],
        })
    if purchase_tax_10 and not water.supplier_taxes_id.filtered(lambda t: t.company_id == company):
        water.sudo().write({'supplier_taxes_id': [Command.link(purchase_tax_10.id)]})
    service_product = _record_for('product_room_service', 'product.product', {
        'name': '[PROC] Dịch vụ lưu trú',
        'type': 'service',
        'taxes_id': [Command.clear()],
    })

    # Đảm bảo có tài khoản doanh thu & chi phí sạch khi chạy hạch toán trên môi trường mới
    if not env['product.supplierinfo'].sudo().search_count([
        ('partner_id', '=', supplier.id),
        ('product_tmpl_id', '=', water.product_tmpl_id.id),
        ('company_id', '=', company.id),
    ]):
        env['product.supplierinfo'].sudo().create({
            'partner_id': supplier.id,
            'product_tmpl_id': water.product_tmpl_id.id,
            'price': 5000,
            'company_id': company.id,
        })

    return {
        'env': env,
        'company': company,
        'users': users,
        'warehouse': warehouse,
        'minibar_loc': minibar_loc,
        'bank_journal': bank_journal,
        'cash_journal': cash_journal,
        'customer': customer,
        'supplier': supplier,
        'water': water,
        'service_product': service_product,
        'commit': os.environ.get('PROCESS_COMMIT') == '1',
    }


def make_temp_room(pc):
    env, company, manager = pc['env'], pc['company'], pc['users']['manager']
    return env['homestay.room'].with_user(manager).with_company(company).create({
        'code': 'P' + uuid4().hex[:6].upper(),
        'name': '[PROC] Phòng thử nghiệm',
        'room_type': 'single',
        'floor': 1,
        'capacity': 2,
        'price_per_hour': 120000,
        'price_per_night': 350000,
        'price_per_day': 600000,
        'company_id': company.id,
    })


def set_stock(pc, product, qty, location=None):
    env, company, keeper = pc['env'], pc['company'], pc['users']['keeper']
    loc = location or pc['warehouse'].lot_stock_id
    quant = env['stock.quant'].with_user(keeper).with_company(company).with_context(
        inventory_mode=True
    ).create({
        'product_id': product.id,
        'location_id': loc.id,
        'inventory_quantity': qty,
    })
    quant.action_apply_inventory()
    return product.with_company(company).with_context(location=loc.id).qty_available


def create_approved_pr(pc, product=None, qty=10, price=5000):
    env, company = pc['env'], pc['company']
    housekeeping = pc['users']['housekeeping']
    keeper = pc['users']['keeper']
    manager = pc['users']['manager']
    item = product or pc['water']

    pr = env['homestay.purchase.request'].with_user(housekeeping).with_company(company).create({
        'warehouse_id': pc['warehouse'].id,
        'reason': '[PROC] Bổ sung vật tư định kỳ',
        'needed_date': fields.Date.today(),
        'line_ids': [Command.create({
            'product_id': item.id,
            'qty_requested': qty,
            'vendor_id': pc['supplier'].id,
            'estimated_unit_price': price,
        })],
    })
    if hasattr(pr, 'action_warehouse_confirm'):
        pr.action_submit_warehouse()
        pr.with_user(keeper).action_warehouse_confirm()
    else:
        pr.action_submit_for_approval()
    pr.with_user(manager).action_approve()
    return pr


def inspect_receipt(pc, picking, delivered, accepted, ref='PG-PROC', note='Kiểm tra quy cách đạt chuẩn'):
    keeper = pc['users']['keeper']
    p = picking.with_user(keeper)
    p.write({
        'homestay_delivery_ref': ref,
        'homestay_delivery_date': fields.Date.today(),
        'homestay_supplier_followup': 'Theo dõi giao bù phần thiếu (nếu có)',
    })
    p.move_ids.write({
        'homestay_delivered_qty': delivered,
        'homestay_accepted_qty': accepted,
        'homestay_inspection_note': note,
    })
    p.action_homestay_inspect()
    return p


def validate_receipt(pc, picking):
    keeper = pc['users']['keeper']
    p = picking.with_user(keeper)
    action = p.button_validate()
    if isinstance(action, dict) and action.get('res_model') == 'stock.backorder.confirmation':
        wizard = pc['env'][action['res_model']].with_user(keeper).with_context(**action['context']).create({})
        wizard.process()
    assert p.state == 'done', f'Phiếu nhập chưa hoàn tất: state={p.state}'
    return p


def complete_handover(pc, sr):
    keeper = pc['users']['keeper']
    picking = sr.sudo().picking_ids.with_user(keeper)
    try:
        picking.button_validate()
    except UserError:
        print('  [GUARD] Chặn Validate phiếu xuất trước khi bàn giao (đúng BPMN)')
    else:
        raise AssertionError('Không chặn Validate phiếu xuất trước khi người nhận xác nhận!')

    picking.action_homestay_prepare_issue()
    try:
        sr.with_user(keeper).action_confirm_handover()
    except AccessError:
        print('  [GUARD] Chặn Thủ kho ký nhận thay người yêu cầu (đúng RBAC)')
    else:
        raise AssertionError('Không chặn Thủ kho xác nhận bàn giao thay!')

    sr.action_confirm_handover()
    picking.button_validate()
    assert picking.state == 'done', f'Phiếu xuất chưa hoàn tất: state={picking.state}'
    return picking


_PROCESS_RESULTS = globals().setdefault('_PROCESS_RESULTS', [])


def execute_process(pc, label, fn):
    env = pc['env']
    print(f'\n==================== {label} ====================', flush=True)
    ok = False
    try:
        with env.cr.savepoint():
            fn(pc)
            if not pc['commit']:
                raise _RollbackSentinel()
        ok = True
        print(f'==> [PASS | COMMITTED] {label}', flush=True)
    except _RollbackSentinel:
        ok = True
        print(f'==> [PASS | ROLLBACK] {label} (dữ liệu thử đã dọn sạch)', flush=True)
    except Exception as exc:
        import traceback
        traceback.print_exc()
        print(f'==> [FAIL] {label}: {type(exc).__name__}: {exc}', flush=True)
    finally:
        env.invalidate_all()
        _PROCESS_RESULTS.append((label, ok))
    return ok


_PC = setup_process_context(env)
print(
    f"Ngữ cảnh sẵn sàng: company={_PC['company'].name} | "
    f"warehouse={_PC['warehouse'].name} | "
    f"journal={_PC['bank_journal'].name}/{_PC['cash_journal'].name} | "
    f"mode={'COMMIT' if _PC['commit'] else 'DRY-RUN (ROLLBACK)'}",
    flush=True,
)
