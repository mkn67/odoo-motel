# Verification, Local Environment & Git Hygiene Rules

Applies to every task modifying code, templates, assets, or deployment state in this repository.

## Pre-Deploy Local Validation
Before syncing files to the VPS or upgrading Odoo modules, run:
1. `python3 -m py_compile` on every modified `.py` file.
2. `xml.etree.ElementTree.parse(...)` on every modified `.xml` view/template file.
3. Verify `addons/homestay_website_booking/static/src/css/website.css` contains zero CSS `@import` statements.

## Post-Deploy Verification
1. **Schema changes always require `-u <module>` before restart**: Skipping module upgrade causes `UndefinedColumn` errors (e.g., missing `homestay_booking.occupied_from`).
2. **Test BOTH anonymous AND authenticated (`admin`) sessions**: Some QWeb bugs (like `t-field` on `<td>`) only crash when Website Editor is active under an admin session.
3. **Check compiled CSS bundles**: Fetch the live `/web/assets/.../web.assets_frontend.min.css` URL from `/vi` and verify HTTP `200`, balanced quotes on every `@import` line (ending in `);`), and expected custom selectors.
4. **Verify static media & logs**: Check newly added image URLs return `HTTP 200` with valid `image/*` content-type, and confirm zero `ERROR` / `CRITICAL` / `Traceback` / `AssertionError` lines in `docker logs odoo-motel-web-1`.

## Local Environment & Git Hygiene
- Local container runtime is **rootless Podman** (aliased as `docker`); accessing volume paths on disk requires `podman unshare`.
- **Never commit or print secrets**: `.env`, `.env.vps`, `*.pem`, database passwords, or demo credentials must stay out of git commits and rule/doc files.
- Keep VPS-only files (`docker-compose.vps.yml`, `.env.vps`, `deploy/`) separate from the repo's local `docker-compose.yml`.
- Do not mix unrelated edits or commit/push unless the user explicitly asks.
