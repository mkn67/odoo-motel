#!/usr/bin/env bash
# Triển khai repo lên VPS: kiểm tra commit local đã push, pull fast-forward trên VPS,
# nâng cấp module, dọn cache Nginx, restart và kiểm tra endpoint + log.
# Chạy từ máy local: bash scripts/deploy_vps.sh [module1,module2,...]
set -euo pipefail

REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
VPS_HOST="${VPS_HOST:-azureuser@70.153.136.111}"
VPS_KEY="${VPS_KEY:-/home/kedora/SEM5/ERP/project/motelhub_key.pem}"
VPS_DIR="${VPS_DIR:-\$HOME/odoo-motel}"
BASE_URL="${BASE_URL:-http://70.153.136.111:8069}"
MODULES="${1:-homestay_booking,homestay_website_booking,homestay_account,homestay_roles,homestay_inventory_ops}"
SSH_OPTS=(-o BatchMode=yes -o ConnectTimeout=15 -i "$VPS_KEY")

log() { printf '[deploy] %s\n' "$*"; }

cd "$REPO_DIR"
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
    log "Repo local còn thay đổi chưa commit. Hãy commit trước khi deploy."
    exit 1
fi
git fetch origin --quiet
if [ "$(git rev-parse HEAD)" != "$(git rev-parse origin/main)" ]; then
    log "HEAD local chưa trùng origin/main. Hãy git push trước khi deploy."
    exit 1
fi
COMMIT="$(git rev-parse --short HEAD)"
log "Deploy commit $COMMIT"

remote_sh() {
    ssh "${SSH_OPTS[@]}" "$VPS_HOST" "bash -s" <<< "$1"
}

log "1/5 Pull fast-forward trên VPS"
remote_sh "set -e
cd $VPS_DIR
if [ -n \"\$(git status --porcelain --untracked-files=no)\" ]; then
    echo 'VPS còn file đã sửa chưa commit, dừng để tránh mất thay đổi.' >&2
    git status --short | head -20 >&2
    exit 2
fi
git fetch origin --quiet
git checkout -q main
git reset -q --hard origin/main
git log --oneline -1"

log "2/5 Nâng cấp module: $MODULES"
remote_sh "set -e
cd $VPS_DIR
docker exec odoo-motel-web-1 sh -c 'odoo -c /etc/odoo/odoo.conf --no-http --stop-after-init -d neondb --db_host=\"\$HOST\" --db_port=\"\$PORT\" --db_user=\"\$USER\" --db_password=\"\$PASSWORD\" -u $MODULES' 2>&1 | grep -E 'Modules loaded|ERROR|CRITICAL|Traceback' | tail -20"

log "3/5 Restart web + dọn cache Nginx"
remote_sh "docker restart odoo-motel-web-1 >/dev/null
docker exec odoo-motel-nginx-1 sh -c 'rm -rf /var/cache/nginx/odoo/*'
docker restart odoo-motel-nginx-1 >/dev/null
for i in \$(seq 1 30); do
    docker logs --since 1m odoo-motel-web-1 2>&1 | grep -q 'Modules loaded' && break
    sleep 2
done
docker logs --since 2m odoo-motel-web-1 2>&1 | grep -E 'Modules loaded' | tail -1"

log "4/5 Kiểm tra HTTP"
remote_sh "for u in /vi /vi/dat-phong /web/login /web/signup; do
    printf '%s -> ' \"\$u\"
    curl -s -o /dev/null -w '%{http_code}\n' '$BASE_URL'\$u
done"

log "5/5 Kiểm tra log"
remote_sh "if docker logs --since 3m odoo-motel-web-1 2>&1 | grep -E 'ERROR|CRITICAL|Traceback' | tail -15 | grep .; then
    echo 'CÓ LỖI TRONG LOG' >&2
    exit 3
fi
echo 'Log sạch: không có ERROR/CRITICAL/Traceback.'"
