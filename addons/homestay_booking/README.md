# Quản Lý Nhà Nghỉ

Module MVP cho nhà nghỉ truyền thống, tập trung vào thao tác trực tiếp tại quầy lễ tân.

## Phạm vi

- Quản lý phòng và trạng thái `available`, `occupied`, `cleaning`, `maintenance`.
- Lập phiếu thuê trực tiếp, thuê theo giờ hoặc qua đêm.
- Lưu thời gian dự kiến và thời gian nhận/trả thực tế.
- Kiểm tra trùng lịch ở tầng ORM, bỏ qua phiếu `draft` và `cancelled`.
- Ghi nhận dịch vụ/phụ thu và từng khoản thanh toán, gồm tiền cọc.
- Workflow `draft → confirmed → checkin → checkout → done`, có thể hủy ở `draft` hoặc `confirmed`.
- Housekeeping xác nhận phòng đã dọn trước khi phiếu được hoàn tất.

## Giả định MVP

- Thuê theo giờ làm tròn lên từng giờ bắt đầu.
- Thuê qua đêm tính theo mỗi 24 giờ bắt đầu, tối thiểu một đêm; chưa có khung giờ riêng cho cuối tuần/ngày lễ.
- Thời gian thực tế được tính vào tiền phòng; không tự cộng thêm phí phạt trả muộn. Không bắt buộc tiền cọc.
- Mọi khoản trong `homestay.payment` đều là khoản tiền đã nhận; loại `deposit` được tổng hợp riêng nhưng vẫn được tính trong `amount_paid`.
- Thay đổi `planned_checkout_datetime` khi đang `checkin` là cơ chế gia hạn tối giản; chỉ được tăng thời gian và vẫn chạy kiểm tra trùng lịch.
- Chưa tạo hóa đơn, bút toán kế toán, tồn kho minibar hoặc thanh toán online.

## Kiểm tra và cập nhật

### Chạy bằng Docker/Podman Compose

Từ thư mục gốc dự án:

```bash
docker compose up -d --build
```

Mở `http://localhost:8069`. Cấu hình Compose hiện dùng database `neondb`; việc cài và nâng cấp module cần chạy riêng.

Xem log:

```bash
docker compose logs -f web
```

Dừng hệ thống:

```bash
docker compose down
```

Nếu dùng Podman Compose trên Fedora, volume addons đã có nhãn SELinux `:Z` để Odoo đọc được.
Thay `docker compose` bằng `podman-compose`.

Kiểm tra tĩnh từ thư mục gốc dự án:

```bash
python3 -m compileall -q addons/homestay_booking
```

Khi Odoo và PostgreSQL đang chạy, cập nhật module bằng lệnh Odoo phù hợp với container hiện có, ví dụ:

```bash
odoo -d <ten_database> -u homestay_booking --stop-after-init
```

Restart container không thay thế cho việc upgrade module. Module test nằm trong `tests/test_booking.py` và cần được chạy bởi Odoo test runner.
