# Quản Lý Nhà Nghỉ

Module MVP cho nhà nghỉ truyền thống, tập trung vào thao tác trực tiếp tại quầy lễ tân.

## Phạm vi

- Quản lý phòng sẵn sàng, đã đặt, đang có khách, đang dọn và bảo trì.
- Lập phiếu thuê trực tiếp theo giờ, qua đêm hoặc theo ngày.
- Lưu thời gian dự kiến và thời gian nhận/trả thực tế.
- Kiểm tra trùng lịch ở tầng ORM, bỏ qua phiếu `draft` và `cancelled`.
- Ghi nhận dịch vụ/phụ thu và từng khoản thanh toán, gồm tiền cọc.
- Workflow `draft → confirmed → checkin → checkout → done`, có thể hủy ở `draft` hoặc `confirmed`.
- Trả phòng tạo một công việc dọn có người phụ trách. Buồng phòng xác nhận đã dọn; khiếu nại chặn phòng phải được đóng trước khi nhận khách mới.
- Phiếu khiếu nại gắn với khách, lượt thuê và phòng. Lễ tân phân công, người được giao cập nhật kết quả, lễ tân xác nhận với khách và đóng phiếu.

## Giả định MVP

- Thuê theo giờ làm tròn lên từng giờ bắt đầu.
- Thuê qua đêm tính theo mỗi 24 giờ bắt đầu, tối thiểu một đêm; chưa có khung giờ riêng cho cuối tuần/ngày lễ.
- Giá giờ tính theo thời gian thực tế. Trả trễ khi thuê qua đêm hoặc theo ngày có 15 phút ân hạn; sau mốc đó phí được tính theo giờ, nếu phòng có đơn giá giờ. Tiền cọc tùy theo từng phiếu.
- Tiền cọc nằm trong tổng đã thu. Quản lý có thể ghi nhận hoàn toàn bộ một khoản cọc trước khi nhận phòng. Hệ thống giữ biên nhận gốc và bản ghi hoàn. Việc chuyển trả tiền thực tế do nhân viên thực hiện.
- Thay đổi `planned_checkout_datetime` khi đang `checkin` là cơ chế gia hạn tối giản; chỉ được tăng thời gian và vẫn chạy kiểm tra trùng lịch.
- Cài `homestay_account` để lập hóa đơn từ phiếu thuê. Lễ tân ghi nhận khoản thu, kế toán ghi sổ hóa đơn và đối soát khoản đã thu trước khi phiếu được hoàn tất. Cài `homestay_inventory_ops` để mở yêu cầu xuất vật tư từ phiếu thuê, công việc dọn hoặc khiếu nại. Thủ kho xác nhận xuất bằng phiếu kho Odoo.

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

### Kiểm tra luồng trước khi quay

- **Bán phòng.** Lễ tân xác nhận phiếu, ghi cọc, nhận/trả phòng. Kế toán chọn sản phẩm lập hóa đơn, tạo và ghi sổ hóa đơn, đối soát cọc, ghi nhận và đối soát lần thu cuối. Xác nhận dư nợ bằng 0, hoàn thành công việc dọn rồi hoàn tất phiếu thuê.
- **Mua vật tư.** Từ yêu cầu mua đã duyệt, tạo yêu cầu báo giá, xác nhận đơn mua, xác nhận nhập kho, tạo và ghi sổ hóa đơn nhà cung cấp rồi ghi thanh toán. Kiểm tồn tại đúng vị trí và kiểm công nợ nhà cung cấp. Tài khoản lập hóa đơn cần địa chỉ email để Odoo ghi lịch sử chứng từ.
- **Khiếu nại.** Từ phiếu thuê mở **Khiếu nại của lượt thuê**, giao người xử lý. Nếu cần vật tư, người xử lý mở **Yêu cầu vật tư**, thủ kho xác nhận xuất. Sau khi có kết quả, lễ tân xác nhận với khách và đóng phiếu.
