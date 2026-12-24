# Agent Guidelines — `odoo-motel` (Hoa Phượng / Pentabug ERP)

Read and follow the 4 focused rule files in `.agents/rules/` before making changes:

1. [01-vps-deploy-and-db.md](.agents/rules/01-vps-deploy-and-db.md) — Azure VPS (`70.153.136.111`), `-p odoo-motel` Compose stack, local PostgreSQL 18.7 (`neondb`), Nginx cache, safe deploy sequence, and strict prohibitions (`down -v`, bypassing entrypoint args).
2. [02-odoo-business-rules-and-roles.md](.agents/rules/02-odoo-business-rules-and-roles.md) — 5 custom addons, `QT-01..QT-06`, Automation D & E (`homestay.room` / `homestay.booking` / `homestay.complaint`), 6 RBAC groups, and rollback-only smoke testing.
3. [03-odoo-website-frontend-gotchas.md](.agents/rules/03-odoo-website-frontend-gotchas.md) — Odoo 18 CSS `@import` bug prevention, no `t-field` on `<td>`, `b2c` signup flags, `web.login` XPath, StayHub/OTA design system, 12 unique room images, `/dat-phong/phong/<id>` flow, and JS DOM hooks.
4. [04-verification-and-git-hygiene.md](.agents/rules/04-verification-and-git-hygiene.md) — Local syntax validation, `-u` before restart, anonymous + `admin` HTTP audits, CSS bundle checks, rootless Podman note, and secret/git hygiene.

## Quick Reference
- **Live URL**: `http://70.153.136.111:8069/` (Vietnamese UI at `/vi`, booking at `/dat-phong`, signup at `/web/signup`).
- **Top 3 Mistakes to Avoid**:
  1. Never run `docker compose down -v` on the VPS.
  2. Never put `@import url('...fonts.googleapis.com/css2?...')` inside Odoo CSS assets.
  3. Never put `t-field` directly on `<td>` in Odoo Website QWeb templates.
