#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
podman-compose exec -T web /entrypoint.sh odoo \
  -d neondb -i homestay_roles \
  --addons-path=/usr/lib/python3/dist-packages/odoo/addons,/mnt/extra-addons \
  --no-http --max-cron-threads=0 --stop-after-init
podman-compose restart web
credential_dir="$HOME/.local/share/odoo-motel"
mkdir -p "$credential_dir"
credential_file=$(mktemp "$credential_dir/demo-accounts.XXXXXX")
if ! podman-compose exec -T web /entrypoint.sh odoo shell \
  -d neondb --addons-path=/usr/lib/python3/dist-packages/odoo/addons,/mnt/extra-addons \
  --no-http --max-cron-threads=0 < scripts/create_demo_roles.py > "$credential_file"; then
    rm -f "$credential_file"
    exit 1
fi
printf '\nĐã lưu thông tin tài khoản demo tại: %s\n' "$credential_file"
printf 'File có mật khẩu; chỉ mở riêng trên máy, không gửi vào chat.\n'
printf '\nKiểm tra lại quyền theo vai trò:\n'
podman-compose exec -T web /entrypoint.sh odoo shell \
  -d neondb --addons-path=/usr/lib/python3/dist-packages/odoo/addons,/mnt/extra-addons \
  --no-http --max-cron-threads=0 < scripts/audit_role_permissions.py
