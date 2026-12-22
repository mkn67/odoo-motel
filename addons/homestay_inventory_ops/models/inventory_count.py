import math

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import float_compare, float_is_zero


MANAGER = 'homestay_booking.group_homestay_manager'
KEEPER = 'homestay_booking.group_homestay_warehouse_keeper'
COUNTER = 'homestay_inventory_ops.group_inventory_counter'
REVIEWERS = '%s,%s' % (MANAGER, KEEPER)
ACTIVE = ('counting', 'reconcile', 'approval', 'approved')
_COUNT_APPLY = object()
_COUNT_WORK = object()


def _lock_locations(locations):
    # A versioned lock even when no quant exists yet. Stock transfers take the same lock.
    ids = tuple(sorted(locations.filtered(lambda location: location.usage == 'internal').ids))
    if ids:
        locations.env.cr.execute('SELECT id FROM stock_location WHERE id IN %s ORDER BY id FOR NO KEY UPDATE', [ids])
        locations.env.cr.execute('UPDATE stock_location SET id = id WHERE id IN %s', [ids])


class InventoryCount(models.Model):
    _name = 'homestay.inventory.count'
    _description = 'Phiên kiểm kho nhà nghỉ'
    _inherit = ['mail.thread']
    _order = 'id desc'
    _check_company_auto = True

    name = fields.Char(string='Mã phiên', required=True, readonly=True, copy=False, default='New')
    company_id = fields.Many2one('res.company', string='Công ty', required=True, default=lambda self: self.env.company)
    warehouse_id = fields.Many2one('stock.warehouse', string='Kho', required=True, check_company=True)
    warehouse_root_id = fields.Many2one(related='warehouse_id.view_location_id')
    location_id = fields.Many2one('stock.location', string='Vị trí đếm', required=True, check_company=True,
                                 domain="[('id', 'child_of', warehouse_root_id), ('usage', '=', 'internal')]")
    planned_at = fields.Datetime(string='Giờ dự kiến', required=True)
    cutoff_at = fields.Datetime(string='Giờ chốt thực tế', readonly=True, copy=False)
    next_date = fields.Date(string='Ngày kiểm kho tiếp theo', tracking=True)
    manager_id = fields.Many2one('res.users', string='Quản lý phụ trách', readonly=True, copy=False)
    counter_a_id = fields.Many2one('res.users', string='Người đếm thứ nhất', required=True)
    counter_b_id = fields.Many2one('res.users', string='Người đếm thứ hai', required=True)
    line_ids = fields.One2many('homestay.inventory.count.line', 'session_id', string='Phạm vi và chênh lệch')
    entry_ids = fields.One2many('homestay.inventory.count.entry', 'session_id', string='Bảng đếm riêng', readonly=True)
    move_ids = fields.One2many('stock.move', 'homestay_inventory_count_id', string='Dịch chuyển điều chỉnh', readonly=True,
                              groups=REVIEWERS)
    approval_note = fields.Text(string='Lý do không duyệt', tracking=True)
    approved_by_id = fields.Many2one('res.users', string='Người duyệt', readonly=True, copy=False)
    completed_by_id = fields.Many2one('res.users', string='Người đóng phiên', readonly=True, copy=False)
    completed_at = fields.Datetime(string='Đã đóng lúc', readonly=True, copy=False)
    round_no = fields.Integer(string='Lượt đếm', default=0, readonly=True, copy=False)
    state = fields.Selection([
        ('draft', 'Kế hoạch'), ('planned', 'Chờ chốt tồn'), ('counting', 'Đếm độc lập'),
        ('reconcile', 'Đối chiếu và giải trình'), ('approval', 'Chờ duyệt điều chỉnh'),
        ('approved', 'Đã duyệt điều chỉnh'), ('done', 'Hoàn tất'), ('rejected', 'Không điều chỉnh'),
    ], string='Trạng thái', required=True, default='draft', readonly=True, tracking=True, copy=False, index=True)

    def _require_role(self, group, alternate=None):
        if not self.env.user.has_group(group) and not (alternate and self.env.user.has_group(alternate)):
            raise AccessError(_('Vai trò hiện tại không được thực hiện bước kiểm kho này.'))

    @api.model_create_multi
    def create(self, vals_list):
        self._require_role(MANAGER)
        for vals in vals_list:
            vals.update(name=self.env['ir.sequence'].next_by_code(self._name), manager_id=self.env.uid,
                        state='draft', round_no=0, cutoff_at=False, approved_by_id=False, completed_by_id=False,
                        completed_at=False, entry_ids=[], move_ids=[])
        return super().create(vals_list)

    def _lock(self, access='write'):
        self.check_access(access)
        if self.ids:
            self.flush_recordset()
            self.env.cr.execute(
                'SELECT id FROM homestay_inventory_count WHERE id IN %s ORDER BY id FOR NO KEY UPDATE',
                [tuple(self.ids)],
            )
            self.env.cr.execute('UPDATE homestay_inventory_count SET id = id WHERE id IN %s', [tuple(self.ids)])
            self.invalidate_recordset()

    def write(self, vals):
        self._lock()
        if self.env.user.has_group(KEEPER) and set(vals) == {'line_ids'} and all(
            command[0] == fields.Command.UPDATE and set(command[2]) == {'explanation'}
            and command[1] in self.line_ids.ids for command in vals['line_ids']
        ):
            return super().write(vals)
        plan_fields = {'warehouse_id', 'location_id', 'company_id', 'planned_at', 'counter_a_id', 'counter_b_id', 'line_ids'}
        if set(vals) - plan_fields - {'next_date', 'approval_note'}:
            raise AccessError(_('Hãy dùng nút nghiệp vụ để xử lý phiên kiểm kho.'))
        self._require_role(MANAGER)
        if plan_fields & vals.keys() and self.filtered(lambda session: session.state != 'draft'):
            raise UserError(_('Phạm vi và người đếm đã được khóa sau khi gửi kế hoạch.'))
        if 'approval_note' in vals and self.filtered(lambda session: session.state != 'approval'):
            raise UserError(_('Ghi lý do từ chối khi phiên đang chờ duyệt.'))
        return super().write(vals)

    def unlink(self):
        self._require_role(MANAGER)
        self._lock()
        if self.filtered(lambda session: session.state != 'draft'):
            raise UserError(_('Giữ lại hồ sơ phiên kiểm kho đã gửi.'))
        return super().unlink()

    def action_publish_plan(self):
        self.ensure_one()
        self._require_role(MANAGER)
        self._lock()
        if self.state != 'draft' or not self.line_ids:
            raise UserError(_('Kế hoạch phải ở trạng thái Nháp và có danh sách cần đếm.'))
        if self.counter_a_id == self.counter_b_id:
            raise ValidationError(_('Cần hai người đếm khác nhau.'))
        for person in self.counter_a_id | self.counter_b_id:
            if not person.with_user(person).has_group(COUNTER) or self.company_id not in person.company_ids:
                raise ValidationError(_('Người đếm phải có vai trò Kiểm đếm và quyền vào công ty của phiên.'))
        if self.location_id.usage != 'internal' or not self.location_id.parent_path.startswith(
            self.warehouse_id.view_location_id.parent_path
        ):
            raise ValidationError(_('Vị trí kiểm đếm phải là vị trí nội bộ thuộc kho của phiên.'))
        self.line_ids._check_scope()
        super().write({'state': 'planned'})
        self.sudo().with_context(mail_notify_force_send=False).message_post(body=_('Kế hoạch kiểm kho đã gửi cho hai người đếm.'),
                          partner_ids=(self.counter_a_id | self.counter_b_id).partner_id.ids)
        return True

    def action_start_count(self):
        self.ensure_one()
        self._require_role(KEEPER, MANAGER)
        self._lock()
        if self.state != 'planned':
            raise UserError(_('Chỉ chốt tồn khi đã gửi kế hoạch.'))
        _lock_locations(self.location_id)
        others = self.line_ids._scope_candidates().filtered(lambda line: line.session_id != self)
        if any(line._stock_key() in {other._stock_key() for other in others} for line in self.line_ids):
            raise UserError(_('Đã có phiên kiểm kho đang mở cho một phần của phạm vi này.'))
        for line in self.line_ids:
            quant = line._get_quant()
            if quant.inventory_quantity_set:
                raise UserError(_('Đang có số kiểm kê Odoo chờ áp dụng trong phạm vi. Hãy xử lý trước khi chốt.'))
            line.with_context(_homestay_count=_COUNT_WORK).write({'cutoff_qty': quant.quantity})
        super().write({'state': 'counting', 'cutoff_at': fields.Datetime.now()})
        for line in self.line_ids:
            line.with_context(_homestay_count=_COUNT_WORK).write({
                'cutoff_movement_line_ids': [fields.Command.set(line._moves_since_cutoff().ids)],
            })
        self._new_round(self.line_ids)
        return True

    def _new_round(self, lines):
        self.ensure_one()
        super().write({'round_no': self.round_no + 1})
        self.env['homestay.inventory.count.entry'].sudo().with_context(_homestay_count=_COUNT_WORK).create([
            {'line_id': line.id, 'round_no': self.round_no, 'counter_id': counter.id}
            for line in lines for counter in self.counter_a_id | self.counter_b_id
        ])

    def action_submit_count(self):
        self.ensure_one()
        self._require_role(COUNTER)
        self._lock(access='read')
        if self.state != 'counting' or self.env.user not in (self.counter_a_id | self.counter_b_id):
            raise AccessError(_('Chỉ người được phân công được nộp lượt đếm đang mở.'))
        session = self.sudo()
        entries = session.entry_ids.filtered(lambda entry: entry.round_no == session.round_no)
        mine = entries.filtered(lambda entry: entry.counter_id.id == self.env.uid)
        if not mine or mine.filtered(lambda entry: not entry.entered or entry.submitted_at):
            raise UserError(_('Hãy lưu đủ các dòng đếm còn mở trước khi nộp.'))
        mine.with_context(_homestay_count=_COUNT_WORK).write({'submitted_at': fields.Datetime.now()})
        if entries.filtered(lambda entry: not entry.submitted_at):
            return True
        entries.with_context(_homestay_count=_COUNT_WORK).write({'released': True})
        mismatch = self.env['homestay.inventory.count.line'].sudo()
        for line in entries.line_id:
            first, second = entries.filtered(lambda entry: entry.line_id == line).sorted('id')
            if float_compare(first.quantity, second.quantity, precision_rounding=line.product_id.uom_id.rounding):
                mismatch |= line
            else:
                line.with_context(_homestay_count=_COUNT_WORK).write({'agreed_qty': first.quantity})
        if mismatch:
            session._new_round(mismatch)
            session.sudo().with_context(mail_notify_force_send=False).message_post(body=_('Hai bảng đếm còn lệch. Đã mở lượt đếm lại cho các dòng lệch.'))
        else:
            super(InventoryCount, session).write({'state': 'reconcile'})
        return True

    def action_view_own_entries(self):
        self.ensure_one()
        self.check_access('read')
        self._require_role(COUNTER)
        view = self.env.ref('homestay_inventory_ops.view_homestay_count_entry_list')
        return {'name': _('Bảng đếm của tôi'), 'type': 'ir.actions.act_window',
                'res_model': 'homestay.inventory.count.entry', 'views': [(view.id, 'list')],
                'domain': [('session_id', '=', self.id), ('counter_id', '=', self.env.uid),
                           ('round_no', '=', self.round_no)]}

    def action_view_physical_inventory(self):
        self.ensure_one()
        self._require_role(KEEPER, MANAGER)
        self.check_access('read')
        return {
            'name': _('Tồn kho trong phạm vi kiểm đếm'), 'type': 'ir.actions.act_window',
            'res_model': 'stock.quant', 'view_mode': 'list,form',
            'domain': [('id', 'in', [line._get_quant().id for line in self.line_ids if line._get_quant()])],
        }

    def action_submit_report(self):
        self.ensure_one()
        self._require_role(KEEPER, MANAGER)
        self._lock()
        if self.state != 'reconcile':
            raise UserError(_('Chỉ lập báo cáo khi hai bảng đếm đã thống nhất.'))
        if self.line_ids.filtered(lambda line: line._has_difference() and not line.explanation):
            raise UserError(_('Hãy giải trình từng dòng có chênh lệch.'))
        _lock_locations(self.location_id)
        for line in self.line_ids:
            quant = line._get_quant()
            line.with_context(_homestay_count=_COUNT_WORK).write({
                'review_qty': quant.quantity,
                'movement_line_ids': [fields.Command.set(line._moves_since_cutoff().ids)],
            })
        if not self.line_ids.filtered(lambda line: line._has_difference()):
            return self._finish('done')
        return super().write({'state': 'approval', 'approval_note': False})

    def action_approve(self):
        self.ensure_one()
        self._require_role(MANAGER)
        self._lock()
        if self.state != 'approval':
            raise UserError(_('Chỉ duyệt báo cáo kiểm kho đang chờ duyệt.'))
        return super().write({'state': 'approved', 'approved_by_id': self.env.uid})

    def action_reject(self):
        self.ensure_one()
        self._require_role(MANAGER)
        self._lock()
        if self.state != 'approval' or not self.approval_note:
            raise UserError(_('Hãy ghi lý do khi từ chối báo cáo đang chờ duyệt.'))
        return self._finish('rejected')

    def action_apply(self):
        self.ensure_one()
        self._require_role(MANAGER)
        self._lock()
        if self.state != 'approved':
            raise UserError(_('Chỉ áp dụng phiên đã được Quản lý duyệt.'))
        _lock_locations(self.location_id)
        for line in self.line_ids:
            if (float_compare(line._get_quant().quantity, line.review_qty, precision_rounding=line.product_id.uom_id.rounding)
                or set(line._moves_since_cutoff().ids) != set(line.movement_line_ids.ids)):
                self.sudo().with_context(mail_notify_force_send=False).message_post(body=_('Có biến động sau báo cáo. Thủ kho cần đối chiếu và gửi duyệt lại.'))
                return super().write({'state': 'reconcile', 'approved_by_id': False})
        ctx = {'inventory_mode': True, '_homestay_count_apply': _COUNT_APPLY,
               'inventory_name': self.name, '_homestay_count_id': self.id}
        for line in self.line_ids.filtered(lambda item: item._has_difference()):
            quant = line._get_quant()
            target = quant.quantity + line.difference
            if float_compare(target, 0, precision_rounding=line.product_id.uom_id.rounding) < 0:
                raise UserError(_('Tồn dự kiến âm sau điều chỉnh. Cần xử lý nghiệp vụ trước khi áp dụng.'))
            if not quant:
                quant = self.env['stock.quant'].with_context(**ctx).create({
                    'product_id': line.product_id.id, 'location_id': self.location_id.id, 'lot_id': line.lot_id.id,
                    'package_id': line.package_id.id, 'owner_id': line.owner_id.id,
                    'inventory_quantity': target,
                })
            else:
                quant.with_context(**ctx).inventory_quantity = target
            quant.with_context(**ctx)._apply_inventory()
        return self._finish('done')

    def _finish(self, state):
        if self.next_date:
            self.line_ids._existing_quants().write({'inventory_date': self.next_date})
        return super().write({'state': state, 'completed_by_id': self.env.uid, 'completed_at': fields.Datetime.now()})


class InventoryCountLine(models.Model):
    _name = 'homestay.inventory.count.line'
    _description = 'Phạm vi phiên kiểm kho nhà nghỉ'
    _check_company_auto = True

    session_id = fields.Many2one('homestay.inventory.count', string='Phiên kiểm kho', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='session_id.company_id', store=True, index=True)
    location_id = fields.Many2one(related='session_id.location_id', store=True, index=True, string='Vị trí')
    product_id = fields.Many2one('product.product', string='Sản phẩm', required=True, check_company=True, index=True)
    lot_id = fields.Many2one('stock.lot', string='Lô / số sê-ri', check_company=True,
                             domain="[('product_id', '=', product_id)]")
    package_id = fields.Many2one('stock.quant.package', string='Kiện hàng', check_company=True)
    owner_id = fields.Many2one('res.partner', string='Chủ sở hữu', check_company=True)
    cutoff_qty = fields.Float(string='Tồn tại giờ chốt', readonly=True, groups=REVIEWERS)
    agreed_qty = fields.Float(string='Số đếm thống nhất', readonly=True, groups=REVIEWERS)
    difference = fields.Float(string='Chênh lệch tại giờ chốt', compute='_compute_difference', groups=REVIEWERS)
    review_qty = fields.Float(string='Tồn khi đối chiếu', readonly=True, groups=REVIEWERS)
    proposed_qty = fields.Float(string='Tồn sau điều chỉnh theo báo cáo', compute='_compute_difference', groups=REVIEWERS)
    explanation = fields.Text(string='Giải trình', groups=REVIEWERS)
    movement_line_ids = fields.Many2many('stock.move.line', string='Chi tiết nhập xuất từ giờ chốt', readonly=True, groups=REVIEWERS)
    cutoff_movement_line_ids = fields.Many2many(
        'stock.move.line', 'homestay_count_cutoff_move_line_rel',
        string='Dịch chuyển đã ghi tại giờ chốt', readonly=True, groups=REVIEWERS,
    )

    @api.depends('agreed_qty', 'cutoff_qty', 'review_qty', 'session_id.state')
    def _compute_difference(self):
        for line in self:
            line.difference = line.agreed_qty - line.cutoff_qty if line.session_id.state not in ('draft', 'planned', 'counting') else 0
            line.proposed_qty = line.review_qty + line.difference

    def _has_difference(self):
        self.ensure_one()
        return not float_is_zero(self.difference, precision_rounding=self.product_id.uom_id.rounding)

    def _stock_key(self):
        self.ensure_one()
        return (self.location_id.id, self.product_id.id, self.lot_id.id, self.package_id.id, self.owner_id.id)

    def _check_scope(self):
        keys = set()
        for line in self:
            if not line.product_id.is_storable or (line.product_id.tracking != 'none') != bool(line.lot_id):
                raise ValidationError(_('Chọn hàng lưu kho. Với hàng theo dõi lô hoặc sê-ri, cần chỉ định lô hoặc sê-ri.'))
            if line.lot_id and line.lot_id.product_id != line.product_id:
                raise ValidationError(_('Lô phải thuộc đúng sản phẩm kiểm đếm.'))
            key = line._stock_key()
            if key in keys:
                raise ValidationError(_('Mỗi sản phẩm, lô, kiện và chủ hàng chỉ xuất hiện một lần trong phạm vi.'))
            keys.add(key)

    def _scope_candidates(self):
        return self.sudo().search([('session_id.state', 'in', ACTIVE),
                                   ('location_id', 'in', self.location_id.ids),
                                   ('product_id', 'in', self.product_id.ids)])

    def _get_quant(self):
        self.ensure_one()
        quants = self.env['stock.quant'].sudo()._gather(
            self.product_id, self.location_id, lot_id=self.lot_id, package_id=self.package_id, owner_id=self.owner_id, strict=True,
        ).filtered(lambda quant: quant.lot_id == self.lot_id)
        if len(quants) > 1:
            raise UserError(_('Có nhiều bản ghi tồn Odoo trùng phạm vi. Hãy xử lý gộp tồn trước khi kiểm kho.'))
        return quants

    def _existing_quants(self):
        quants = self.env['stock.quant'].sudo()
        for line in self:
            quants |= line._get_quant()
        return quants

    def _moves_since_cutoff(self):
        self.ensure_one()
        return self.env['stock.move.line'].sudo().search([
            ('state', '=', 'done'), ('date', '>=', self.session_id.cutoff_at), ('product_id', '=', self.product_id.id),
            ('id', 'not in', self.cutoff_movement_line_ids.ids),
            ('lot_id', '=', self.lot_id.id), ('owner_id', '=', self.owner_id.id),
            '|', '&', ('location_id', '=', self.location_id.id), ('package_id', '=', self.package_id.id),
            '&', ('location_dest_id', '=', self.location_id.id), ('result_package_id', '=', self.package_id.id),
        ])

    def _check_plan(self, sessions):
        sessions._require_role(MANAGER)
        sessions._lock()
        if sessions.filtered(lambda session: session.state != 'draft'):
            raise UserError(_('Chỉ sửa phạm vi trên kế hoạch nháp.'))

    @api.model_create_multi
    def create(self, vals_list):
        self._check_plan(self.env['homestay.inventory.count'].browse(
            [vals.get('session_id') or self.env.context.get('default_session_id') for vals in vals_list],
        ).exists())
        if any(set(vals) - {'session_id', 'product_id', 'lot_id', 'package_id', 'owner_id'} for vals in vals_list):
            raise AccessError(_('Chỉ khai báo phạm vi trên kế hoạch.'))
        return super().create(vals_list)

    def write(self, vals):
        if self.env.context.get('_homestay_count') is not _COUNT_WORK:
            if set(vals) == {'explanation'}:
                self.session_id._require_role(KEEPER, MANAGER)
                self.session_id._lock()
                if self.filtered(lambda line: line.session_id.state != 'reconcile'):
                    raise UserError(_('Chỉ giải trình khi phiên đang đối chiếu.'))
            else:
                self._check_plan(self.session_id)
                if set(vals) - {'product_id', 'lot_id', 'package_id', 'owner_id'}:
                    raise AccessError(_('Chỉ sửa thông tin thuộc phạm vi cần đếm.'))
        return super().write(vals)

    def unlink(self):
        self._check_plan(self.session_id)
        return super().unlink()


class InventoryCountEntry(models.Model):
    _name = 'homestay.inventory.count.entry'
    _description = 'Kết quả đếm độc lập nhà nghỉ'
    _order = 'round_no desc, id'

    line_id = fields.Many2one('homestay.inventory.count.line', string='Dòng phạm vi', required=True, ondelete='cascade', readonly=True)
    session_id = fields.Many2one(related='line_id.session_id', store=True, index=True)
    company_id = fields.Many2one(related='line_id.company_id', store=True, index=True)
    product_id = fields.Many2one(related='line_id.product_id', string='Sản phẩm')
    lot_id = fields.Many2one(related='line_id.lot_id', string='Lô / số sê-ri')
    package_id = fields.Many2one(related='line_id.package_id', string='Kiện hàng')
    owner_id = fields.Many2one(related='line_id.owner_id', string='Chủ sở hữu')
    counter_id = fields.Many2one('res.users', string='Người đếm', required=True, readonly=True, index=True)
    round_no = fields.Integer(string='Lượt đếm', required=True, readonly=True)
    quantity = fields.Float(string='Số đếm thực tế', digits='Product Unit of Measure')
    entered = fields.Boolean(string='Đã nhập số đếm')
    submitted_at = fields.Datetime(string='Nộp lúc', readonly=True)
    released = fields.Boolean(string='Đã mở đối chiếu', readonly=True)

    _sql_constraints = [
        ('unique_entry', 'UNIQUE (line_id, counter_id, round_no)', 'Mỗi người chỉ có một kết quả cho mỗi lượt.'),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.context.get('_homestay_count') is not _COUNT_WORK:
            raise AccessError(_('Kế hoạch sẽ tự sinh bảng đếm độc lập.'))
        return super().create(vals_list)

    def write(self, vals):
        if self.env.context.get('_homestay_count') is not _COUNT_WORK:
            self.check_access('write')
            self.session_id._require_role(COUNTER)
            self.session_id._lock(access='read')
            self.invalidate_recordset()
            if set(vals) - {'quantity', 'entered'} or self.filtered(lambda entry:
                entry.counter_id != self.env.user or entry.submitted_at or entry.session_id.state != 'counting'
                or entry.round_no != entry.session_id.round_no):
                raise AccessError(_('Chỉ nhập bảng đếm của mình trên lượt đang mở.'))
            if 'quantity' in vals and (not math.isfinite(vals['quantity']) or vals['quantity'] < 0):
                raise ValidationError(_('Số đếm phải là số không âm.'))
            if 'quantity' in vals and vals['quantity'] not in (0, 1) and self.product_id.filtered(
                lambda product: product.tracking == 'serial'
            ):
                raise ValidationError(_('Mỗi số sê-ri có số đếm bằng 0 hoặc 1.'))
        return super().write(vals)

    def unlink(self):
        raise AccessError(_('Giữ lại kết quả từng lượt đếm.'))


class StockQuant(models.Model):
    _inherit = 'stock.quant'

    def _check_homestay_quant_scope(self):
        if self.env.context.get('_homestay_count_apply') is not _COUNT_APPLY:
            _lock_locations(self.location_id)
            lines = self.env['homestay.inventory.count.line'].sudo().search([
                ('session_id.state', 'in', ACTIVE), ('location_id', 'in', self.location_id.ids),
                ('product_id', 'in', self.product_id.ids),
            ])
            keys = {line._stock_key() for line in lines}
            if any((q.location_id.id, q.product_id.id, q.lot_id.id, q.package_id.id, q.owner_id.id) in keys for q in self):
                raise UserError(_('Vị trí và mặt hàng đang được kiểm kho theo phiên. Hãy áp dụng từ phiên đã duyệt.'))

    def write(self, vals):
        if {'inventory_quantity', 'inventory_quantity_auto_apply'} & vals.keys() or ('quantity' in vals and not self.env.su):
            self._check_homestay_quant_scope()
        return super().write(vals)

    def _apply_inventory(self):
        self._check_homestay_quant_scope()
        return super()._apply_inventory()

    def _get_inventory_move_values(self, qty, location_id, location_dest_id, package_id=False, package_dest_id=False):
        vals = super()._get_inventory_move_values(qty, location_id, location_dest_id, package_id, package_dest_id)
        if self.env.context.get('_homestay_count_apply') is _COUNT_APPLY:
            vals['homestay_inventory_count_id'] = self.env.context['_homestay_count_id']
        return vals


class StockMove(models.Model):
    _inherit = 'stock.move'

    homestay_inventory_count_id = fields.Many2one('homestay.inventory.count', string='Phiên kiểm kho', copy=False,
                                                 readonly=True, ondelete='restrict', index=True)

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.context.get('_homestay_count_apply') is not _COUNT_APPLY and (
            any(vals.get('homestay_inventory_count_id') for vals in vals_list)
            or self.env.context.get('default_homestay_inventory_count_id')
        ):
            raise AccessError(_('Liên kết điều chỉnh được lập từ phiên kiểm kho.'))
        return super().create(vals_list)

    def write(self, vals):
        if 'homestay_inventory_count_id' in vals:
            raise AccessError(_('Không được sửa liên kết điều chỉnh với phiên kiểm kho.'))
        return super().write(vals)

    def _action_done(self, cancel_backorder=False):
        lines = self.move_line_ids
        locations = self.location_id | self.location_dest_id | lines.location_id | lines.location_dest_id
        _lock_locations(locations)
        self.picking_id.filtered(
            lambda picking: picking.homestay_stock_request_id.bpmn_controlled
        )._check_homestay_issue_quantities()
        if self.env.context.get('_homestay_count_apply') is not _COUNT_APPLY:
            scope = self.env['homestay.inventory.count.line'].sudo().search([
                ('session_id.state', 'in', ACTIVE), ('location_id', 'in', locations.ids),
                ('product_id', 'in', self.product_id.ids),
            ])
            for move in self:
                move_locations = move.location_id | move.location_dest_id | move.move_line_ids.location_id | move.move_line_ids.location_dest_id
                inventory = move.is_inventory or 'inventory' in move_locations.mapped('usage')
                if scope.filtered(lambda line: line.product_id == move.product_id and line.location_id in move_locations
                                  and (inventory or line.session_id.state == 'counting')):
                    raise UserError(_('Mặt hàng đang được chốt đếm hoặc điều chỉnh theo phiên kiểm kho.'))
        return super()._action_done(cancel_backorder=cancel_backorder)
