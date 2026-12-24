# KẾ HOẠCH AUDIT & CẢI TIẾN TOÀN DIỆN — ERP, GIAO DIỆN QUẢN LÝ ODOO & DEVOPS

> **Dự án:** Nhà nghỉ Hoa Phượng (`Pentabug` ERP — Odoo 18 Community)
> **Môi trường live:** `http://70.153.136.111:8069/` (PostgreSQL 18.7 cục bộ, Nginx 1.27, Docker Compose)
> **Ngày audit:** 24/12/2026
> **Tài liệu đối chiếu:** Đặc tả BPMN **3.2.2 (Bán hàng)** *(gồm file Drive `Quy trình bán hàng.drawio`, 124.7 KB)*, **3.3.2 (Mua hàng)**, **3.4.2 (Nhập kho)**, **3.6 (Kiểm kê kho)**, **3.7 (Xuất kho)** + kiểm tra trực tiếp mã nguồn 5 addons, Live DB `neondb`, VPS & Git.

---

## TỔNG QUAN HIỆN TRẠNG (SCORECARD)

| Trụ cột | Điểm hiện tại | Nhận định ngắn gọn |
| :--- | :---: | :--- |
| **1. Nghiệp vụ ERP & BPMN** | **7.5 / 10** | Lõi kiểm soát (state machine, SoD, kiểm đếm 2 người, 3-way matching) tốt; nhưng còn **3 lỗi sống/đứt gãy P0** (`web.base.url`, `price_per_day = 0`, bán Minibar chưa trừ `HP3/Minibar`). |
| **2. Giao diện Quản lý Odoo (Backend UI/UX)** | **5.0 / 10** | Website khách hàng đã đẹp chuẩn OTA, nhưng **giao diện quản lý nội bộ còn sơ sài**: lệch màu thương hiệu, không có Dashboard tổng quan, thiếu Kanban/Search/Pivot ở nhiều màn hình, Form `Phiếu thuê` dồn 10–12 nút trên header, menu phân mảnh, `backend.css` chỉ 110 dòng. |
| **3. DevOps, Hạ tầng & Bảo mật** | **4.5 / 10** | Đã tối ưu PG18 + Nginx cache + swap, nhưng **thiếu hoàn toàn backup tự động, HTTPS/TLS, firewall, fail2ban, CI/CD, Docker limits/log rotation**, và bị **Git drift nặng** giữa local ↔ VPS. |

---

## PHẦN 1 — KẾT QUẢ AUDIT CHI TIẾT (CÓ BẰNG CHỨNG THỰC TẾ)

### 1.1. Audit ERP đối chiếu 5 quy trình BPMN

| Quy trình | Độ khớp | Lỗ hổng / Lỗi thực tế phát hiện |
| :--- | :---: | :--- |
| **3.2.2 Bán hàng** | **~75%** | - **`[P0]`** `web.base.url` trong Live DB tự nhảy về `http://odoo` → mã QR phiếu xác nhận sinh link chết.<br>- **`[P0]`** Cả 6 phòng (`101..302`) có `price_per_day = 0.0`. Web fallback sang `price_per_night`, còn backend (`booking.py:399-407`) trả thẳng `0 ₫` → lệch giá web và phiếu thuê.<br>- **`[P0]`** `homestay.service` / `homestay.service.line` không liên kết `product.product` hay `stock.picking` → **Bước 28** dùng Minibar **không trừ tồn `HP3/Minibar`**.<br>- **`[P1]`** `homestay_website_booking.bank_details` chưa cấu hình trong DB; thiếu **VietQR động** (bước 15 & 37).<br>- **`[P2]`** `res.partner` thiếu `Số CCCD/Hộ chiếu` và smart button **`Lịch sử lưu trú`** (Thư viện dữ liệu 3.2.2.2). |
| **3.3.2 Mua hàng** | **~88%** | - **`[P1]`** **Bước 31–32 (AP):** `vendor_bill.py` bắt **mọi** hóa đơn NCC đều phải qua Quản lý duyệt, chưa có **hạn mức phê duyệt thanh toán** (`≤ hạn mức` vs `> hạn mức`).<br>- **`[P2]`** Chưa có mẫu in / thông báo từ chối PR chuẩn hóa và báo cáo tổng hợp chi phí mua theo NCC. |
| **3.4.2 Nhập kho** | **~90%** | - **`[P2]`** Thiếu mẫu in QWeb PDF **Biên bản kiểm nghiệm / Biên bản chênh lệch nhập kho** (bước 5 & 21).<br>- **`[P2]`** Thiếu trường `Trạng thái xử lý chênh lệch` (`Mới ghi nhận / Đang chờ NCC / Đã xử lý`). |
| **3.7 Xuất kho** | **~85%** | - **`[P1]`** `Pentabug` (`company_id=3`) chưa có vị trí riêng **`Virtual Locations/Tiêu hao`** (`usage='inventory'`, `scrap_location=False`). `stock_request.py` đang dùng tạm `Virtual Locations/Inventory adjustment` (id=52) → trộn lẫn xuất tiêu hao và điều chỉnh kiểm kê.<br>- **`[P0]`** Đứt liên kết với bước 28 của quy trình bán hàng (xem mục 3.2.2). |
| **3.6 Kiểm kê kho** | **~88%** | - **`[P2]`** `homestay.inventory.count` đã xử lý rất tốt 2 người đếm độc lập, cutoff snapshot, chặn sửa tồn khi đang đếm, check biến động trước `Apply`; nhưng thiếu **mẫu in QWeb PDF Báo cáo kiểm kê** (bước 13).<br>- **`[P2]`** Chưa có script kiểm thử `scripts/processes/06_kiem_ke.py` và chưa đưa vào kịch bản demo. |
| **Dữ liệu nền (Chung)** | **—** | - Live DB còn 3 công ty demo rác của Odoo gốc (`San Francisco`, `Chicago`, `VN Company`) và mới có 2 dịch vụ `[DEMO]` (`DEMO-NUOC`, `DEMO-GIATUI`). |

---

### 1.2. Audit Giao diện Quản lý Odoo (Backend UI/UX)

Kiểm tra trực tiếp `backend.css`, `room_views.xml`, `booking_views.xml`, `complaint_views.xml`, `housekeeping_views.xml`, `service_views.xml`, `purchase_request_views.xml`, `stock_request_views.xml`, `count_views.xml` và `menus.xml`:

| # | Mức độ | Vấn đề UI/UX thực tế | Bằng chứng trong mã nguồn | Ảnh hưởng khi sử dụng / demo |
| :-: | :---: | :--- | :--- | :--- |
| **1** | **P1** | **Lệch nhận diện thương hiệu & thiếu App Icons riêng** | Website dùng **Hoa Phượng** (`#f7f4f0` kem ấm + `#f28c52` cam), nhưng Backend ([backend.css](file:///home/kedora/SEM5/ERP/project/odoo-motel/addons/homestay_website_booking/static/src/css/backend.css)) dùng xanh rừng đậm (`#0f3d34`). Chưa có bộ App Icon SVG/PNG riêng cho `Quản Lý Nhà Nghỉ`, `Kế toán nhà nghỉ`, `Kiểm kho nhà nghỉ`. | Cảm giác như 2 phần mềm khác nhau ghép lại, thiếu tính chuyên nghiệp khi thuyết trình. |
| **2** | **P1** | **Không có Dashboard Tổng quan Vận hành** | Bấm vào app **`Quản Lý Nhà Nghỉ`** nhảy thẳng vào Kanban phòng đơn thuần; không có KPI tổng hợp (số phòng trống/đang ở/đang dọn/bảo trì, công suất %, khách check-in/out hôm nay, doanh thu ngày/tháng, hàng đợi PR/YCXK/Duyệt chi/Bảo trì). | Quản lý và Lễ tân phải mở 5–6 menu rời rạc để nắm tình hình vận hành. |
| **3** | **P1** | **Kanban `Quản lý phòng` còn thô & thiếu tác vụ nhanh** | [room_views.xml](file:///home/kedora/SEM5/ERP/project/odoo-motel/addons/homestay_booking/views/room_views.xml#L7-L32): không hiển thị **ảnh thu nhỏ phòng**, không có **viền màu trạng thái**, lộ **`Theo ngày: 0 ₫`**, không có nút nhanh (`Tạo phiếu thuê`, `Xem khách đang ở`, `Báo hỏng`), không `default_group_by="state"` hay nhóm theo Tầng. | Nhìn bảng phòng đơn điệu, khó quét nhanh phòng trống/hỏng, thao tác chậm. |
| **4** | **P1** | **Thiếu Kanban / Search / Pivot / Graph ở nhiều màn hình lõi** | - `Phiếu thuê`: **thiếu Kanban** (`list,form,calendar,pivot,graph`).<br>- `Bảo trì & Khiếu nại`: **thiếu Kanban** (`list,form,pivot,graph`).<br>- `Công việc dọn phòng`: **thiếu Kanban** & **thiếu Search View**, chưa có thanh tiến độ checklist `x/4`.<br>- `Yêu cầu mua hàng` & `Yêu cầu xuất kho`: **thiếu Kanban, Search View, Pivot & Graph** (`list,form` thuần). | Kéo-thả, lọc nhanh theo trạng thái/người phụ trách và báo cáo chi phí mua/xuất bị hạn chế nặng. |
| **5** | **P1** | **Header Form `Phiếu thuê` quá tải nút bấm (10–12 nút)** | [booking_views.xml](file:///home/kedora/SEM5/ERP/project/odoo-motel/addons/homestay_booking/views/booking_views.xml) + các view kế thừa nhồi chung: `In phiếu xác nhận`, `In phiếu thanh toán`, `Ghi nhận thu / hoàn cọc`, `Xác nhận`, `Nhận phòng`, `Trả phòng`, `Hoàn tất`, `Hủy phiếu`, `Khiếu nại của lượt thuê`, `Xuất kho / Minibar`, `Tạo hóa đơn nháp`, `Đối soát khoản thu` trên 1 hàng header, **không dùng `oe_button_box` (Smart Stat Buttons)**. | Thanh công cụ bị tràn/gãy dòng trên màn hình laptop & tablet, rối mắt người dùng mới. |
| **6** | **P2** | **Thiếu Ribbon, Alert Banner nghiệp vụ & tổng cột trên List** | Form `Phiếu thuê` chưa có Ribbon (`Đã hủy` / `Hoàn tất`) hay hộp cảnh báo trực quan khi **thiếu CCCD (QT-04)** hoặc **còn nợ**. List `Phiếu thuê` thiếu cột **`Tình trạng tài chính`** (`financial_state`) và **`sum=`** tổng doanh thu/công nợ. Form `Phòng` thiếu Smart Stat Buttons (đếm phiếu thuê / phiếu bảo trì / khiếu nại). | Người dùng không thấy ngay điểm nghẽn trên chứng từ và phải bấm vào từng dòng để cộng tiền. |
| **7** | **P2** | **Menu top-level phân mảnh & wording chưa tự nhiên** | `Kiểm kho nhà nghỉ` nằm thành 1 app riêng ở thanh menu chính thay vì gom gọn dưới `Quản Lý Nhà Nghỉ → Đề xuất Kho & Mua hàng`. Tab trong [count_views.xml](file:///home/kedora/SEM5/ERP/project/odoo-motel/addons/homestay_inventory_ops/views/count_views.xml#L125) dùng từ **`Bút tích điều chỉnh kho`** (nên là **`Điều chỉnh tồn kho đã áp dụng`**). | Menu trên thanh ứng dụng lộn xộn, thuật ngữ khó đọc với giảng viên/nhân viên. |
| **8** | **P2** | **Chưa tận dụng `<searchpanel>` bên trái** | Không màn hình nào (`Phòng`, `Phiếu thuê`, `Bảo trì`, `YCMH`, `YCXK`) có `<searchpanel>` để lọc nhanh 1 click theo Trạng thái / Loại phòng / Tầng / Bộ phận. | Mất đi 1 trong những điểm UX mạnh nhất của Odoo 18. |
| **9** | **P2** | **`backend.css` quá mỏng (110 dòng), chưa tối ưu Tablet/Mobile** | Chỉ style navbar xanh & thẻ `hp-room-card`; chưa tùy biến card Form sheet, statusbar, alert banner, button box, bảng List padding/zebra, và breakpoint mobile/tablet cho Buồng phòng & Kỹ thuật đi kiểm tra từng tầng. | Trên màn hình nhỏ/tablet, thẻ Kanban và header form dễ vỡ bố cục. |

---

### 1.3. Audit DevOps, Hạ tầng & Bảo mật (VPS `70.153.136.111` & Repo)

| # | Mức độ | Vấn đề thực tế | Bằng chứng trực tiếp | Rủi ro vận hành |
| :-: | :---: | :--- | :--- | :--- |
| **1** | **P0** | **Git Drift nghiêm trọng & deploy thủ công** | Local HEAD `bf2a737`, VPS HEAD `a4d06ee` + **20 file dirty** + `deploy/` & `docker-compose.vps.yml` nằm untracked trên VPS. [docker-compose.yml](file:///home/kedora/SEM5/ERP/project/odoo-motel/docker-compose.yml) ở repo vẫn trỏ Neon cũ. | Mất cấu hình production khi dựng lại VPS; dễ ghi đè code khi nhiều người deploy; không rollback an toàn. |
| **2** | **P0** | **HTTP thuần `:8069`, không HTTPS/TLS** | Nginx chỉ `listen 8069;`. [qr_scanner.xml](file:///home/kedora/SEM5/ERP/project/odoo-motel/addons/homestay_booking/views/qr_scanner.xml#L30-L44) yêu cầu HTTPS cho camera trình duyệt. | Lộ mật khẩu đăng nhập & CCCD khách dạng plaintext; **tính năng Quét QR bằng camera bị chặn**. |
| **3** | **P0** | **Không có Backup tự động (`RPO = ∞`)** | `crontab -l` trống (`NO_USER_CRON`); chỉ có 1 dump tay cũ `neondb_neon_backup.dump`. | Hỏng ổ đĩa hoặc xóa nhầm DB/filestore là mất trắng toàn bộ dữ liệu & ảnh phòng/chứng từ. |
| **4** | **P0** | **`.gitignore` thiếu rule bảo vệ private key** | [`.gitignore`](file:///home/kedora/SEM5/ERP/project/odoo-motel/.gitignore) không chặn `*.pem`, `*.key`, `*.dump`, `.env.vps`, `.aws/`, `.codex/`. File `motelhub_key.pem` đang nằm cạnh workspace. | Nguy cơ đẩy nhầm SSH private key lên GitHub khi `git add .`. |
| **5** | **P1** | **Không Firewall, không Fail2ban, không Rate Limit** | `ufw = inactive`, `fail2ban = inactive`, `nginx.conf` thiếu `limit_req_zone`, `server_tokens off`, security headers (`X-Frame-Options`, `X-Content-Type-Options`, `Referrer-Policy`). | Dễ bị brute-force `/web/login`, spam tạo tài khoản `/web/signup` hoặc spam đặt phòng. |
| **6** | **P1** | **Docker thiếu Log Rotation, Memory Limits & Healthchecks** | `docker inspect`: `web` và `nginx` đều `Mem=0`, `MaxSize=` (rỗng), `Health=NONE`. | Log container phình làm đầy ổ **29 GB**; OOM Odoo có thể treo cả VPS **3.8 GB**; dịch vụ chết âm thầm. |
| **7** | **P1** | **Dockerfile unpinned & chưa có CI/CD** | [Dockerfile](file:///home/kedora/SEM5/ERP/project/odoo-motel/Dockerfile) dùng tag động `odoo:18.0`; chưa có `.github/workflows/` chạy 4 bộ test sẵn có (`addons/*/tests/test_*.py`). | Build lại dễ kéo bản Odoo mới gây vỡ override (từng gặp lỗi AP payment); bug lọt thẳng lên VPS. |

---

## PHẦN 2 — LỘ TRÌNH CẢI TIẾN 5 GIAI ĐOẠN (PHASE 0 → PHASE 4)

### Phase 0 — Vá lỗi sống DB, Đồng bộ Git & Backup tự động `[P0 — ~45 phút]`

**Mục tiêu:** Chấm dứt ngay lỗi QR chết, lỗi giá `0 ₫`, nguy cơ lộ key và mất dữ liệu.

| Việc cần làm | File / Tài nguyên tác động | Tiêu chí nghiệm thu (AC) |
| :--- | :--- | :--- |
| Khóa `web.base.url` = `http://70.153.136.111:8069` *(hoặc domain HTTPS ở Phase 3)* và bật `web.base.url.freeze = True`. | `ir_config_parameter` trên `neondb` | Restart container xong `web.base.url` không nhảy về `http://odoo`; QR in ra trỏ đúng URL sống. |
| Cấu hình `homestay_website_booking.bank_details` & `homestay_website_booking.booking_policy`. | `ir_config_parameter` | Trang xác nhận đặt phòng hiển thị đầy đủ thông tin chuyển khoản và chính sách cọc/hủy. |
| Cập nhật `price_per_day` cho 6 phòng (`101..302`) và đồng bộ fallback `room.price_per_day or room.price_per_night` ở Backend. | Live DB + `addons/homestay_booking/models/booking.py` | Giá thuê theo ngày trên Website và `Phiếu thuê` khớp nhau 100%, không còn `0 ₫`. |
| Bổ sung `.gitignore` chặn `*.pem`, `*.key`, `*.dump`, `.env.vps`, `.aws/`, `.codex/`. | `.gitignore` | `git status` không bao giờ gợi ý add file key/env/dump. |
| Đưa `docker-compose.vps.yml`, `deploy/nginx.conf`, `deploy/odoo.conf.template` vào Git; đồng bộ sạch VPS ↔ Git (hết 20 file dirty); viết `scripts/deploy_vps.sh`. | Repo root, `deploy/`, `scripts/deploy_vps.sh` | VPS & Local cùng 1 commit SHA; deploy lặp lại bằng 1 lệnh an toàn có smoke check. |
| Tạo `scripts/backup_vps.sh` + cron chạy `02:00` hàng ngày (`pg_dump -Fc neondb` + `tar.gz` filestore, giữ 14 ngày). | `scripts/backup_vps.sh` + crontab trên VPS | Chạy thử 1 lần thành công, sinh file dump + archive hợp lệ và kiểm tra được bằng `pg_restore --list`. |

---

### Phase 1 — Cải tổ Giao diện Quản lý Odoo (Backend UI/UX Overhaul) `[P1 — ~2.5–3 giờ]`

**Mục tiêu:** Đưa giao diện quản lý nội bộ lên cùng đẳng cấp trực quan, hiện đại và đồng nhất với Website Hoa Phượng.

| Hạng mục UI/UX | Chi tiết thay đổi cụ thể | File tác động | Tiêu chí nghiệm thu (AC) |
| :--- | :--- | :--- | :--- |
| **1.1. Design System & App Icons đồng bộ** | Nâng cấp `backend.css`: giữ độ tương phản cao cho thao tác ERP nhưng đồng bộ màu nhấn thương hiệu **Hoa Phượng** (Primary Forest/Slate kết hợp accent **Terracotta/Cam `#e07638`**, nền workspace ấm nhẹ `#f6f4f1`, typography `Be Vietnam Pro`, bo góc nhất quán, shadow tinh tế, responsive Tablet/Mobile). Thêm App Icon SVG/PNG riêng cho các app `Quản Lý Nhà Nghỉ`, `Kế toán nhà nghỉ`. | `addons/homestay_website_booking/static/src/css/backend.css`, `static/description/icon.png` của từng addon | Backend & Website nhận diện thống nhất; dễ nhìn trên cả desktop 1366px và tablet 768px. |
| **1.2. Dashboard Tổng quan Nhà nghỉ** | Xây trang chủ mặc định khi bấm **`Quản Lý Nhà Nghỉ`** (OWL Dashboard nhẹ hoặc action tổng hợp read-only bằng RPC):<br>- **Dải KPI trên cùng:** Tổng phòng, Sẵn sàng, Đang có khách, Đang dọn, Bảo trì, **Tỷ lệ lấp đầy (%)**, **Doanh thu hôm nay/tháng**.<br>- **Cần xử lý ngay (clickable cards):** Phiếu chờ check-in hôm nay, Công việc dọn phòng chờ làm, PR chờ kiểm/duyệt, YCXK thiếu hàng/chờ bàn giao, Hóa đơn NCC chờ duyệt chi, Sự cố bảo trì đang mở. | Mới: `addons/homestay_booking/static/src/dashboard/` (hoặc view tổng quan + menu `Tổng quan` sequence 1) | Mở app thấy ngay bức tranh vận hành trong 1 giây; bấm vào từng thẻ nhảy đúng danh sách đã lọc. |
| **1.3. Nâng cấp Kanban `Quản lý phòng`** | Hiển thị **ảnh thu nhỏ phòng**, **viền màu trái/trên theo 5 trạng thái** (Xanh lá = Sẵn sàng, Xanh dương = Đã đặt, Tím/Cam = Đang có khách, Vàng = Đang dọn, Xám/Đỏ = Bảo trì), ẩn `Theo ngày` nếu `= 0`, thêm nút hành động nhanh trên thẻ (**`Tạo phiếu thuê`**, **`Xem phiếu đang ở`**, **`Đã dọn xong`**, **`Báo hỏng`**), thêm `<searchpanel>` lọc theo Trạng thái / Loại phòng / Tầng. | `addons/homestay_booking/views/room_views.xml`, `backend.css` | Lễ tân/Buồng phòng phân biệt phòng bằng màu + ảnh tức thì, thao tác nhanh chỉ 1 click. |
| **1.4. Bổ sung Kanban + `<searchpanel>` + Search/Pivot/Graph** | - **`Phiếu thuê`**: thêm Kanban (kéo/nhìn theo giai đoạn) + `<searchpanel>` + List thêm cột `financial_state` badge & `sum=` tổng tiền/công nợ.<br>- **`Bảo trì & Khiếu nại`**: thêm Kanban nhóm theo `state`, hiển thị badge `Nghiêm trọng` & avatar người xử lý + `<searchpanel>`.<br>- **`Công việc dọn phòng`**: thêm Kanban hiển thị **thanh tiến độ checklist `x/4`** + Search View (Lọc `Chưa dọn / Đang dọn / Đã dọn`, Group By nhân viên/phòng).<br>- **`Yêu cầu mua hàng` & `Yêu cầu xuất kho`**: thêm Kanban + Search View (lọc theo trạng thái, bộ phận, ngày tạo, thiếu hàng) + Pivot/Graph chi phí mua & lượng xuất tiêu hao. | `booking_views.xml`, `complaint_views.xml`, `housekeeping_views.xml`, `purchase_request_views.xml`, `stock_request_views.xml` | 100% màn hình nghiệp vụ chính có đủ `Kanban / List / Form / Search (+ Pivot/Graph)` và `<searchpanel>`. |
| **1.5. Tái cấu trúc Form `Phiếu thuê` & `Phòng` (Smart Buttons + Ribbon + Alert)** | - Dọn header `Phiếu thuê` chỉ giữ **2–4 nút chuyển trạng thái chính** (`Xác nhận`, `Nhận phòng`, `Trả phòng`, `Hoàn tất`, `Hủy phiếu`).<br>- Chuyển các nút liên kết/in sang **`oe_button_box`** (Smart Stat Buttons có icon + số đếm): **`Khiếu nại`**, **`Dọn phòng`**, **`Xuất kho / Minibar`**, **`Hóa đơn`**, **`In xác nhận` / `In biên lai`**.<br>- Thêm **Ribbon** (`Hoàn tất` / `Đã hủy`) và **Alert Banner** nhắc trực tiếp ngay đầu form nếu chưa nhập CCCD (QT-04) hoặc còn công nợ.<br>- Form `Phòng`: thêm Smart Stat Buttons đếm `Lượt thuê`, `Bảo trì`, `Khiếu nại`. | `booking_views.xml`, `complaint_views.xml`, `room_views.xml`, `homestay_account/views/booking_views.xml`, `homestay_inventory_ops/views/complaint_stock_views.xml` | Header Form không bao giờ tràn/xuống 2 dòng xấu trên laptop 1366×768; nhìn rõ tình trạng phiếu ngay khi mở. |
| **1.6. Gom gọn Menu & chuẩn hóa thuật ngữ** | - Thêm menu **`Tổng quan`** ở đầu `Quản Lý Nhà Nghỉ`.<br>- Gắn lối tắt **`Kiểm kho nhà nghỉ`** gọn vào `Quản Lý Nhà Nghỉ → Đề xuất Kho & Mua hàng` (giữ quyền cho vai trò `group_inventory_counter` truy cập được menu tối giản riêng).<br>- Đổi nhãn tab **`Bút tích điều chỉnh kho`** → **`Điều chỉnh tồn kho đã áp dụng`**. | `menus.xml`, `count_views.xml` | Thanh menu chính gọn, dễ nhớ, thuật ngữ nghiệp vụ chuẩn xác. |

---

### Phase 2 — Đóng 100% khoảng trống nghiệp vụ BPMN `[P1 — ~2.5–3 giờ]`

**Mục tiêu:** Khép kín toàn bộ đặc tả **3.2.2, 3.3.2, 3.4.2, 3.6, 3.7** không còn điểm đứt gãy nào.

| Hạng mục ERP | Chi tiết triển khai | Tiêu chí nghiệm thu (AC) |
| :--- | :--- | :--- |
| **2.1. Liên kết Minibar (3.2.2 Bước 28/31 ↔ 3.7)** | Thêm `product_id` (`product.product`, tùy chọn) và `deduct_minibar_stock` (`Boolean`) trên `homestay.service`. Khi thêm/sửa/xóa `homestay.service.line` gắn hàng Minibar, tự sinh & validate phiếu xuất `HP3/Minibar → Customers` (gắn `booking_id`, idempotent chống trừ trùng, hoàn lại nếu giảm/xóa trước `done`). | Bán 2 chai nước trong `Phiếu thuê` → tồn `HP3/Minibar` giảm đúng `-2`, không đụng `HP3/Stock`; sửa còn 1 → hoàn `+1`. |
| **2.2. Vị trí `Virtual Locations/Tiêu hao` riêng** | Tạo data/XML `Virtual Locations/Tiêu hao` (`usage='inventory'`, `scrap_location=False`, `company_id=Pentabug`) và cập nhật `HomestayStockRequest._find_dest_location` ưu tiên vị trí này. | Xuất vật tư tiêu hao `WH/OUT` tách hẳn khỏi `Inventory adjustment` trên báo cáo kho. |
| **2.3. Hạn mức phê duyệt thanh toán AP (3.3.2 Bước 31–32)** | Thêm cấu hình `homestay.ap_approval_threshold` (mặc định `0` = luôn duyệt; đặt thử `500.000 ₫` khi demo 2 nhánh). Nếu hóa đơn NCC `≤ hạn mức` và đã khớp 3 chứng từ → cho phép thông qua thẳng; nếu `> hạn mức` → bắt buộc `Lập đề nghị chi` → Quản lý `Duyệt đề nghị chi`. | Test được cả 2 nhánh trên live: hóa đơn dưới ngưỡng vs trên ngưỡng. |
| **2.4. Hoàn thiện dữ liệu Khách hàng (3.2.2.2)** | Kế thừa `res.partner`: thêm `homestay_id_card` (`Số CCCD/Hộ chiếu`) và Smart Button **`Lịch sử lưu trú`** (mở danh sách `homestay.booking` của khách). Tự đồng bộ gợi ý CCCD khi chọn khách trên `Phiếu thuê`. | Mở hồ sơ khách thấy ngay CCCD và số lần/lịch sử đã lưu trú. |
| **2.5. VietQR động (3.2.2 Bước 15 & 37)** | Cấu hình `bank_bin`, `bank_account`, `bank_account_name` trong Settings; sinh ảnh **VietQR** động (đúng số tiền cọc 30% hoặc số tiền còn thiếu + nội dung mã phiếu `TH26-xxxxx`) trên trang xác nhận đặt phòng web và phiếu in thanh toán. | Khách quét mã QR bằng app ngân hàng thấy điền sẵn đúng STK, số tiền và nội dung chuyển khoản. |
| **2.6. Mẫu in PDF còn thiếu & Script kiểm kê** | - QWeb PDF **Biên bản kiểm nghiệm / chênh lệch nhập kho** (3.4.2) + trường `Trạng thái xử lý chênh lệch`.<br>- QWeb PDF **Biên bản kiểm kê kho** (3.6 Bước 13).<br>- Script **`scripts/processes/06_kiem_ke.py`** và cập nhật `scripts/run_5_processes.sh` chạy kiểm thử đủ **6/6 quy trình**. | In được PDF đẹp cho cả kiểm hàng nhập kho và báo cáo kiểm kê; `./scripts/run_5_processes.sh all` đạt `6/6`. |

---

### Phase 3 — DevOps Hardening, HTTPS & CI/CD `[P2 — ~1.5–2 giờ]`

**Mục tiêu:** Bảo vệ VPS khỏi tấn công cơ bản, đầy ổ, downtime âm thầm và mở khóa Camera QR Scanner.

| Hạng mục DevOps | Chi tiết triển khai | Tiêu chí nghiệm thu (AC) |
| :--- | :--- | :--- |
| **3.1. Docker Compose Hardening & Pin Image** | - Pin tag/digest cụ thể của `odoo:18.0` trong `Dockerfile`.<br>- Thêm `logging: { driver: json-file, options: { max-size: "20m", max-file: "5" } }` cho cả 3 container.<br>- Thêm `mem_limit` (`db: 1g`, `web: 2g`, `nginx: 256m`).<br>- Thêm `healthcheck` cho `web` (`/web/health`) và `nginx`. | `docker inspect` xác nhận cả 3 service có memory limit, log rotation và status `healthy`. |
| **3.2. Nginx Hardening & Rate Limiting** | - `server_tokens off;`<br>- Security headers: `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy: strict-origin-when-cross-origin`.<br>- `limit_req_zone` riêng cho `/web/login`, `/web/signup`, `POST /dat-phong/*` chống brute-force & spam booking. | Gửi liên tiếp request vượt ngưỡng vào `/web/login` trả `429 Too Many Requests`; headers có mặt khi `curl -I`. |
| **3.3. Bảo mật OS VPS** | - Bật **`ufw`** (chỉ mở `22`, `80`, `443`, `8069`).<br>- Cài & bật **`fail2ban`** bảo vệ `sshd` + `nginx-limit-req`.<br>- Đặt `admin_passwd` dạng hash mạnh trong `odoo.conf`. | `sudo ufw status` = `active`; `systemctl is-active fail2ban` = `active`. |
| **3.4. HTTPS / TLS & mở khóa Camera QR** | - Cấu hình domain thật (hoặc free subdomain `duckdns.org` / `nip.io`) + Let's Encrypt Certbot, redirect `80 → 443`.<br>- Cập nhật `web.base.url` sang `https://...` (giữ `web.base.url.freeze = True`). | Truy cập `https://...` xanh ổ khóa, `Quét mã phiếu thuê` mở được camera trên điện thoại. |
| **3.5. GitHub Actions CI** | Tạo `.github/workflows/ci.yml`: tự chạy `py_compile`, validate cú pháp XML, kiểm tra không có `@import` font CSS2 hoặc `t-field` trên `<td>`, và chạy 4 bộ test Odoo (`test_booking`, `test_accountant_access`, `test_inventory_ops`, `test_website_booking`) trên mỗi push/PR. | Mọi PR đều có dấu kiểm xanh tự động trước khi merge & deploy lên VPS. |

---

### Phase 4 — Scale-up & Quan sát dài hạn (Tùy chọn sau đồ án)

- **Offsite Backup:** Đồng bộ bản backup hàng ngày từ VPS lên Google Drive / Azure Blob (mã hóa trước khi đẩy) + diễn tập restore định kỳ mỗi tháng.
- **Monitoring & Alerting:** Dựng Uptime Kuma hoặc Prometheus/Grafana nhẹ + cảnh báo Telegram/Email khi HTTP 5xx, disk > 80%, container unhealthy hoặc backup fail.
- **Dọn dữ liệu rác Odoo gốc:** Ẩn/loại bỏ 3 công ty demo thừa (`San Francisco`, `Chicago`, `VN Company`) và thay thế dữ liệu `[DEMO]` bằng danh mục phòng/dịch vụ/vật tư vận hành thật.

---

## PHẦN 3 — THỨ TỰ KHUYẾN NGHỊ & KIỂM THỬ NGHIỆM THU

### Thứ tự triển khai tối ưu
1. **Ngay lập tức:** **Phase 0** *(vá lỗi live DB + khóa `.gitignore` + đồng bộ Git/VPS + backup tự động)*.
2. **Đợt 2 (Ấn tượng nhất khi chấm đồ án):** **Phase 1** *(cải tổ toàn bộ giao diện quản lý Odoo Backend: Dashboard + đồng bộ thương hiệu + Kanban + Smart Buttons + `<searchpanel>`)* — song song hoặc ngay sau là **Phase 2** *(Minibar trừ tồn + `Tiêu hao` + hạn mức AP + VietQR + PDF kiểm kê/kiểm nghiệm)*.
3. **Đợt 3 (Chuẩn production):** **Phase 3** *(Docker hardening + Nginx rate-limit + ufw/fail2ban + HTTPS + GitHub Actions CI)*.

### Bộ lệnh nghiệm thu chuẩn sau mỗi Phase
```bash
# 1. Cú pháp Python/XML cục bộ & an toàn secret
python3 -m py_compile addons/*/*/*.py
! grep -rn "fonts.googleapis.com/css2" addons/ --include="*.css"
! grep -rnE "<td[^>]*t-field=" addons/ --include="*.xml"

# 2. Kiểm thử toàn bộ quy trình trên VPS (chế độ rollback sạch)
./scripts/run_5_processes.sh all

# 3. Audit HTTP & CSS bundle sau deploy
for url in /vi /vi/dat-phong /web/login /web/signup; do
  echo -n "$url -> "
  curl -s -o /dev/null -w "%{http_code}\n" "http://70.153.136.111:8069$url"
done
```
