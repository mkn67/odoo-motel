# Đặt phòng trực tuyến

Cài module `homestay_website_booking` cùng module `website` trên Odoo 18. Trong **Cài đặt → Đặt phòng trực tuyến**, quản trị viên nhập tên ngân hàng, số tài khoản và chủ tài khoản. Khi chưa cấu hình, website sẽ từ chối tạo yêu cầu. Truy cập `/dat-phong` để tìm phòng và gửi yêu cầu. Thời gian nhập theo múi giờ Việt Nam.

Khách chọn khoảng thời gian, loại giá và phòng, sau đó nhập tên và số điện thoại. Website loại các phòng bảo trì và các phòng trùng lịch với phiếu đã xác nhận hoặc đang lưu trú. Tiền cọc đề nghị là 30% tiền phòng dự kiến; quy tắc tính tiền kế thừa module quản lý nhà nghỉ. Tên khách và số điện thoại là bắt buộc.

Yêu cầu tạo ra phiếu **Nháp**, không giữ phòng và không tự ghi nhận thanh toán. Khách nên liên hệ lễ tân để kiểm tra phòng trước khi chuyển khoản, dùng mã phiếu làm nội dung chuyển khoản. Sau khi đối soát, lễ tân vào **Quản Lý Nhà Nghỉ → Vận hành → Phiếu thuê**, mở phiếu, thêm khoản thu loại **Tiền cọc** trong tab **Thanh toán**, sau đó bấm **Xác nhận**. Khi xác nhận, hệ thống kiểm tra trùng lịch lại; nếu phòng đã hết, lễ tân cần xử lý với khách, kể cả hoàn tiền nếu đã chuyển. Không có tự động xác minh chuyển khoản, thông báo email hay hoàn tiền.

Chạy kiểm thử Odoo với `--test-enable --test-tags /homestay_website_booking --stop-after-init` trên cơ sở dữ liệu kiểm thử. Cập nhật/cài module bằng `-i homestay_website_booking` hoặc nâng cấp bằng `-u homestay_website_booking` rồi khởi động lại Odoo.
