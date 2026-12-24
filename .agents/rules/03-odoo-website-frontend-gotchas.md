# Odoo Website, QWeb & Frontend Rules

Applies to `addons/homestay_website_booking/` and any `website.*` / `auth_signup.*` templates or assets.

## Critical Odoo 18 Gotchas (NEVER Break These)
1. **NO CSS `@import` with semicolons (`;`) inside Odoo CSS assets**:
   - Odoo's `AssetsBundle` `@import` hoister truncates lines like `@import url('https://fonts.googleapis.com/css2?family=Be+Vietnam+Pro:wght@400;500;...');` at the first `;`, leaving an unclosed quote that **breaks the entire `web.assets_frontend.min.css` bundle**.
   - Always load Google Fonts via `<link rel="stylesheet" href="...&amp;display=swap"/>` inside `website.layout` `<head>` (escaping `&` as `&amp;` in XML).
2. **NO `t-field` directly on `<td>`, `<tr>`, `<th>`, or `<table>`**:
   - Odoo 18 Website Editor throws `AssertionError: QWeb widgets do not work correctly on 'td' elements` when logged in as `admin`.
   - Always wrap as `<td><span t-field="..."/></td>` (or `<strong>`/`<div>`).
3. **`auth_signup` & `web.login` overrides**:
   - To keep `/web/signup` enabled (not 404), BOTH must be `'b2c'`: `ir.config_parameter` `auth_signup.invitation_scope` AND `website.auth_signup_uninvited` on every `website` record.
   - In `web.login`, `<form>` uses `t-attf-class="oe_login_form ..."`, so `hasclass('oe_login_form')` fails XPath validation. Target `//form[@role='form']` instead.
4. **Keep JS out of inline QWeb `<script>` tags**: Put client JS in `static/src/js/booking_app.js` and register it in `web.assets_frontend`.

## UX & Design Invariants
- **Theme**: Traveloka / Booking.com OTA layout with StayHub warm hospitality palette (`--hp-canvas: #f7f4f0`, `--hp-cream: #fff7f0`, `--hp-primary: #f28c52`, `--hp-ink: #231f1d`, font `Be Vietnam Pro`).
- **Room Images**: Every room uses its own unique photos from `room.get_cover_image_url()` / `room.get_gallery_image_urls()` (12 distinct JPEGs in `static/src/img/rooms/room-{101,102,201,202,301,302}{,-2}.jpg`, or manager-uploaded `image_1920`). Do not revert to a single hardcoded placeholder image.
- **Navigation Flow**: Clicking any room card (image, title, or `Xem chi tiết & Đặt phòng`) on `/` or `/dat-phong` MUST navigate to the dedicated room detail & direct booking page `/dat-phong/phong/<room_id>` (preserving `start`, `end`, `pricing_type` query params when present).
- **JS DOM Hooks** (keep intact in `website_templates.xml` if editing markup):
  - Search/presets: `#hpSearchStart`, `#hpSearchEnd`, `#hpSearchPricing`, `[data-hp-preset]`
  - Filtering: `#hpRoomsGrid`, `.hp-room-col` (`data-room-type`, `data-capacity`, `data-price`), `#hpRoomTypeFilter`, `#hpCapacityFilter`, `#hpSortSelect`, `#hpRoomCount`, `#hpFilterEmpty`
  - Room detail: `#hpDetailMainImg`, `#hpDetailThumbs`, `#hpDetailBookingBox`, `#hpDetailPaymentChoice`, `#hpDetailUnitPrice`, `#hpDetailUnitLabel`, `#hpDetailUnits`, `#hpDetailSubtotal`, `#hpDetailPayableLabel`, `#hpDetailPayable`
  - Copy code: `[data-hp-copy]`
