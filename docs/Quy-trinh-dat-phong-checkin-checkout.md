# Quy trình đặt phòng → Check-in → Check-out → Dọn phòng → Hoàn tất

> Bản cập nhật ngày 26-12-2026 theo mã đã triển khai và smoke test rollback trên VPS `neondb`. Nội dung này thay thế các ghi chú lịch sử bên dưới về hóa đơn tự post và trạng thái phòng.

## 1. Vai trò

| Vai trò | Trách nhiệm |
|---|---|
| Khách hàng (P1) | Gửi yêu cầu đặt phòng và cung cấp thông tin nhận dạng khi nhận phòng. |
| Lễ tân (P2) | Xác nhận đơn, kiểm tra giấy tờ gốc, Check-in/Check-out, rà soát và xác nhận hóa đơn, thu số dư. |
| Buồng phòng (P3) | Nhận việc sau Check-out, bắt đầu dọn, hoàn thành checklist 4 mục hoặc báo sự cố/bảo trì. |
| Kế toán (P6) | Đối soát tiền mặt/ngân hàng sau khi hóa đơn đã được thu; không cần chờ đối soát để đóng phiếu nếu hóa đơn đã `in_payment` và số dư bằng 0. |

Luồng không bao gồm mua hàng, nhập/xuất kho hay kiểm kê. Các thao tác hóa đơn và thu tiền dưới đây nằm trong phạm vi vì là điều kiện hoàn tất quy trình Check-out.

## 2. Quy trình và thay đổi trong Odoo

| Bước | Ai thực hiện | Thao tác | Trạng thái/thay đổi |
|---|---|---|---|
| 1. Gửi yêu cầu | Khách hàng (P1) | Chọn phòng khả dụng và gửi yêu cầu đặt phòng. | Tạo phiếu thuê `pending`; phòng chưa bị giữ. |
| 2. Xác nhận đơn | Lễ tân (P2) | Mở `Quản Lý Nhà Nghỉ → Quy trình Bán hàng → Đơn đặt phòng / Bán hàng`, kiểm tra lịch và bấm **Xác nhận đơn**. | Phiếu `pending → confirmed` (**Đã xác nhận**); phòng `available → reserved`. Không yêu cầu thanh toán trước Check-in. |
| 3. Chặn QT-04 | Lễ tân (P2) | Thử Check-in khi thiếu CCCD/Hộ chiếu hoặc chưa xác nhận đã xem giấy tờ gốc. | Odoo chặn; phiếu vẫn `confirmed`, phòng vẫn `reserved`. |
| 4. Check-in hợp lệ | Lễ tân (P2) | Mở wizard; CCCD có thể được điền sẵn từ hồ sơ khách/lần lưu trú trước. Quét/dán QR 7 trường; đối chiếu tên và tích xác nhận đã kiểm tra giấy tờ gốc. | Wizard lưu CCCD và xác nhận; phiếu `confirmed → checked_in`, phòng `reserved → occupied`. |
| 5. Check-out | Lễ tân (P2) | Bấm **Trả phòng** trên phiếu đang lưu trú. | Phiếu `checked_in → checkout`; phòng `occupied → to_clean` (**Chờ dọn**); tạo việc dọn `todo`. Hóa đơn bán được tạo ở `draft`, không tự `action_post()`. |
| 6. Bắt đầu dọn | Buồng phòng (P3) | Mở `Quản Lý Nhà Nghỉ → Buồng phòng → Công việc dọn phòng`, bấm **Bắt đầu dọn**. | Việc dọn `todo → in_progress`; phòng `to_clean → cleaning` (**Đang dọn**). |
| 7. Xác nhận dọn | Buồng phòng (P3) | Tích đủ 4 mục checklist và bấm **Xác nhận đã dọn**. Nếu phát hiện hư hỏng, dùng **Báo sự cố / Bảo trì** thay vì trả phòng về trạng thái sẵn sàng. | Việc dọn `in_progress → done`; nếu không còn việc dọn hoặc ticket chặn phòng, phòng chuyển về `available` (hoặc `reserved` nếu có lịch giữ phòng kế tiếp). Nếu chưa thu tiền, phiếu vẫn `checkout`. |
| 8. Confirm và thu tiền | Lễ tân (P2) | Rà soát hóa đơn nháp, bổ sung phụ phí nếu cần, bấm **Confirm**, sau đó **Register Payment** đủ số dư còn phải thu. | Hóa đơn `draft → posted`; khi số dư bằng 0 và payment state là `in_payment` hoặc `paid`, phiếu tự chuyển `checkout → done` nếu việc dọn đã `done`. Hai điều kiện có thể hoàn tất theo thứ tự nào trước. `action_done()` thủ công vẫn idempotent và bị chặn nếu thiếu điều kiện. |

### Tính tiền theo giờ

Tham số `motelhub.hourly_grace_minutes` mặc định là `15`. Số giờ đã đặt vẫn là mức tối thiểu để không hoàn tiền theo giờ khi khách trả sớm; thời gian thực tế chỉ tăng số giờ tính tiền sau khi trừ ân hạn. Với đặt 1 giờ:

- Thực tế 65 phút → 1 giờ → `220.000 ₫`.
- Thực tế 76 phút → 2 giờ → `440.000 ₫`.

## 3. Kết quả smoke test rollback trên VPS

- **Môi trường:** Odoo 18.0, database `neondb`, ngày 26-12-2026.
- **Cách chạy:** `odoo shell`; toàn bộ kịch bản chạy trong một transaction và gọi `env.cr.rollback()` trong `finally`.
- **Dữ liệu:** khách, người dùng, phòng, booking, hóa đơn và việc dọn giả lập; khung giờ 01-01-2040. Không dùng booking hoặc khách hàng thật.

| Bước kiểm chứng | Kết quả |
|---|---|
| `pending → confirmed`, phòng `available → reserved`, nhãn `confirmed = Đã xác nhận` | **PASS** |
| Thiếu CCCD bị chặn bởi QT-04, booking/phòng không đổi trạng thái | **PASS** |
| Wizard prefill CCCD từ partner, parse QR, xác nhận giấy tờ và Check-in | **PASS** |
| Check-in thành công: phiếu `checked_in`, phòng `occupied` | **PASS** |
| Check-out 65 phút: hóa đơn `draft`, 1 giờ/`220.000 ₫`, phòng `to_clean`, việc dọn `todo` | **PASS** |
| P3 bắt đầu dọn: việc `in_progress`, phòng `cleaning` | **PASS** |
| Checklist 4/4: việc `done`, phòng `available`; booking vẫn `checkout` khi chưa thu tiền | **PASS** |
| Confirm + Register Payment: số dư 0, payment `in_payment`/`paid`, booking tự `checkout → done`; gọi `action_done()` lần nữa không lỗi | **PASS** |
| Check-out 76 phút: hóa đơn `draft`, 2 giờ/`440.000 ₫`, phòng `to_clean`, việc dọn `todo` | **PASS** |
| Sau rollback: booking thử `0`, invoice thử `0`, housekeeping thử `0` | **PASS** |

Lần chạy smoke đầu tiên phát hiện reconcile có thể tự chuyển booking sang `done` trước khi liên kết bản ghi phiếu thu. Đã sửa để tạm hoãn hook auto-done trong lúc reconcile, liên kết xong toàn bộ receipt mới thử hoàn tất booking; lần chạy lại đạt toàn bộ các bước trên.

## 4. Triển khai và backup

- Đã đồng bộ và nâng cấp `homestay_booking`, `homestay_account`, `homestay_website_booking`; không nâng cấp addon kho.
- Lệnh nâng cấp kết thúc thành công; log có `Modules loaded.` và **0 `ERROR` / `CRITICAL` / `Traceback`**. Container `odoo-motel-web-1` healthy sau restart.
- Đã backup DB, filestore, git bundle, tracked diff và untracked files trước khi nâng cấp; các bộ backup được lưu trong `~/backups/` (mốc `20261226_145211` và `20261226_150659`).
- HTTP công khai `/web/login`, `/vi`, `/vi/dat-phong`: **200**. Bundle `web.assets_frontend.min.css`: **200**, chứa selector StayHub cần thiết và hai `@import` có dấu nháy cân bằng, kết thúc `);`. File local `website.css` không chứa `@import`.
- SHA-256 của hai file `booking.py` khớp local/VPS:

| File | Local | VPS |
|---|---|---|
| `addons/homestay_booking/models/booking.py` | `97cd9fa632b7623d3ea75aaa8381cd8ce86c1bfedc6a3176c9a8e6f7bb32963f` | `97cd9fa632b7623d3ea75aaa8381cd8ce86c1bfedc6a3176c9a8e6f7bb32963f` |
| `addons/homestay_account/models/booking.py` | `811f59511ad143ffcd6a89e40e23f922ca485a108f70e4587e37bcdc92902373` | `811f59511ad143ffcd6a89e40e23f922ca485a108f70e4587e37bcdc92902373` |

## 5. Giới hạn kiểm thử

- Kiểm tra tĩnh local: Python AST 19 file, XML parse 6 file, JavaScript syntax, `git diff --check` và CSS `@import`: **PASS**.
- Bộ test Odoo hiện có trên VPS **không PASS** do lỗi fixture/schema ngoài smoke nghiệp vụ:
  - `homestay_account`: assertion cũ `check_access_rights('read')` mong `False` nhưng Odoo trả `True`; `TestLodgingSettlement.setUpClass` lỗi `res_company.po_lead` NULL.
  - `homestay_booking`: `TestHomestayBooking.setUpClass` lỗi `res_partner.autopost_bills` NULL. Lần thử với `--workers=0` dừng do cổng 8069 đang được web server sử dụng.
  - Không sửa production code để che các lỗi test fixture này; smoke rollback trực tiếp trên `neondb` đã chạy thành công như bảng trên.
- Chưa kiểm tra giao diện bằng phiên HTTP đã đăng nhập `admin` vì không có thông tin đăng nhập được cung cấp; các endpoint kiểm tra là anonymous.

## 6. Mã nguồn liên quan

- Booking, QT-04, ân hạn và auto-done: [booking.py](../addons/homestay_booking/models/booking.py).
- Trạng thái phòng và kiểm tra khả dụng: [room.py](../addons/homestay_booking/models/room.py).
- Checklist, vòng đời dọn và báo sự cố: [housekeeping.py](../addons/homestay_booking/models/housekeeping.py).
- Wizard CCCD/QR: [checkin_wizard.py](../addons/homestay_booking/wizard/checkin_wizard.py).
- Draft invoice, thu tiền và liên kết receipt: [booking.py](../addons/homestay_account/models/booking.py), [account_move.py](../addons/homestay_account/models/account_move.py).
