# KẾ HOẠCH THỰC THI CHO DEEPSEEK — XANH CI, DEPLOY VPS & HARDENING 3.3

> **Mục tiêu:** Đưa toàn bộ thay đổi đang mở (Phase 1–2 + 3.1 + 3.2 + 3.5) từ trạng thái chưa commit lên **CI xanh 100%**, **commit/push sạch**, **deploy an toàn lên Azure VPS (`70.153.136.111`)**, **đạt `6/6` quy trình ERP (gồm cả `05` và `06`)**, và hoàn tất **3.3 (UFW, Fail2ban, PBKDF2 `admin_passwd`)**.
>
> **Trạng thái nền đã kiểm chứng:**
> - `HEAD` local & VPS cùng ở commit **`1d8c6d7`** (`Phase 0: fix live DB defects, add backup and deploy scripts`).
> - Local đang có 34 file modified + 12 file/thư mục untracked (đã qua `py_compile`, không `@import`, không `t-field` trên `<td>`).
> - **User đã quyết định:**
>   1. **Chọn Phương án (a):** Sửa đúng các bài test cũ đã lỗi thời để **4/4 bộ test Odoo trong CI đều XANH**, không bỏ qua hay mask lỗi trong CI.
>   2. **Bỏ hạng mục 3.4 (HTTPS):** Giữ nguyên HTTP `:8069` với Nginx security headers + rate-limiting.
>   3. **Hoàn tất 3.3** trên VPS (`ufw`, `fail2ban`, PBKDF2 `admin_passwd`).

---

## 0. QUY TẮC AN TOÀN BẮT BUỘC (KHÔNG ĐƯỢC VI PHẠM)

1. **TUYỆT ĐỐI KHÔNG** chạy `docker compose down -v` trên VPS (mất dữ liệu PostgreSQL + filestore).
2. **TUYỆT ĐỐI KHÔNG** commit hoặc in ra màn hình mật khẩu, SSH key (`*.pem`), `.env`, `.env.vps`, `*.dump`.
3. **KHÔNG** ghi đè toàn bộ file Python bằng script tự sinh kiểu `open(path, 'w')` không kiểm tra rỗng; luôn dùng patch/edit có mục tiêu và kiểm tra `git diff`.
4. **KHI BẬT `ufw`:** **BẮT BUỘC** `allow 22/tcp` và `allow 8069/tcp` **trước** khi `ufw enable` để không tự khóa SSH.
5. **KHI `git mv deploy/odoo.conf deploy/odoo.conf.example`:** phải **sao lưu tạm** `~/odoo-motel/deploy/odoo.conf` trên VPS trước `git reset --hard origin/main`, sau đó khôi phục lại (`chmod 600`).

---

## 1. SÁU CẠM BẪY ĐÃ PHÁT HIỆN (ĐỌC KỸ TRƯỚC KHI SỬA)

| # | Cạm bẫy | Bằng chứng thực tế trong mã nguồn | Cách xử lý đúng |
| :-: | :--- | :--- | :--- |
| **1** | **Sai tên trường lý do hủy & thiếu QT-04 trong `test_booking.py`** | Trường thật trong `booking.py` là **`cancel_reason`** (KHÔNG phải `cancellation_reason`). Ngoài QT-05, `booking.py:476` còn bắt **`guest_id_card`** (QT-04) khi `action_checkin()`. | Sửa đúng tên **`cancel_reason`**, thêm `'guest_id_card'` mặc định trong `_booking()` và `test_overnight_late_checkout_adds_single_surcharge`. |
| **2** | **`test_accountant_access.py` cũng thiếu QT-04** | `TestLodgingSettlement.test_booking_deposit_and_balance_are_reconciled_before_completion` (dòng 68–76) gọi `action_checkin()` không truyền `guest_id_card`. | Thêm `'guest_id_card': '001234567890'` khi tạo `booking`. |
| **3** | **`test_website_booking.py` lỗi vì form đặt phòng đã chuyển sang `/dat-phong/phong/<id>`** | Dòng 30–50 tìm `<form>` trực tiếp trên `/dat-phong`, nhưng UI mới đã đổi sang trang chi tiết phòng `/dat-phong/phong/<room.id>?...`. | Điều chỉnh test đi đúng luồng thật: `/dat-phong?...` → xác nhận link `/dat-phong/phong/<room.id>` → mở trang chi tiết lấy form → POST `/dat-phong/gui`. |
| **4** | **Nginx rate-limit bỏ sót prefix `/vi/`** | `deploy/nginx.conf` dòng 63 và 77 chỉ khớp `/web/...` và `= /dat-phong/gui`, **không chặn `/vi/dat-phong/gui`** hay `/vi/web/login`. | Đổi sang regex `^/(?:vi/)?web/(login\|signup\|session/modify_password\|reset_password)$` và `^/(?:vi/)?dat-phong/gui$`. |
| **5** | **`scripts/deploy_vps.sh` chỉ `docker restart`, chưa nạp `docker-compose.vps.yml` mới** | `docker restart` **không** cập nhật `mem_limit`, `logging`, `healthcheck` hay digest image mới. | Deploy đợt này phải chạy `docker compose -p odoo-motel --env-file .env.vps -f docker-compose.vps.yml up -d` (KHÔNG `down -v`). |
| **6** | **`deploy/odoo.conf` đang bị Git track** | Nếu ghi `admin_passwd` thật vào `deploy/odoo.conf` trên VPS, `git status` sẽ bẩn và `scripts/deploy_vps.sh` sẽ dừng (exit 2). | `git mv deploy/odoo.conf deploy/odoo.conf.example`, thêm `deploy/odoo.conf` vào `.gitignore`, trên VPS giữ bản local `chmod 600`. |

---

## 2. CÁC BƯỚC THỰC THI TUẦN TỰ (STEP 1 → STEP 7)

### BƯỚC 1 — Sửa 3 file test để 4/4 bộ test Odoo XANH 100%

#### 1.1. Sửa `addons/homestay_booking/tests/test_booking.py`
1. Trong `_booking()` (dòng 40–48), thêm `'guest_id_card': '001234567890'`.
2. Trong `test_overnight_late_checkout_adds_single_surcharge` (dòng 231–237), thêm `'guest_id_card': '001234567890'`.
3. Đặt **`cancel_reason`** ngay trước **3 lời gọi `action_cancel()`**:
   - `test_overlap_is_rejected_only_for_holding_states` (dòng 55): `first.cancel_reason = 'Khách đổi kế hoạch'` trước `first.action_cancel()`.
   - `test_confirm_sets_reserved_and_cancel_restores_available` (dòng 159): `booking.cancel_reason = 'Khách hủy giữ chỗ'` trước `booking.action_cancel()`.
   - `test_deposit_refund_is_recorded_before_cancellation` (dòng 215): đặt `booking.cancel_reason = 'Khách hủy trước khi nhận phòng'` **TRƯỚC** `with self.assertRaises(UserError): booking.action_cancel()` (để phép thử bắt đúng lỗi *chưa hoàn cọc*, không phải lỗi *QT-05*).
4. Thêm 2 test hồi quy ngắn ở cuối class `TestHomestayBooking`:
   - `test_qt04_checkin_requires_id_card`: tạo booking bỏ trống `guest_id_card`, `action_confirm()`, rồi assert `ValidationError` khi `action_checkin()`.
   - `test_qt05_cancel_requires_reason`: tạo booking bỏ trống `cancel_reason`, assert `ValidationError` khi `action_cancel()`.

> **Lưu ý kiểm tra `test_complaint_blocks_reopening_a_cleaned_room`:** nếu `complaint.py` có QT-06 đòi thêm trường nào khi `create`/`action_resolve`/`action_close` trên `homestay.complaint` hoặc `booking`, kiểm tra khi chạy test ở 1.4 và chỉnh đúng thực tế (không hạ lỏng constraint nghiệp vụ).

#### 1.2. Sửa `addons/homestay_account/tests/test_accountant_access.py`
- Trong `TestLodgingSettlement.test_booking_deposit_and_balance_are_reconciled_before_completion` (dòng 68–72), thêm `'guest_id_card': '001234567890'` vào dict tạo `booking`.

#### 1.3. Sửa `addons/homestay_website_booking/tests/test_website_booking.py`
- Kiểm tra lại hành vi route thực tế trong `addons/homestay_website_booking/controllers/booking.py` trước khi sửa.
- Trên `page = self.url_open(search_url)`:
  - Xác nhận tồn tại thẻ `<a href="...">` trỏ tới `/dat-phong/phong/<room.id>` (có thể kèm query string `start/end/pricing_type`).
  - Mở trang chi tiết đó (`detail_page = self.url_open(detail_href)`), assert `status_code == 200`.
  - Lấy `<form>` có `input[@name="room_id" and @value="<room.id>"]` từ `detail_page`, điền `guest_name`, `guest_phone`, POST `/dat-phong/gui`, giữ nguyên toàn bộ các `assert` nghiệp vụ phía sau.
  - Sau `booking.with_user(receptionist).action_confirm()`, mở lại `search_url` và xác nhận **không còn link** tới `/dat-phong/phong/<room.id>`.
  - Giữ nguyên assert POST lặp `/dat-phong/gui` trả `'Phòng không còn phù hợp'` và `search_count == 1`.

#### 1.4. Kiểm chứng Bước 1 (BẮT BUỘC XANH cả 4 bộ test)
Chạy y hệt lệnh trong `.github/workflows/ci.yml` trên container test tạm (Postgres 18 + Odoo 18 digest đã pin) — **không chạy trên `neondb` thật**:
- Lệnh cốt lõi:
  ```bash
  odoo -d ci_test \
    -i homestay_booking,homestay_account,homestay_inventory_ops,homestay_website_booking \
    --addons-path=/usr/lib/python3/dist-packages/odoo/addons,/mnt/extra-addons \
    --test-enable \
    --test-tags /homestay_booking,/homestay_account,/homestay_inventory_ops,/homestay_website_booking \
    --stop-after-init --max-cron-threads=0 --without-demo=all
  ```
- **Gate PASS:** Log kết thúc với **`0 failed, 0 error(s)`** trên toàn bộ 4 bộ test. Xóa container/DB test tạm sau khi xong.

---

### BƯỚC 2 — Tinh chỉnh Nginx (`/vi/` prefix), tách `deploy/odoo.conf.example` & hỗ trợ `--recreate`

1. **`deploy/nginx.conf`:**
   - Đổi `location ~ ^/web/(login|signup|session/modify_password|reset_password)$` thành:
     ```nginx
     location ~ ^/(?:vi/)?web/(login|signup|session/modify_password|reset_password)$ {
     ```
   - Đổi `location = /dat-phong/gui` thành:
     ```nginx
     location ~ ^/(?:vi/)?dat-phong/gui$ {
     ```
   - Kiểm chứng cú pháp bằng container Nginx tạm:
     ```bash
     docker run --rm -v "$PWD/deploy/nginx.conf:/etc/nginx/conf.d/default.conf:ro" \
       nginx:1.27-alpine@sha256:65645c7bb6a0661892a8b03b89d0743208a18dd2f3f17a54ef4b76fb8e2f2a10 \
       nginx -t
     ```
2. **Tách `deploy/odoo.conf` khỏi Git:**
   ```bash
   git mv deploy/odoo.conf deploy/odoo.conf.example
   printf '\n# Local VPS Odoo config (contains hashed admin_passwd)\ndeploy/odoo.conf\n' >> .gitignore
   ```
3. **Cập nhật nhẹ `scripts/deploy_vps.sh`** (tùy chọn nhưng rất nên làm): thêm hỗ trợ cờ `--recreate` để khi thay đổi `docker-compose.vps.yml` hoặc `deploy/nginx.conf`, script chạy `docker compose -p odoo-motel --env-file .env.vps -f docker-compose.vps.yml up -d --no-deps --force-recreate web nginx` thay vì chỉ `docker restart`. **Tuyệt đối không dùng `down -v`.**

- **Gate PASS:** `nginx -t` báo `syntax is ok` + `test is successful`; `git ls-files deploy/` chỉ còn `deploy/nginx.conf` và `deploy/odoo.conf.example`.

---

### BƯỚC 3 — Kiểm tra baseline Quy trình 05 trên VPS (rollback an toàn)

```bash
./scripts/run_5_processes.sh 05
```
- **Gate PASS:** Hiện **`Đạt: 1/1`**. Nếu lỗi, đọc traceback và ghi nhận rõ nguyên nhân (lỗi dữ liệu kế toán hay lỗi code `vendor_bill.py` / `homestay_account`) trước khi deploy.

---

### BƯỚC 4 — Rà soát tổng thể, Commit (3 commit sạch) & Push kích hoạt GitHub Actions CI

1. Kiểm tra lại toàn bộ file trước khi commit:
   ```bash
   python3 -m compileall -q addons scripts
   find addons deploy scripts .github -type f -size 0
   ! grep -rn "fonts.googleapis.com/css2" addons/ --include="*.css"
   ! grep -rnE "<td[^>]*\bt-field=" addons/ --include="*.xml"
   ! git ls-files | grep -E '\.(pem|key)$|\.env\.vps$|\.dump$|deploy/odoo\.conf$'
   ```
   *(Phải không có file 0 byte, không lỗi syntax, không secret/key.)*
2. Tách thành 3 commit logic:
   - **Commit 1:** `Phase 1-2: backend UI overhaul, BPMN gaps, VietQR, PDF reports, process 06`
     - Gồm `addons/*`, `scripts/processes/06_kiem_ke.py`, `scripts/run_5_processes.sh`.
   - **Commit 2:** `Tests & CI: align tests with QT-04/QT-05/room detail page and add GitHub Actions CI`
     - Gồm 3 file test đã sửa + `.github/workflows/ci.yml`.
   - **Commit 3:** `Phase 3 (3.1-3.2): pin images, Compose hardening, Nginx rate-limit, odoo.conf template`
     - Gồm `Dockerfile`, `docker-compose.vps.yml`, `deploy/nginx.conf`, `deploy/odoo.conf.example`, `.gitignore`, `scripts/deploy_vps.sh`.
3. `git push origin main` và kiểm tra kết quả workflow **GitHub Actions CI** (cả 2 job **`Lint addons & scripts`** và **`Odoo 18 tests`** phải xanh).
- **Gate PASS:** Git local sạch (`git status` trống), CI trên GitHub xanh 100%.

---

### BƯỚC 5 — Deploy an toàn lên Azure VPS (`70.153.136.111`)

1. **Backup trước deploy trên VPS** (kiểm tra file dump tạo ra có dung lượng > 0):
   ```bash
   ssh -i /home/kedora/SEM5/ERP/project/motelhub_key.pem azureuser@70.153.136.111 '
     mkdir -p ~/backups
     if [ -x ~/odoo-motel/scripts/backup_vps.sh ]; then
       ~/odoo-motel/scripts/backup_vps.sh
     else
       docker exec odoo-motel-db-1 pg_dump -U odoo -Fc neondb > ~/backups/pre_deploy_$(date +%Y%m%d_%H%M%S).dump
     fi
     ls -lh ~/backups/ | tail -5
   '
   ```
2. **Sao lưu tạm `deploy/odoo.conf`, đồng bộ code mới, khôi phục `deploy/odoo.conf`:**
   ```bash
   ssh -i /home/kedora/SEM5/ERP/project/motelhub_key.pem azureuser@70.153.136.111 'set -e
     cd ~/odoo-motel
     cp deploy/odoo.conf /tmp/odoo.conf.keep
     git fetch origin --quiet
     git checkout -q main
     git reset -q --hard origin/main
     mv /tmp/odoo.conf.keep deploy/odoo.conf
     chmod 600 deploy/odoo.conf
     git log --oneline -3
     git status --short
   '
   ```
   *(Phải thấy `git status --short` trống hoàn toàn!)*
3. **Build image mới (từ `Dockerfile` đã pin digest) & áp dụng `docker-compose.vps.yml` (KHÔNG `down -v`):**
   ```bash
   ssh -i /home/kedora/SEM5/ERP/project/motelhub_key.pem azureuser@70.153.136.111 'set -e
     cd ~/odoo-motel
     docker build -t odoo-motel-web .
     docker compose -p odoo-motel --env-file .env.vps -f docker-compose.vps.yml up -d
   '
   ```
4. **Nâng cấp đủ 5 module, dọn cache Nginx & restart `web`/`nginx`:**
   ```bash
   ssh -i /home/kedora/SEM5/ERP/project/motelhub_key.pem azureuser@70.153.136.111 'set -e
     docker exec odoo-motel-web-1 sh -c "odoo -c /etc/odoo/odoo.conf --no-http --stop-after-init -d neondb --db_host=\"\$HOST\" --db_port=\"\$PORT\" --db_user=\"\$USER\" --db_password=\"\$PASSWORD\" -u homestay_booking,homestay_website_booking,homestay_account,homestay_roles,homestay_inventory_ops" 2>&1 | grep -E "Modules loaded|ERROR|CRITICAL|Traceback" | tail -25
     docker restart odoo-motel-web-1 >/dev/null
     docker exec odoo-motel-nginx-1 sh -c "rm -rf /var/cache/nginx/odoo/*"
     docker restart odoo-motel-nginx-1 >/dev/null
   '
   ```
- **Gate PASS:** In ra `Modules loaded`, không có `ERROR`/`CRITICAL`/`Traceback`; cả 3 container đều chạy (`Up`).

---

### BƯỚC 6 — Hoàn thiện 3.3 (VPS OS Hardening: UFW, Fail2ban, PBKDF2 `admin_passwd`)

1. **Bật `ufw` (mở SSH `22/tcp` & web `8069/tcp` TRƯỚC):**
   ```bash
   ssh -i /home/kedora/SEM5/ERP/project/motelhub_key.pem azureuser@70.153.136.111 'set -e
     sudo ufw default deny incoming
     sudo ufw default allow outgoing
     sudo ufw allow 22/tcp
     sudo ufw allow 8069/tcp
     sudo ufw --force enable
     sudo ufw status numbered
   '
   ```
2. **Cài & bật `fail2ban` cho `sshd`:**
   ```bash
   ssh -i /home/kedora/SEM5/ERP/project/motelhub_key.pem azureuser@70.153.136.111 'set -e
     sudo apt-get update -qq
     sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq fail2ban
     sudo tee /etc/fail2ban/jail.local >/dev/null <<EOF
   [DEFAULT]
   bantime  = 1h
   findtime = 10m
   maxretry = 5

   [sshd]
   enabled = true
   EOF
     sudo systemctl enable --now fail2ban
     sudo systemctl is-active fail2ban
     sudo fail2ban-client status sshd
   '
   ```
3. **Đặt `admin_passwd` dạng PBKDF2 hash mạnh trong `~/odoo-motel/deploy/odoo.conf`:**
   - Sinh mật khẩu ngẫu nhiên 24 ký tự ngay trên VPS (gửi lại cho user qua kênh an toàn hoặc ghi vào `~/.odoo_master_password` `chmod 600` trên VPS — **KHÔNG ghi vào Git / repo**).
   - Hash bằng `passlib.context.CryptContext(['pbkdf2_sha512'])` bên trong container `odoo-motel-web-1`.
   - Thêm/cập nhật dòng `admin_passwd = $pbkdf2-sha512$...` trong `~/odoo-motel/deploy/odoo.conf` (`chmod 600`).
   - Restart `odoo-motel-web-1` và xác nhận `cd ~/odoo-motel && git status --short` vẫn **trống**.
- **Gate PASS:** `ufw active`, `fail2ban active`, kết nối SSH mới vẫn thông, `admin_passwd` đã hash, `git status` trên VPS sạch.

---

### BƯỚC 7 — Nghiệm thu tổng thể cuối cùng (Final Verification Gate)

Chạy đầy đủ bộ kiểm tra sau và báo cáo kết quả cho user:

1. **6/6 quy trình ERP (chế độ rollback an toàn):**
   ```bash
   ./scripts/run_5_processes.sh all
   ```
   → Phải hiện **`Đạt: 6/6`** (bao gồm **`05_ke_toan.py`** và **`06_kiem_ke.py`**).
2. **Docker healthcheck, memory limit & log rotation:**
   ```bash
   ssh -i /home/kedora/SEM5/ERP/project/motelhub_key.pem azureuser@70.153.136.111 '
     docker inspect odoo-motel-db-1 odoo-motel-web-1 odoo-motel-nginx-1 \
       --format "{{.Name}}: Health={{.State.Health.Status}} Mem={{.HostConfig.Memory}} MaxSize={{index .HostConfig.LogConfig.Config \"max-size\"}}"
   '
   ```
   → Cả 3 đều `Health=healthy`, `Mem > 0`, `MaxSize=20m`.
3. **HTTP status, Security headers & Rate-limit:**
   ```bash
   for u in /vi /vi/dat-phong /vi/dat-phong/phong/1 /web/login /web/signup /web/health; do
     printf '%s -> ' "$u"
     curl -s -o /dev/null -w '%{http_code}\n' "http://70.153.136.111:8069$u"
   done
   curl -sI http://70.153.136.111:8069/web/login | grep -iE "server:|x-content-type-options|x-frame-options|referrer-policy"
   ```
   → Tất cả HTTP `200`, đủ 3 security header, `Server: nginx` không lộ phiên bản; gửi burst vượt ngưỡng vào `/vi/web/login` hoặc `/vi/dat-phong/gui` trả **`429`**.
4. **Log sạch & Git sạch:**
   - `docker logs --since 5m odoo-motel-web-1` không có `ERROR`/`CRITICAL`/`Traceback`.
   - Cả local và VPS cùng trỏ 1 commit SHA trên `main` và `git status --short` đều trống.
   - GitHub Actions CI xanh cả 2 job (`Lint addons & scripts` + `Odoo 18 tests`).

---

## 3. PHẠM VI KHÔNG ĐỤNG TỚI TRONG LƯỢT NÀY
- **3.4 HTTPS/TLS:** Bỏ theo quyết định hiện tại của người dùng.
- **Phase 4 (Offsite backup / Monitoring / dọn công ty demo Odoo gốc):** Để sang đợt sau nếu cần.
- **Không sửa dữ liệu production (`neondb`)** bằng `--commit` trong lúc kiểm thử.
---

## 4. KẾT QUẢ THỰC HIỆN (2026-12-24)
Commit triển khai: `fd5baf0` (Phase 1–2) → `a6d049b` (tests & CI) → `f564a99` (Phase 3.1–3.2) → `a849000` (fix deploy).

| Hạng mục | Kết quả |
|---|---|
| CI 4 bộ test Odoo | `0 failed, 0 error(s) of 27 tests`; GitHub Actions xanh cả 2 job |
| Deploy `--recreate` | `Modules loaded`, 3/3 container `healthy`, log `ERROR/CRITICAL/Traceback` = 0 sau restart |
| HTTP | `/vi`, `/vi/dat-phong`, `/web/login`, `/web/signup`, `/web/health` = **200** (nội bộ và từ Internet) |
| Security headers | `Server: nginx` (không lộ phiên bản), có `X-Frame-Options`, `X-Content-Type-Options`, `Referrer-Policy` |
| Rate-limit | burst 40 request vào `/web/login` → **24×429**, 16×200 |
| Memory limit + healthcheck | db 1g / web 2g / nginx 256m, `restart: unless-stopped`, cả 3 `healthy` |
| Quy trình ERP | `./scripts/run_5_processes.sh all` trên VPS → **Đạt: 6/6** (rollback, không `--commit`) |
| UFW | `active`, default deny incoming, allow 22/8069/80/443 (bật sau khi đã mở 22) |
| Fail2ban | `active`, jail `[sshd]` bantime 1h / findtime 10m / maxretry 5, backend systemd |
| `admin_passwd` | Hash **PBKDF2-SHA512** trong `~/odoo-motel/deploy/odoo.conf` (mode 640, group 101, không vào git); mật khẩu master lưu tại `~/.odoo_master_password` (mode 600) trên VPS; `passlib.verify` = True |

**Sự cố & cách xử lý trong lượt deploy đầu (`--recreate`):**
- `deploy/odoo.conf` bị `chmod 600` (chủ `azureuser`) trong khi container chạy uid 100/gid 101 → `configparser.read()` nuốt lỗi quyền, entrypoint báo `No section: options`, web restart loop; nginx fail `host not found in upstream "web:8069"`.
- Fix trong `scripts/deploy_vps.sh`: `chgrp 101` + `chmod 640` (fallback 644), giữ file qua `git reset --hard`; **fail loudly** nếu upgrade không in `Modules loaded` hoặc log có `ERROR/CRITICAL/Traceback`; **fail** nếu web không `healthy` sau recreate.
- Fix trong `docker-compose.vps.yml`: `nginx` `depends_on: web: condition: service_healthy` để không khởi động trước khi web sẵn sàng.
- Ghi chú: Odoo tự gửi `X-Frame-Options` + `X-Content-Type-Options` nên response HTML có header lặp cùng giá trị (vô hại, giữ để phủ cả asset tĩnh).
