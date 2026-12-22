# Đặt phòng trực tuyến

Cài module `homestay_website_booking` trên Odoo 18. Truy cập `/dat-phong` để tìm phòng và gửi yêu cầu. Thời gian nhập theo múi giờ Việt Nam. Lễ tân liên hệ khách để hướng dẫn chuyển khoản sau khi xác nhận phòng phù hợp.

Khách chọn khoảng thời gian, loại giá và phòng, sau đó nhập tên và số điện thoại. Website loại các phòng bảo trì và các phòng trùng lịch với phiếu đã xác nhận hoặc đang lưu trú. Tiền cọc đề nghị là 30% tiền phòng dự kiến; quy tắc tính tiền kế thừa module quản lý nhà nghỉ. Tên khách và số điện thoại là bắt buộc.

Yêu cầu tạo ra phiếu **Nháp** và giao hoạt động cho lễ tân nếu công ty có tài khoản phù hợp. Phiếu nháp chưa giữ phòng. Sau khi nhận tiền và kiểm tra giao dịch, lễ tân vào **Quản Lý Nhà Nghỉ → Vận hành → Phiếu thuê**, chọn **Ghi nhận thu / hoàn cọc**, thêm khoản **Tiền cọc** rồi **Xác nhận** để giữ phòng. Nếu phòng đã có lượt thuê khác, lễ tân liên hệ khách đổi phòng hoặc bàn giao quản lý để ghi nhận hoàn cọc. Xác minh chuyển khoản thực hiện thủ công.

Chạy kiểm thử Odoo với `--test-enable --test-tags /homestay_website_booking --stop-after-init` trên cơ sở dữ liệu kiểm thử. Cập nhật/cài module bằng `-i homestay_website_booking` hoặc nâng cấp bằng `-u homestay_website_booking` rồi khởi động lại Odoo.
