from odoo import api, Command, SUPERUSER_ID


DEMO_COUNTER_LOGINS = (
    'demo.letan@hoaphuong.invalid',
    'demo.buongphong@hoaphuong.invalid',
    'demo.kythuat@hoaphuong.invalid',
)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})

    # 1. Backfill unit_cost & recompute financial summary for existing counted sessions
    lines = env['homestay.inventory.count.line'].search([
        ('session_id.cutoff_at', '!=', False),
        ('unit_cost', '=', 0.0),
    ])
    for line in lines:
        cost = line.product_id.with_company(line.company_id).standard_price or 0.0
        if cost:
            cr.execute(
                'UPDATE homestay_inventory_count_line SET unit_cost = %s WHERE id = %s',
                [cost, line.id],
            )
    if lines:
        lines.invalidate_recordset(['unit_cost'])
        for fname in ('difference', 'difference_value'):
            env.add_to_compute(lines._fields[fname], lines)
        sessions = lines.mapped('session_id')
        for fname in ('has_difference', 'surplus_value', 'shortage_value', 'net_difference_value'):
            env.add_to_compute(sessions._fields[fname], sessions)
        env.flush_all()

    # 2. Idempotently grant group_inventory_counter to operational demo accounts (not Manager/Keeper/Accountant)
    counter_group = env.ref('homestay_inventory_ops.group_inventory_counter', raise_if_not_found=False)
    if counter_group:
        users = env['res.users'].search([
            ('login', 'in', DEMO_COUNTER_LOGINS),
            ('active', '=', True),
        ])
        for user in users:
            if counter_group not in user.groups_id:
                user.write({'groups_id': [Command.link(counter_group.id)]})
