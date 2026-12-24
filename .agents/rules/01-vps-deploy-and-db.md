# VPS Deployment & Database Rules

Applies to all operations against the Azure VPS hosting `odoo-motel`.

## Environment
- **VPS**: `azureuser@70.153.136.111` (2 vCPU, 3.8 GiB RAM, 2 GiB swap at `/swapfile`, `vm.swappiness=10`).
- **SSH key**: `/home/kedora/SEM5/ERP/project/motelhub_key.pem` (never read/print/commit key contents or `.env` / `.env.vps` secrets).
- **Project directory on VPS**: `~/odoo-motel`
- **Public URL**: `http://70.153.136.111:8069/` (`web.base.url` set to this URL in `neondb`).
- **Stack files on VPS** (separate from git-tracked `docker-compose.yml`):
  - `docker-compose.vps.yml` (3 services: `db`, `web`, `nginx`)
  - `.env.vps` (`chmod 600`)
  - `deploy/odoo.conf` (`workers = 2`, `max_cron_threads = 1`, `gevent_port = 8072`, `proxy_mode = True`, `list_db = False`, `db_maxconn = 16`)
  - `deploy/nginx.conf` (gzip, `/websocket` → `8072`, `/web/(assets|static)/` cached with `proxy_ignore_headers Set-Cookie`)
- **Database**: Local `postgres:18-alpine` (`18.7`), database name `neondb`, volume `odoo-motel_odoo-db-data:/var/lib/postgresql` (PG 18 layout — never mount to `/var/lib/postgresql/data`).
- **Backup**: Read-only Neon backup saved at `~/backups/neondb_neon_backup.dump`. Do NOT point the VPS back to Neon or modify Neon data unless explicitly asked.

## Mandatory Commands & Constraints
1. **Always pass `-p odoo-motel`** when running `docker compose` on the VPS so containers attach to the existing `odoo-motel_odoo-data` (filestore) and `odoo-motel_odoo-db-data` volumes:
   ```bash
   cd ~/odoo-motel
   docker compose -p odoo-motel -f docker-compose.vps.yml --env-file .env.vps up -d
   ```
2. **NEVER run `docker compose down -v`** — that deletes both PostgreSQL data and the 649+ Odoo filestore files.
3. **Bypassing `/entrypoint.sh` in `docker exec`**: When running `odoo -u ...` or `odoo shell` inside `odoo-motel-web-1`, ALWAYS include `--no-http` and explicit DB flags:
   ```bash
   docker exec odoo-motel-web-1 sh -c 'odoo -c /etc/odoo/odoo.conf --no-http --stop-after-init -d neondb --db_host="$HOST" --db_port="$PORT" --db_user="$USER" --db_password="$PASSWORD" -u <modules>'
   ```
4. **Standard deploy sequence**:
   1. Sync modified addon(s) excluding `__pycache__` / `*.pyc` to `~/odoo-motel/addons/`.
   2. Upgrade affected module(s) with `-u <modules> --stop-after-init --no-http`.
   3. If CSS/JS assets changed, clear Nginx cache (`docker exec odoo-motel-nginx-1 sh -c "rm -rf /var/cache/nginx/odoo/*"`).
   4. `docker restart odoo-motel-web-1` and wait for `Modules loaded.` in logs.
   5. Verify HTTP endpoints and confirm zero `ERROR` / `Traceback` in `docker logs odoo-motel-web-1`.
5. **Networking**: If external networks block `:8069`, open port `80` in Azure NSG (`Source: Any`) and map Nginx to port `80` rather than assuming the VPS firewall is blocking IPs (`ufw` is inactive; Nginx listens on `0.0.0.0:8069`).
