# Đối chiếu BPMN với Odoo trước và sau nâng cấp

Nguồn nghiệp vụ là chín trang của `BPMN tổng hợp.drawio.xml`. Báo cáo IS336, nhất là phần về nhà nghỉ, kho, phân quyền và nền tảng Odoo, dùng để kiểm tra phạm vi. Mốc so sánh là commit `b416a74`. Trong bảng, ID là mã ô Draw.io. Những ô cùng thể hiện một nghiệp vụ, gồm nhãn điều kiện, chứng từ hoặc đầu nối, được đối chiếu trên cùng dòng.

Cột **Trước khi sửa** phân biệt đã triển khai nhưng chưa xác minh riêng (**Có**), triển khai một phần, triển khai khác BPMN và còn thiếu. Các điểm sơ đồ cần diễn giải nằm dưới bảng. Kết quả đã xác minh bằng ca chạy thực tế nằm ở mục E của [báo cáo nâng cấp](Bao-cao-nang-cap-BPMN-Pentabug-IS336.md).

| Trang · ID ô | Hoạt động hoặc cổng quyết định | Vai trò | Trước khi sửa | Bằng chứng trong code cũ | Khoảng cách | Thay đổi |
| --- | --- | --- | --- | --- | --- | --- |
| Mua hàng B1 · 14, 4, 5 | Phát sinh nhu cầu, lập PR với mặt hàng, số lượng, lý do và ngày cần | Nhân viên | Một phần | `purchase_request.py`, PR và dòng hàng | Thiếu kiểm tra thông tin bắt buộc khi gửi | Yêu cầu lý do và ngày cần khi gửi |
| Mua hàng B1 · 17 | Ghi nhận chờ thủ kho | Hệ thống | Có | `action_submit_warehouse` | Thiếu lịch sử trạng thái | Theo dõi trong Chatter |
| Mua hàng B1 · 19, 20 | Xem tồn, thông tin hàng và định mức. Phiếu có hợp lệ? | Thủ kho | Một phần | `qty_available`, `action_warehouse_confirm` | Thiếu giới hạn duyệt và đường trả sửa | Định mức theo dòng, xác nhận hoặc trả lại với nhận xét |
| Mua hàng B1 · 15, 22 | Sửa và gửi lại phiếu ban đầu | Nhân viên, thủ kho | Thiếu | Chỉ có nháp, từ chối hoặc hủy | Từ chối không mở vòng sửa | Trạng thái chỉnh sửa, giữ mã và lịch sử phiếu |
| Mua hàng B1 · 21, 13, 8, 11, 12 | Xem nhu cầu và dự toán, duyệt rồi chuyển B2 | Quản lý, hệ thống | Một phần | `estimated_total`, `action_approve` | Chưa có người và giờ duyệt | Ghi người, giờ và số lượng duyệt |
| Mua hàng B1 · 18, 23, 16 | Báo từ chối, kết thúc | Quản lý, hệ thống | Một phần | `action_reject` | Thủ kho có thể từ chối thay quản lý | Quản lý quyết định, lý do được gửi cho người lập |
| Mua hàng B2 · 14, 15, 16 | PR duyệt sang RFQ theo nhà cung cấp | Quản lý | Có, chưa đủ chốt | `action_create_po` | Gán PR trực tiếp có thể bỏ qua nút | Gán từ yêu cầu được duyệt, khoá nguồn, chặn lập lặp |
| Mua hàng B2 · 4, 5, 9, 38, 40 | Xác nhận PO, liên hệ bên bán và chờ giao | Quản lý, hệ thống, NCC | Một phần | Purchase chuẩn | Thiếu hồ sơ liên hệ rõ ràng | Ghi nội dung và thời điểm liên hệ thủ công trên PO |
| Mua hàng B2 · 11, 12, 17, 18 | Đối chiếu số giao, chất lượng, đủ và đạt? | Thủ kho | Thiếu | Dùng Receipt chuẩn trực tiếp | Có thể Validate trước biên bản | Biên bản gắn PO, số phiếu giao và từng dòng |
| Mua hàng B2 · 21, 22 | Lập biên bản chênh lệch, giao bổ sung hoặc trả | Thủ kho, NCC | Một phần | Backorder và Return chuẩn | Thiếu số không đạt và quyết định xử lý | Lưu số giao, số đạt và giải trình. Return chuẩn cho hàng đã vào kho |
| Mua hàng B2 · 19, 8, 20, 7 | Nhập số đạt và chuyển hồ sơ sang kế toán | Thủ kho, hệ thống, kế toán | Một phần | `purchase_order_ids.picking_ids` | Thiếu kiểm hàng và quyền tra chứng từ | Kế toán mở phiếu nhập và biên bản từ hóa đơn |
| Mua hàng B3 · 15, 21, 38, 39, 13 | Nhận hồ sơ và hóa đơn NCC, tạo Vendor Bill | Kế toán, NCC | Một phần | Purchase/Accounting chuẩn | Chưa có chốt nghiệp vụ riêng cho hóa đơn liên kết | Nhận diện hóa đơn theo dòng PO dùng quy trình |
| Mua hàng B3 · 14, 16 | Đối chiếu PO, nhập thực tế, hóa đơn và quyết định khớp | Kế toán | Thiếu | Hóa đơn và thanh toán chuẩn | Chưa bắt buộc xác thực ba chứng từ | Kiểm số lượng đã nhận, giá, chiết khấu, thuế, công ty, NCC và tiền tệ |
| Mua hàng B3 · 17, 23 | Báo lệch, nhận hóa đơn sửa và đối chiếu lại | Kế toán, NCC | Thiếu | Không có trạng thái sai lệch | Không lưu vòng điều chỉnh | Lưu sai lệch, phản hồi và lịch sử đối chiếu lại |
| Mua hàng B3 · 18, 19, 6, 11 | Lập đề nghị chi và kiểm tra đủ điều kiện | Kế toán, hệ thống | Thiếu | `account.payment.register` | Có thể ghi thanh toán khi chưa duyệt | Hồ sơ đề nghị chi trên hóa đơn, kiểm điều kiện trước wizard |
| Mua hàng B3 · 4, 20, 7, 8, 9 | Quản lý duyệt, kế toán chi, lưu hồ sơ và kết thúc | Quản lý, kế toán, hệ thống | Thiếu phê duyệt | Thanh toán Odoo chuẩn | Chưa tách hai vai trò | Phê duyệt từ người khác kế toán lập, thanh toán và đối soát bằng Odoo |
| Nhập kho · 14, 15, 24, 4 | PO xác nhận tạo Receipt, NCC giao, thủ kho mở phiếu | Hệ thống, NCC, thủ kho | Có | `purchase_stock` tạo WH/IN | Thiếu dữ liệu phiếu giao | Bổ sung số và ngày giao |
| Nhập kho · 5, 6, 7, 8, 9, 30 | Kiểm hàng, có số đạt thì nhập và Validate | Thủ kho | Một phần | `stock.picking.button_validate` | Số Done chưa ràng buộc với biên bản | Chỉ Validate đúng số đạt và chi tiết đã ghi |
| Nhập kho · 32, 10, 11 | Không có hàng đạt, lưu lý do, chờ giao lại | Thủ kho, NCC | Thiếu | Không có kết quả nghiệm thu | Không phân biệt chưa nhận và hàng bị từ chối | Lưu kết quả, giữ phiếu mở, không tăng tồn |
| Nhập kho · 16, 17, 37, 39, 12, 19, 18 | Còn hàng? Tạo Backorder nếu còn và cập nhật tồn | Hệ thống, thủ kho | Một phần | Wizard backorder chuẩn | Có lựa chọn bỏ phần còn thiếu | Bắt giữ Backorder theo PO, kiểm riêng khi nhận lần sau |
| Nhập kho · 21, 22 | Kế toán tra PO và Receipt | Kế toán | Một phần | Chứng từ chuẩn | Thiếu truy cập hồ sơ kiểm hàng | Màn hình tra cứu phiếu nhập từ hóa đơn |
| Xuất kho · 7, 8, 9, 10, 11, 6 | Lập hoặc sửa yêu cầu, ghi chờ kiểm tra | Lễ tân, hệ thống | Không khớp | `stock_request.action_submit` nhảy sang đủ/thiếu | Bỏ qua hàng chờ thủ kho | Thêm chờ kiểm tra, áp dụng cả yêu cầu từ phòng |
| Xuất kho · 12, 13, 14, 15, 37, 40 | Kiểm hợp lệ, định mức, trả sửa khi sai | Thủ kho | Một phần | `_validate_quotas` lúc gửi | Chưa có vòng sửa | Thủ kho kiểm, trả lại cùng mã và lý do |
| Xuất kho · 16, 17, 18, 43, 45 | Kiểm tồn khả dụng tại WH/Stock, kho đủ? | Thủ kho, hệ thống | Một phần | `free_qty`, `_refresh_availability_and_state` | Chưa có vai trò và cổng xử lý rõ | Kiểm tồn khả dụng rồi mới đặt trước |
| Xuất kho · 19, 47, 4, 50, 20, 21 | Chuyển luồng thiếu hàng và quay về/đóng | Lễ tân, thủ kho | Không khớp | `action_issue_partial`, `action_wait_purchase` | Thủ kho chọn phương án, A có thể chuyển sang B | Người yêu cầu chọn. A và B là các nhánh riêng |
| Xuất kho · 22, 23, 24, 25 | Tạo WH/OUT hoặc WH/INT, soạn và bàn giao | Thủ kho | Một phần | `_create_picking` | Ưu tiên WH/INT, thiếu soạn hàng | Chọn loại theo vị trí đích, xác nhận chi tiết đã soạn |
| Xuất kho · 26, 27 | Người nhận kiểm thực nhận, thủ kho ghi và Validate | Người yêu cầu, thủ kho | Thiếu xác nhận | Picking chuẩn | Có thể xuất trước khi nhận | Chỉ Validate số đã được xác nhận, đổi số phải xác nhận lại |
| Xuất kho · 28, 29, 30 | Ghi Stock Move và hoàn tất | Hệ thống | Một phần | `_refresh_after_transfer` | Cần tách xuất đủ và một phần | Trạng thái theo số thực xuất trên phiếu đã xong |
| Thiếu hàng · 8, 9, 10, 11, 12, 13 | Báo thiếu, đề xuất, người yêu cầu chọn A/B/C | Thủ kho, lễ tân | Không khớp | Quyền lựa chọn thuộc kho | Không xác nhận lựa chọn bởi người yêu cầu | Thông báo và nhận lựa chọn từ chính người lập yêu cầu |
| Thiếu hàng · 5, 14, 15, 16 | A, duyệt vừa tồn rồi trở lại bước 10 | Lễ tân, thủ kho | Một phần | `action_issue_partial` | Có thể chuyển thẳng sang PR mua bù | Khóa nhánh A, hoàn tất theo lượng xác nhận thực xuất |
| Thiếu hàng · 31, 7, 19, 20, 21, 22 | B, chờ nhận rồi quay lại bước 7 | Lễ tân, hệ thống, thủ kho | Một phần | Tạo PR liên kết ngay từ thao tác kho | Chưa quyết định từ lễ tân, chưa kiểm lại sau Receipt | Gắn PR cho nhánh B, tránh mua trùng, kiểm tồn sau Receipt liên quan |
| Thiếu hàng · 27, 17, 18 | C, hủy và dừng | Lễ tân, hệ thống | Một phần | `action_cancel` | Người kho có thể chọn thay, chưa giải phóng phiếu mở | Ghi lý do, giải phóng đặt trước khi chưa bàn giao |
| Kiểm kho GĐ1 · 4, 5, 6 | Đến kỳ, lập và thông báo kế hoạch | Quản lý | Thiếu | Không có model phiên | Không có phân công hoặc kế hoạch | Phiên, kho, vị trí, ngày giờ và hai người đếm |
| Kiểm kho GĐ1 · 9, 17, 18 | Chốt giờ, lưu tồn và xem phạm vi Physical Inventory | Thủ kho, hệ thống | Thiếu | Physical Inventory chuẩn dùng trực tiếp | Không có tồn chốt | Lưu thời điểm, tồn từng mặt hàng và đường dẫn tồn chuẩn |
| Kiểm kho GĐ1 · 10, 11, 12 | Tách bảng, đếm độc lập | Hai người đếm | Thiếu | Một số đếm trực tiếp vào quant | Không kiểm được độc lập | Bảng riêng, hai người khác nhau, record rule giữ kín |
| Kiểm kho GĐ1 · 13, 14, 15 | Hợp kết quả, khớp hay đếm lại? | Hệ thống, thủ kho | Thiếu | Không có | Không có lịch sử đếm lại | Mở lượt mới cho đúng dòng lệch, giữ kết quả cũ |
| Kiểm kho GĐ2 · 9, 10, 11, 20, 21, 22, 23 | Ghi Counted Quantity, tính Difference, nhánh không lệch | Thủ kho, hệ thống | Một phần | Công thức trên quant chuẩn | Có thể Apply trực tiếp | Lưu số đếm và chênh lệch tại giờ chốt trong phiên, đóng phiên nếu không lệch |
| Kiểm kho GĐ2 · 12, 13, 14 | Giải trình và lập báo cáo | Thủ kho | Thiếu | Không có hồ sơ | Thiếu dòng giải trình | Bắt buộc giải trình từng dòng lệch và lưu biến động |
| Kiểm kho GĐ2 · 4, 5, 6, 15, 16, 17 | Duyệt hoặc bác bỏ, theo dõi kỳ sau | Quản lý, thủ kho | Thiếu | Apply chuẩn trực tiếp | Chưa có chốt vai trò | Ghi quyết định, lý do bác và ngày kế tiếp |
| Kiểm kho GĐ3 · 6, 7, 9 | Rà chuyển động từ giờ chốt, kiểm tồn trước Apply | Thủ kho, hệ thống | Một phần | Wizard điều chỉnh hết hạn chuẩn | Chưa gắn với phiên, chưa có duyệt lại | Lưu Stock Move Line từ giờ chốt, phát hiện biến động sau báo cáo và trả duyệt lại |
| Kiểm kho GĐ3 · 4, 10, 11 | Quản lý Apply trong phạm vi, tạo lịch sử | Quản lý, hệ thống | Không khớp | Thủ kho có thể Apply | Thiếu chốt ở lớp kho chuẩn | Chặn Apply riêng trong phạm vi đang mở. Khi duyệt, gọi điều chỉnh Odoo gắn mã phiên |
| Kiểm kho GĐ3 · 12, 13, 14, 15, 16 | Hợp các nhánh, lưu hồ sơ, đặt kỳ sau, kết thúc | Hệ thống, quản lý | Thiếu | Không có phiên và hồ sơ | Không truy được cả hai nhánh | Lưu phiên hoàn tất hoặc không điều chỉnh, số liệu, chứng từ và thời điểm |

## Cách đọc các đường nối thiếu hoặc mâu thuẫn

- B2 có đường trực tiếp từ lưu hoặc gửi PO (9) tới nhập (19). Cổng kiểm hàng (17) và quyết định trong trang Nhập kho chi phối việc xác thực. Phần đạt được nhập, phần còn thiếu tiếp tục từ PO qua Backorder.
- B3 ghi “Phiếu chi” trước khi quản lý xem chứng từ. Hệ thống lưu **đề nghị chi** trên Vendor Bill ở bước đó. Odoo mới lập chứng từ thanh toán sau phê duyệt. Nhánh không đủ điều kiện hoặc bị bác giữ lịch sử và cho kế toán xử lý lại.
- Xuất kho đặt xác nhận người nhận trước khi nhập Done Qty. Phiếu Odoo dùng số lượng soạn làm số đề nghị bàn giao. Người nhận xác nhận số đó, sau đó Validate dùng chính số đã được xác nhận.
- Ở nhánh thiếu hàng, bố cục chưa nối đầy đủ các sự kiện ra. Nhánh A đi tiếp sang soạn và bàn giao. Nhánh B quay lại kiểm tồn sau nhập. Nhánh C đóng yêu cầu.
- GĐ2 ghi Counted Quantity trước Apply. Số đếm thống nhất được lưu trong hồ sơ phiên để giữ độc lập và ngăn Apply sớm. Trường kiểm kê chuẩn của Odoo chỉ được ghi trong giao dịch áp dụng đã duyệt. Chênh lệch dùng số tại giờ chốt. Nhập hoặc xuất sau giờ chốt được giữ trong tồn mới.
