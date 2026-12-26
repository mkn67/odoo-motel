# Odoo 18 Business Rules & RBAC

Applies to all Python models, security files, views, and tests under `addons/`.

## Architecture
- **5 custom addons** (Odoo 18.0):
  1. `homestay_booking` — Core models: `homestay.room`, `homestay.booking`, `homestay.service`, `homestay.service.line`, `homestay.payment`, `homestay.housekeeping`, `homestay.complaint`.
  2. `homestay_account` — Invoicing & reconciliation (`account.move`).
  3. `homestay_inventory_ops` — Purchase requests, stock requests, receiving, inventory counts.
  4. `homestay_roles` — Group inheritance mapping into standard Odoo `stock`, `purchase`, `account`.
  5. `homestay_website_booking` — Public boutique OTA website (`/`, `/dat-phong`, `/dat-phong/phong/<id>`, `/dat-phong/cua-toi`, `/dat-phong/hoan-tat`, `/web/signup`).
- **Primary company**: `Pentabug` (`res.company` ID `3`). Rooms `101–102` (floor 1, single, cap 2), `201–202` (floor 2, double, cap 3), `301–302` (floor 3, family, cap 4).

## Non-Negotiable Business Rules
- **QT-01 / QT-02 (Booking validity & overlap)**:
  - `planned_checkout_datetime > planned_checkin_datetime`.
  - Overlap checks use stored `occupied_from` field against `('confirmed', 'checkin')` bookings.
- **QT-04 (Strict Check-in)**: `action_checkin()` MUST block if `guest_id_card` (CCCD/Hộ chiếu) is blank OR `id_card_verified` is false; the check-in wizard requires confirmation that the original document was inspected.
- **QT-05 (Strict Cancellation)**: `action_cancel()` MUST block if `cancel_reason` is blank.
- **QT-06 / Automation E (Unified Ticket `homestay.complaint`)**:
  - `ticket_type='complaint'` requires `partner_id`; `ticket_type='maintenance'` requires `room_id` (`partner_id` is optional).
  - High severity (`severity='high'`) sets `blocks_room=True`:
    - If room is `occupied`: keep room `occupied` and post a Chatter warning (`message_post`) instead of locking out the guest.
    - Otherwise: auto-lock room state to `maintenance`.
  - On `action_resolve()` / `action_close()`, if no open blocking tickets (`state not in ('resolved', 'closed')`) remain, return the room to `to_clean`, or to `cleaning` if a housekeeping task was already in progress. Do not bypass room operational-state guards.
  - Only `group_homestay_manager` may close (`action_close`) a ticket with `cost_amount > 0`.
- **Automation D**: `action_finish_maintenance()` MUST block if the room still has any open blocking ticket (`_has_blocking_complaint()`).
- **Housekeeping lifecycle**: checkout changes room `occupied → to_clean` and creates a `todo` task; P3 starts the task (`todo → in_progress`, room `to_clean → cleaning`); all four checklist items are required before `done`. Do not make a room available while a task or blocking ticket remains.
- **Invoice completion**: checkout creates a draft `out_invoice` only. A booking may move `checkout → done` only after housekeeping is done and exactly one invoice is `posted`, has zero residual, and payment state is `in_payment` or `paid`. The transition must be idempotent and triggered after either condition becomes true.
- **Housekeeping access**: P3 must reach `Công việc dọn phòng` from the separate `Quản Lý Nhà Nghỉ → Buồng phòng` menu, without access to the sales menu.
- **Room state writes**: Always transition `homestay.room.state` via operational methods (`action_set_maintenance`, `action_finish_maintenance`, `action_set_cleaning`, `action_set_available`) — never bypass `write()` guard casually.

## RBAC Roles (6 groups under `homestay_booking`)
- `group_homestay_manager` (Quản lý)
- `group_homestay_reception` (Lễ tân)
- `group_homestay_housekeeping` (Buồng phòng — can also create `maintenance` tickets & view own created maintenance tickets)
- `group_homestay_maintenance` (Kỹ thuật nhà nghỉ — read-only on `homestay.room`, read/create/write on `maintenance` tickets)
- `group_homestay_warehouse_keeper` (Thủ kho)
- `group_homestay_accountant` (Kế toán)

## Safe Testing Rule
- When running smoke tests in `odoo shell` against live `neondb`, ALWAYS wrap in `try: ... finally: env.cr.rollback()` so zero test records pollute the database.
