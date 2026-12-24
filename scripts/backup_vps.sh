#!/usr/bin/env bash
# Sao lưu PostgreSQL (pg_dump -Fc) + filestore Odoo trên VPS, giữ N ngày.
# Chạy tay:  bash scripts/backup_vps.sh
# Cron 02:00 hàng ngày (khóa trong crontab của user azureuser).
set -euo pipefail

PROJECT_DIR="${PROJECT_DIR:-$HOME/odoo-motel}"
BACKUP_DIR="${BACKUP_DIR:-$HOME/backups}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"
DB_CONTAINER="${DB_CONTAINER:-odoo-motel-db-1}"
WEB_CONTAINER="${WEB_CONTAINER:-odoo-motel-web-1}"
DB_NAME="${DB_NAME:-neondb}"
STAMP="$(date +%Y%m%d_%H%M%S)"
DUMP_FILE="$BACKUP_DIR/neondb_$STAMP.dump"
FILESTORE_TGZ="$BACKUP_DIR/filestore_$STAMP.tar.gz"

mkdir -p "$BACKUP_DIR"
log() { printf '[backup] %s\n' "$*"; }

db_user="$(docker exec "$DB_CONTAINER" printenv POSTGRES_USER)"
db_pass="$(docker exec "$DB_CONTAINER" printenv POSTGRES_PASSWORD)"

log "pg_dump $DB_NAME -> $DUMP_FILE"
docker exec -e PGPASSWORD="$db_pass" "$DB_CONTAINER" \
  pg_dump -U "$db_user" -d "$DB_NAME" -Fc -f "/tmp/$(basename "$DUMP_FILE")"
docker cp "$DB_CONTAINER:/tmp/$(basename "$DUMP_FILE")" "$DUMP_FILE"
docker exec "$DB_CONTAINER" rm -f "/tmp/$(basename "$DUMP_FILE")"
chmod 600 "$DUMP_FILE"

log "Kiểm tra dump bằng pg_restore --list"
docker exec -i "$DB_CONTAINER" pg_restore --list < "$DUMP_FILE" > /dev/null

log "Nén filestore Odoo"
docker exec "$WEB_CONTAINER" sh -c 'cd /var/lib/odoo && tar czf /tmp/filestore.tar.gz filestore .local/share/odoo 2>/dev/null || tar czf /tmp/filestore.tar.gz filestore'
docker cp "$WEB_CONTAINER:/tmp/filestore.tar.gz" "$FILESTORE_TGZ"
docker exec "$WEB_CONTAINER" rm -f /tmp/filestore.tar.gz
chmod 600 "$FILESTORE_TGZ"

log "Dọn backup quá $RETENTION_DAYS ngày"
find "$BACKUP_DIR" -type f \( -name 'neondb_*.dump' -o -name 'filestore_*.tar.gz' \) -mtime +"$RETENTION_DAYS" -delete

log "Hoàn tất: $(du -h "$DUMP_FILE" | cut -f1) dump, $(du -h "$FILESTORE_TGZ" | cut -f1) filestore"
