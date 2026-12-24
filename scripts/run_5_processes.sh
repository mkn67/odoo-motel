#!/usr/bin/env bash
set -euo pipefail

# Chạy 6 kịch bản quy trình ERP (Bán hàng, Mua hàng, Nhập kho, Xuất kho, Kế toán, Kiểm kê kho)
# Mặc định chạy ở chế độ AN TOÀN (dry-run rollback trên VPS).
#
# Cách dùng:
#   ./scripts/run_5_processes.sh all                # chạy cả 6 quy trình (VPS, rollback)
#   ./scripts/run_5_processes.sh 01                 # chỉ chạy Bán hàng
#   ./scripts/run_5_processes.sh 05 --local         # chạy trên container local
#   ./scripts/run_5_processes.sh all --commit       # LƯU dữ liệu demo vào DB (cẩn thận!)

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROC_DIR="$SCRIPT_DIR/processes"

TARGET="all"
MODE="vps"
COMMIT="0"

for arg in "$@"; do
  case "$arg" in
    all|01|02|03|04|05|06) TARGET="$arg" ;;
    --vps) MODE="vps" ;;
    --local) MODE="local" ;;
    --commit) COMMIT="1" ;;
    -h|--help)
      sed -n '3,11p' "$0"
      exit 0
      ;;
    *)
      echo "Tham số không hợp lệ: $arg (dùng --help để xem hướng dẫn)" >&2
      exit 1
      ;;
  esac
done

case "$TARGET" in
  all) FILES=("01_ban_hang.py" "02_mua_hang.py" "03_nhap_kho.py" "04_xuat_kho.py" "05_ke_toan.py" "06_kiem_ke.py") ;;
  01)  FILES=("01_ban_hang.py") ;;
  02)  FILES=("02_mua_hang.py") ;;
  03)  FILES=("03_nhap_kho.py") ;;
  04)  FILES=("04_xuat_kho.py") ;;
  05)  FILES=("05_ke_toan.py") ;;
  06)  FILES=("06_kiem_ke.py") ;;
esac

VPS_HOST="${VPS_HOST:-azureuser@70.153.136.111}"
VPS_KEY="${VPS_KEY:-/home/kedora/SEM5/ERP/project/motelhub_key.pem}"
CONTAINER="${ODOO_CONTAINER:-odoo-motel-web-1}"

build_payload() {
  cat "$PROC_DIR/_common.py"
  for f in "${FILES[@]}"; do
    printf '\n'
    cat "$PROC_DIR/$f"
  done
  cat << 'EOF'

print('\n==================== TỔNG KẾT ====================', flush=True)
failed = [lbl for lbl, ok in _PROCESS_RESULTS if not ok]
passed = [lbl for lbl, ok in _PROCESS_RESULTS if ok]
print(f'Đạt: {len(passed)}/{len(_PROCESS_RESULTS)}', flush=True)
if failed:
    print('Thất bại: ' + ', '.join(failed), flush=True)
    raise SystemExit(1)
EOF
}

if [ "$MODE" = "vps" ]; then
  if [ ! -f "$VPS_KEY" ]; then
    echo "Không tìm thấy SSH key tại $VPS_KEY (có thể đặt biến môi trường VPS_KEY)." >&2
    exit 1
  fi
  build_payload | ssh -i "$VPS_KEY" -o StrictHostKeyChecking=no "$VPS_HOST" \
    "docker exec -i -e PROCESS_COMMIT=$COMMIT $CONTAINER sh -c 'odoo shell -c /etc/odoo/odoo.conf --no-http -d neondb --db_host=\"\$HOST\" --db_port=\"\$PORT\" --db_user=\"\$USER\" --db_password=\"\$PASSWORD\"'"
else
  build_payload | docker exec -i -e PROCESS_COMMIT="$COMMIT" "$CONTAINER" \
    sh -c 'odoo shell --no-http -d neondb --db_host="$HOST" --db_port="$PORT" --db_user="$USER" --db_password="$PASSWORD"'
fi
