#!/usr/bin/env bash
# Cập nhật code và module. Không chạy seed, không xóa hay reset dữ liệu.
set -euo pipefail
cd "$(dirname "$0")/.."
log_file=/tmp/odoo-update-homestay-all.log
podman-compose restart web
podman-compose exec -T web /entrypoint.sh odoo \
  -d neondb \
  -u homestay_booking,homestay_website_booking,homestay_account,homestay_roles,homestay_inventory_ops \
  --addons-path=/usr/lib/python3/dist-packages/odoo/addons,/mnt/extra-addons \
  --no-http --max-cron-threads=0 --stop-after-init \
  2>&1 | tee "$log_file"
podman-compose restart web
printf '\nCập nhật hoàn tất. Log: %s\n' "$log_file"
