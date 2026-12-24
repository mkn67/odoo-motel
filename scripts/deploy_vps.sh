#!/usr/bin/env bash
# Triển khai repo lên VPS: kiểm tra commit local đã push, pull fast-forward trên VPS,
# nâng cấp module, dọn cache Nginx, restart và kiểm tra endpoint + log.
#
# Cách dùng:
#   bash scripts/deploy_vps.sh                    # deploy module mặc định, chỉ restart web/nginx
#   bash scripts/deploy_vps.sh --recreate         # build lại image + áp dụng docker-compose.vps.yml
#   bash scripts/deploy_vps.sh homestay_booking   # chỉ nâng cấp module chỉ định
#   bash scripts/deploy_vps.sh --recreate homestay_booking,homestay_account
#
# --recreate dùng khi thay đổi Dockerfile, docker-compose.vps.yml hoặc deploy/nginx.conf.
# Tuyệt đối không dùng `docker compose down -v` (sẽ xoá dữ liệu PostgreSQL + filestore).
set -euo pipefail

REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
VPS_HOST="${VPS_HOST:-azureuser@70.153.136.111}"
VPS_KEY="${VPS_KEY:-/home/kedora/SEM5/ERP/project/motelhub_key.pem}"
VPS_DIR="${VPS_DIR:-\$HOME/odoo-motel}"
BASE_URL="${BASE_URL:-http://70.153.136.111:8069}"
DEFAULT_MODULES="homestay_booking,homestay_website_booking,homestay_account,homestay_roles,homestay_inventory_ops"
MODULES="$DEFAULT_MODULES"
RECREATE=0

for arg in "$@"; do
    case "$arg" in
        --recreate) RECREATE=1 ;;
        -h|--help)
            sed -n '2,13p' "$0"
            exit 0
            ;;
        -*)
            printf '[deploy] Tham số không hợp lệ: %s\n' "$arg" >&2
            exit 1
            ;;
        *) MODULES="$arg" ;;
    esac
done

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
log "Deploy commit $COMMIT (recreate=$RECREATE)"

remote_sh() {
    ssh "${SSH_OPTS[@]}" "$VPS_HOST" "bash -s" <<< "$1"
}

log "1/6 Pull fast-forward trên VPS"
remote_sh "set -e
cd $VPS_DIR
if [ -n \"\$(git status --porcelain --untracked-files=no)\" ]; then
    echo 'VPS còn file đã sửa chưa commit, dừng để tránh mất thay đổi.' >&2
    git status --short | head -20 >&2
    exit 2
fi
if [ -f deploy/odoo.conf ]; then
    cp deploy/odoo.conf /tmp/odoo.conf.keep
    KEEP_CONF=1
else
    KEEP_CONF=0
fi
git fetch origin --quiet
git checkout -q main
git reset -q --hard origin/main
if [ \"\$KEEP_CONF\" = 1 ]; then
    cp /tmp/odoo.conf.keep deploy/odoo.conf
    # Container odoo runs as uid 100/gid 101: the file must stay readable by that gid,
    # otherwise configparser silently ignores it and the entrypoint sees no [options].
    if ! sudo chgrp 101 deploy/odoo.conf 2>/dev/null; then
        echo 'Cảnh báo: không đổi được group của deploy/odoo.conf, dùng mode 644.' >&2
        chmod 644 deploy/odoo.conf
    else
        chmod 640 deploy/odoo.conf
    fi
fi
git log --oneline -1"

if [ "$RECREATE" = 1 ]; then
    log "2/6 Build image + áp dụng docker-compose.vps.yml (không xoá volume)"
    remote_sh "set -e
cd $VPS_DIR
docker build -t odoo-motel-web .
docker compose -p odoo-motel --env-file .env.vps -f docker-compose.vps.yml up -d
for i in \$(seq 1 60); do
    status=\$(docker inspect -f '{{.State.Health.Status}}' odoo-motel-web-1 2>/dev/null || echo starting)
    [ \"\$status\" = healthy ] && break
    sleep 3
done
if [ \"\$status\" != healthy ]; then
    echo \"Container web không healthy sau recreate (\$status). Log cuối:\" >&2
    docker logs --tail 30 odoo-motel-web-1 >&2
    exit 6
fi
docker compose -p odoo-motel --env-file .env.vps -f docker-compose.vps.yml ps"
else
    log "2/6 Bỏ qua build/áp dụng compose (dùng --recreate khi đổi Dockerfile/compose/nginx)"
fi

log "3/6 Nâng cấp module: $MODULES"
remote_sh "set -eo pipefail
cd $VPS_DIR
out=\$(docker exec odoo-motel-web-1 sh -c 'odoo -c /etc/odoo/odoo.conf --no-http --stop-after-init -d neondb --db_host=\"\$HOST\" --db_port=\"\$PORT\" --db_user=\"\$USER\" --db_password=\"\$PASSWORD\" -u $MODULES' 2>&1)
printf '%s\n' \"\$out\" | grep -E 'Modules loaded|ERROR|CRITICAL|Traceback' | tail -20 || true
printf '%s\n' \"\$out\" | grep -q 'Modules loaded' || { echo 'Nâng cấp module thất bại: không thấy Modules loaded.' >&2; exit 4; }
printf '%s\n' \"\$out\" | grep -E 'ERROR|CRITICAL|Traceback' && { echo 'Có lỗi trong log nâng cấp module.' >&2; exit 5; }
exit 0"

log "4/6 Restart web + dọn cache Nginx"
remote_sh "docker restart odoo-motel-web-1 >/dev/null
docker exec odoo-motel-nginx-1 sh -c 'rm -rf /var/cache/nginx/odoo/*'
docker restart odoo-motel-nginx-1 >/dev/null
for i in \$(seq 1 40); do
    docker logs --since 1m odoo-motel-web-1 2>&1 | grep -q 'Modules loaded' && break
    sleep 2
done
docker logs --since 2m odoo-motel-web-1 2>&1 | grep -E 'Modules loaded' | tail -1"

log "5/6 Kiểm tra HTTP"
remote_sh "for u in /vi /vi/dat-phong /web/login /web/signup /web/health; do
    printf '%s -> ' \"\$u\"
    curl -s -o /dev/null -w '%{http_code}\n' '$BASE_URL'\$u
done"

log "6/6 Kiểm tra log"
remote_sh "if docker logs --since 3m odoo-motel-web-1 2>&1 | grep -E 'ERROR|CRITICAL|Traceback' | tail -15 | grep .; then
    echo 'CÓ LỖI TRONG LOG' >&2
    exit 3
fi
echo 'Log sạch: không có ERROR/CRITICAL/Traceback.'"
