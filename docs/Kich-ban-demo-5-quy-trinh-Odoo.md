# KỊCH BẢN DEMO LIVE 5 QUY TRÌNH ERP — NHÀ NGHỈ HOA PHƯỢNG (PENTABUG)

> **Hướng dẫn sử dụng:** Tài liệu được biên soạn theo **đúng tên menu, nút bấm, tab, trường dữ liệu, trạng thái và câu báo lỗi thực tế** trên mã nguồn Odoo 18 của hệ thống Nhà nghỉ Hoa Phượng. Định dạng bảng chuẩn để **copy trực tiếp vào Microsoft Word / Google Docs** phát cho từng thành viên tập và demo live.

---

## MỤC LỤC NHANH

1. Thông tin môi trường, tài khoản & checklist 5 phút trước giờ demo
2. Phân công 5 thành viên, thời lượng & sơ đồ bàn giao màn hình
3. Kịch bản thao tác từng cú click:
   - **Quy trình 1 — Bán hàng** (Website OTA → Lễ tân → Buồng phòng 4 mục checklist → Ngoại lệ QT-04 & QT-05)
   - **Phần 1B (Mở rộng / Điểm cộng) — Bảo trì, Khiếu nại (QT-06, Automation D & E) & Báo cáo KPI**
   - **Quy trình 2 — Mua hàng** (PR → Trả sửa giữ nguyên mã → Duyệt → RFQ/PO → Liên hệ NCC & Từ chối)
   - **Quy trình 3 — Nhập kho** (Chặn xác thực sớm → Lô lỗi 0 đạt → Nhận 1 phần & Backorder → Nhận đủ)
   - **Quy trình 4 — Xuất kho** (Chặn vượt định mức → Bàn giao 2 chiều → Đủ 3 nhánh thiếu hàng)
   - **Quy trình 5 — Kế toán** (5A: Phải thu AR & đối soát cọc + 5B: Phải trả AP 3-way matching & duyệt chi)
4. Checklist sau diễn tập, xử lý sự cố tức thời & bảng Q&A phản biện

---

## 1. THÔNG TIN MÔI TRƯỜNG & CHUẨN BỊ TRƯỚC GIỜ DEMO

### 1.1. Địa chỉ truy cập (dùng `http://`, không dùng `https://`)

| Hạng mục | Đường dẫn chính xác | Ghi chú |
| :--- | :--- | :--- |
| **Trang chủ Website khách hàng (Tiếng Việt)** | `http://70.153.136.111:8069/vi` | Giao diện OTA, Hero & danh mục phòng |
| **Trang tìm & lọc phòng trực tuyến** | `http://70.153.136.111:8069/vi/dat-phong` | Bộ lọc loại phòng, sức chứa, sắp xếp |
| **Trang đăng ký tài khoản khách hàng** | `http://70.153.136.111:8069/web/signup` | Có ô nhập Họ tên, Email, SĐT, Mật khẩu |
| **Trang quản lý đặt phòng của khách** | `http://70.153.136.111:8069/dat-phong/cua-toi` | Xem lịch sử & KPI đặt phòng cá nhân |
| **Trang đăng nhập nội bộ (Backend ERP)** | `http://70.153.136.111:8069/web/login` | Công ty thao tác: **`Pentabug`** (`VND`) |

### 1.2. Mở sẵn 5 cửa sổ / Profile trình duyệt theo vai trò

> **Mẹo demo mượt:** Dùng 5 Profile Chrome/Edge riêng (hoặc 1 cửa sổ thường + các cửa sổ ẩn danh khác trình duyệt) để chuyển vai trò ngay lập tức, không mất thời gian đăng xuất/đăng nhập lại.

| Cửa sổ | Vai trò demo | Tài khoản đăng nhập | Phân hệ chính nhìn thấy |
| :---: | :--- | :--- | :--- |
| **Cửa sổ 1** | **Khách hàng** | Khách tự đăng ký tại `/web/signup` | Website đặt phòng `/vi` & `/dat-phong/cua-toi` |
| **Cửa sổ 2** | **Lễ tân** | `demo.letan@hoaphuong.invalid` | `Quản Lý Nhà Nghỉ → Vận hành` (Phòng, Phiếu thuê), Khiếu nại, Bảo trì |
| **Cửa sổ 3** | **Buồng phòng** | `demo.buongphong@hoaphuong.invalid` | `Quản lý phòng`, `Buồng phòng`, `Công việc dọn phòng`, `Đề xuất Kho & Mua hàng` |
| **Cửa sổ 4** | **Thủ kho** | `demo.thukho@hoaphuong.invalid` | `Đề xuất Kho & Mua hàng`, `Tồn kho` (`Nhập hàng`, `Điều chuyển nội bộ`) |
| **Cửa sổ 5** | **Quản lý** | `demo.quanly@hoaphuong.invalid` | Toàn quyền `Quản Lý Nhà Nghỉ`, duyệt PR, duyệt chi AP, `Báo cáo & KPI` |
| **Cửa sổ 6** *(hoặc đổi phiên với Cửa sổ 5)* | **Kế toán** | `demo.ketoan@hoaphuong.invalid` | `Kế toán nhà nghỉ → Phiếu thuê và hóa đơn`, `Kế toán → Nhà cung cấp → Hóa đơn` |
| *(Tùy chọn 1B)* | **Kỹ thuật nhà nghỉ** | `demo.kythuat@hoaphuong.invalid` | `Bảo trì & Sửa chữa` (chỉ xử lý phiếu sửa chữa, không thấy dữ liệu khách) |

> **Lưu ý bảo mật:** Không ghi mật khẩu thật vào file Word gửi công khai hoặc slide nộp bài. Thành viên lấy mật khẩu từ nhóm trưởng trước giờ demo.

### 1.3. Checklist 5 phút trước giờ trình bày

1. **Chạy kiểm tra tự động toàn bộ 5 quy trình** (máy nhóm trưởng, tại thư mục gốc dự án):
   ```bash
   ./scripts/run_5_processes.sh all
   ```
   Xác nhận màn hình kết thúc bằng **`Đạt: 5/5`** (chế độ rollback tự động, không tạo dữ liệu rác trên database thật).
2. **Tải cứng (`Ctrl + Shift + R`)** một lần trên tất cả máy trình chiếu để xóa cache cũ và nạp đủ CSS/12 ảnh phòng mới.
3. **Kiểm tra trạng thái phòng trước khi demo Quy trình 1:** Vào **`Quản Lý Nhà Nghỉ → Vận hành → Quản lý phòng`**, xác nhận có ít nhất 1 phòng **`Sẵn sàng`** (ví dụ **`Phòng 102`** hoặc **`Phòng 201`**) để đặt phòng live.
4. **Kiểm tra dữ liệu nền Quy trình 2–5:** Xác nhận sản phẩm mẫu (ví dụ **`Nước suối 500ml`**), nhà cung cấp và vị trí **`Minibar`** (đích xuất kho nội bộ) đã sẵn sàng trong công ty **`Pentabug`**.
5. **Thống nhất quy ước mã phiếu:** Khi tạo mới ở Quy trình 1–5, **ghi lại mã phiếu vừa sinh** (`TH26-...`, `YCMH26-...`, `P00...`, `HP3/IN/...`, `YCXK26-...`, `WH/INT/...`, `INV/2026/...`) ra giấy nháp hoặc bảng phụ để thành viên sau mở đúng chứng từ liên thông.

---

## 2. PHÂN CÔNG 5 THÀNH VIÊN & THỜI LƯỢNG (~27 PHÚT)

| STT | Quy trình | Người thuyết trình | Thời lượng | Chuyển giao chứng từ cho quy trình sau |
| :---: | :--- | :--- | :---: | :--- |
| **1** | **Bán hàng** *(+ Phần 1B mở rộng nếu giảng viên hỏi)* | Thành viên 1 | ~6 phút *(+3p)* | Giao **mã Phiếu thuê `TH26-xxxxx`** (đang `Đã trả phòng`, cọc `300.000 ₫`, tổng `400.000 ₫`) cho **Thành viên 5 (Kế toán AR)**. |
| **2** | **Mua hàng** | Thành viên 2 | ~5 phút | Giao **mã Đơn mua hàng `PO`** & **phiếu nhập `IN`** (`10` chai × `5.000 ₫`) cho **Thành viên 3 (Nhập kho)**. |
| **3** | **Nhập kho** | Thành viên 3 | ~5 phút | Giao **PO đã nhập đủ `10/10`** (kèm 2 đợt biên bản kiểm hàng & Backorder) cho **Thành viên 5 (Kế toán AP)** và tăng tồn để **Thành viên 4** demo. |
| **4** | **Xuất kho** | Thành viên 4 | ~6 phút | Minh họa **YCXK** đủ hàng, ký nhận 2 chiều & 3 nhánh thiếu hàng (tạo **PR mua bù** nối ngược về Quy trình 2). |
| **5** | **Kế toán** (AR + AP) | Thành viên 5 | ~5 phút | Khép kín 2 đầu tiền tệ: thu đủ từ `TH26-xxxxx` và duyệt chi/thanh toán hóa đơn NCC về dư nợ `0 ₫`. |

### Quy tắc bàn giao màn hình khi demo
- **Chuyển vai trò = Chuyển cửa sổ đã đăng nhập sẵn**, đồng thời nói rõ: *"Em chuyển sang cửa sổ **[Vai trò]**, trên thanh địa chỉ chỉ thấy đúng menu của vai trò này."*
- Khi demo **nút bị chặn / báo lỗi**, **giữ hộp thoại lỗi trên màn hình 2–3 giây** để giảng viên kịp đọc mã quy tắc (`QT-04`, `QT-05`, `QT-06`) và thông báo tiếng Việt.

---

## 3. KỊCH BẢN THAO TÁC CHI TIẾT TỪNG QUY TRÌNH

---

### QUY TRÌNH 1 — BÁN HÀNG (WEBSITE OTA → ĐẶT PHÒNG → CHECK-IN → CHECK-OUT → DỌN PHÒNG)

**Mục tiêu trình bày:**
- Khách hàng tự đăng ký tài khoản, xem ảnh riêng từng phòng, đặt phòng trực tuyến chuẩn OTA (Booking.com / Traveloka).
- Lễ tân tiếp nhận, ghi nhận cọc, thêm dịch vụ phụ thu, thực thi **QT-04** (bắt buộc CCCD khi nhận phòng) và **QT-05** (bắt buộc lý do khi hủy).
- Khi trả phòng, hệ thống tự đẩy phòng sang `Đang dọn` và tự sinh **Công việc dọn phòng** cho Buồng phòng tích đủ 4 mục vệ sinh trước khi mở lại `Sẵn sàng`.

**Thanh trạng thái `Phiếu thuê`:** `Nháp` → `Đã xác nhận` → `Đã nhận phòng` → `Đã trả phòng` → `Hoàn tất` *(nhánh hủy: `Đã hủy`)*.

**Bảng thao tác từng cú click:**

| Bước | Vai trò (Cửa sổ) | Đường dẫn menu & Thao tác chính xác (Tab → Trường → Nút) | Dữ liệu mẫu | Kết quả hiển thị & Trạng thái |
| :---: | :--- | :--- | :--- | :--- |
| **1.1** | Khách hàng *(Cửa sổ 1)* | Mở `http://70.153.136.111:8069/vi` → cuộn xem Hero, thanh tìm kiếm nhanh (**`Qua đêm hôm nay`**, **`Thuê 2 giờ tới`**, **`Cuối tuần (2 ngày)`**) → bấm **`Đặt phòng`** (`/vi/dat-phong`) → lọc thử theo **Loại phòng** / **Sức chứa** → ở thẻ **`Phòng 102`** bấm **`Xem chi tiết & Đặt phòng`**. | Chọn phòng đang `Sẵn sàng` (vd **`Phòng 102`**) | Mở trang `/vi/dat-phong/phong/<id>` với **gallery ảnh riêng của phòng**, bảng giá 3 mức (Theo giờ / Qua đêm / Theo ngày) và lịch giữ chỗ hiện có. |
| **1.2** | Khách hàng *(Cửa sổ 1)* | Nếu chưa đăng nhập: bấm liên kết đăng ký (`/web/signup`), điền Họ tên, Email, **Số điện thoại**, Mật khẩu → hoàn tất đăng ký. Quay lại trang chi tiết **`Phòng 102`** → bấm chọn nhanh **`Qua đêm hôm nay`** → ở ô phương thức thanh toán chọn **`Đặt cọc 30%`** → bấm **`Xác nhận gửi yêu cầu đặt phòng`**. | Tên: `Nguyễn Minh Demo`<br>SĐT: `0912345678` | Chuyển sang trang xác nhận đặt phòng, hiện mã phiếu **`TH26-xxxxx`** và nút **`Sao chép mã`**. Bấm **`Đặt phòng của tôi`** trên thanh menu để chỉ danh sách lịch sử & KPI cá nhân. |
| **1.3** | Lễ tân *(Cửa sổ 2)* | Vào **`Quản Lý Nhà Nghỉ → Vận hành → Phiếu thuê`** → mở phiếu **`TH26-xxxxx`** vừa tạo → kiểm tra **Khách lưu trú**, **Phòng thuê**, **Thời gian thuê** → bấm nút **`Xác nhận`** trên header. | *(phiếu vừa tạo)* | Trạng thái **`Đã xác nhận`**. Nút **`In phiếu xác nhận`** và **`In phiếu thanh toán`** xuất hiện. Sang **`Quản lý phòng`** thấy **`Phòng 102`** chuyển huy hiệu **`Đã đặt`**. |
| **1.4** | Lễ tân *(Cửa sổ 2)* | Mở lại **`TH26-xxxxx`** → bấm nút **`Ghi nhận thu / hoàn cọc`** (hoặc vào tab **`Thanh toán`**, thêm dòng) nhập tiền cọc **`300.000 ₫`** → sang tab **`Dịch vụ/phụ thu`** thêm 1 dòng dịch vụ **`50.000 ₫`**. | Cọc: `300.000 ₫` (Tiền mặt)<br>Dịch vụ: `Giặt ủi` × `1` = `50.000 ₫` | Khung tổng tiền góc dưới phải tự cộng lại (vd phòng `350.000 ₫` + DV `50.000 ₫` = **`400.000 ₫`**), đã cọc **`300.000 ₫`**, còn thiếu **`100.000 ₫`**. |
| **1.5** | Lễ tân *(Cửa sổ 2)* | ***(Ngoại lệ QT-04)*** Để trống trường **CCCD/Hộ chiếu** ở nhóm **Khách lưu trú** → bấm nút **`Nhận phòng`**. | *(để trống CCCD)* | **Bật hộp thoại chặn:** `QT-04: Bắt buộc nhập số CCCD/Hộ chiếu của khách trước khi Check-in.` Trạng thái giữ nguyên `Đã xác nhận`. |
| **1.6** | Lễ tân *(Cửa sổ 2)* | Nhập số CCCD kiểm thử → tích chọn ô **Đã xác minh CCCD** → bấm Lưu (biểu tượng đám mây) → bấm **`Nhận phòng`**. | CCCD: `001234567890` *(số giả lập)* | Phiếu chuyển **`Đã nhận phòng`**, tự ghi nhận thời điểm check-in thực tế. Mở **`Quản lý phòng`** (Kanban): thẻ **`Phòng 102`** tự chuyển **`Đang có khách`** và **hiển thị tên `Nguyễn Minh Demo`** ngay trên thẻ. |
| **1.7** | Lễ tân *(Cửa sổ 2)* | *(Chỉ giới thiệu nhanh liên kết kho)* Chỉ nút **`Xuất kho / Minibar`** và nút **`Khiếu nại của lượt thuê`** ngay trên thanh header phiếu thuê (dùng khi khách gọi thêm minibar hoặc phản ánh sự cố). | — | Cho thấy `Phiếu thuê` là trung tâm liên kết với Kho (Q4) và CSKH (Phần 1B). |
| **1.8** | Lễ tân *(Cửa sổ 2)* | Bấm nút **`Trả phòng`**. *(Lưu ý: chưa bấm `Hoàn tất` vì còn chờ dọn phòng & Kế toán AR đối soát ở Quy trình 5A.)* | — | Phiếu chuyển **`Đã trả phòng`**. Ở tab **`Bàn giao`** tự xuất hiện 1 dòng **Công việc dọn phòng**. Trên Kanban phòng tự chuyển **`Đang dọn`**. |
| **1.9** | Buồng phòng *(Cửa sổ 3)* | Vào **`Quản Lý Nhà Nghỉ → Vận hành → Công việc dọn phòng`** → mở phiếu dọn của **`Phòng 102`** → bấm **`Bắt đầu dọn`** → ở nhóm **`Tiêu chuẩn vệ sinh phòng`** tích đủ **4 mục**: *Thay ga gối & dọn giường*, *Vệ sinh nhà tắm & khử mùi*, *Bổ sung đồ dùng & minibar*, *Kiểm tra điện, nước, điều hòa* → bấm **`Xác nhận đã dọn`**. *(Nếu muốn, chỉ thêm nút **`Vật tư dọn phòng`** trên header.)* | Tích đủ 4/4 ô checklist | Phiếu dọn phòng chuyển **`Đã dọn`** và khóa các ô checklist (chỉ đọc). **`Phòng 102`** tự quay về **`Sẵn sàng`** trên Kanban *(cũng có nút nhanh **`Đã dọn xong`** ngay trên thẻ Kanban khi phòng đang dọn)*. |
| **1.10** | Lễ tân *(Cửa sổ 2)* | ***(Ngoại lệ QT-05)*** Bấm **`Mới`** tạo 1 phiếu thuê nháp khác → để trống trường **Lý do hủy** trong tab **`Ghi chú`** → bấm **`Hủy phiếu`**. Sau đó mở tab **`Ghi chú`**, nhập **Lý do hủy** → bấm **`Hủy phiếu`** lần nữa. | Lý do: `Khách đổi lịch trình` | Lần 1 **bị chặn:** `QT-05: Bắt buộc nhập Lý do hủy trước khi hủy phiếu thuê.`<br>Lần 2 hủy thành công, phiếu chuyển **`Đã hủy`**. |

> **Chốt chặn bổ sung có thể nhắc miệng hoặc demo nhanh:**
> - **Còn thiếu tiền / chưa cấn đủ hóa đơn:** bấm **`Hoàn tất`** sớm sẽ bị chặn: `Kế toán cần ghi sổ hóa đơn và đối soát đủ khoản thu trước khi hoàn tất phiếu.` (nối trực tiếp sang **Quy trình 5A**).
> - **Chuyển tay trạng thái phòng:** mọi trạng thái phòng đều khóa `readonly` và đi qua nút nghiệp vụ (`Đưa vào bảo trì`, `Bàn giao sau bảo trì`, `Đưa vào dọn`, `Xác nhận đã dọn`).

> **Lời thoại gợi ý (Thành viên 1):**
> *"Em bắt đầu từ Quy trình 1 — Bán hàng. Trên website `/vi`, khách tự đăng ký tài khoản, xem đúng ảnh riêng từng phòng và bấm đặt phòng trực tuyến. Đơn tự đổ về quầy lễ tân thành `Phiếu thuê`. Hệ thống khóa chặt hai quy tắc thực tế: QT-04 bắt buộc nhập CCCD trước khi giao chìa khóa, và QT-05 bắt buộc lý do khi hủy phòng. Ngay khi trả phòng, buồng phòng tự nhận phiếu dọn với checklist 4 tiêu chuẩn; xong việc phòng tự mở lại `Sẵn sàng`. Phiếu `TH26-xxxxx` em xin chuyển sang cho Kế toán ở Quy trình 5A để lập hóa đơn và đối soát cọc."*

---

### PHẦN 1B (MỞ RỘNG / ĐIỂM CỘNG) — BẢO TRÌ, KHIẾU NẠI (QT-06, AUTOMATION D & E) & BÁO CÁO KPI

*(Dùng khi giảng viên hỏi về phần phát triển thêm từ seminar MotelHub — mất ~3 phút.)*

| Bước | Vai trò (Cửa sổ) | Đường dẫn menu & Thao tác chính xác | Kết quả hiển thị & Quy tắc kiểm soát |
| :---: | :--- | :--- | :--- |
| **1B.1** | Kỹ thuật / Lễ tân *(Cửa sổ 2 hoặc 6)* | Vào **`Quản Lý Nhà Nghỉ → Bảo trì & Sửa chữa`** → bấm **`Mới`** → tạo phiếu bảo trì với **Mức độ sự cố** = `Nghiêm trọng (Khóa phòng)` cho phòng đang `Sẵn sàng` (vd **`Phòng 201`**), chọn **Người xử lý** → bấm Lưu. | **Automation E:** `Phòng 201` tự động bị khóa sang **`Bảo trì`** trên Kanban, hiển thị **`Sự cố đang mở: 1`**. |
| **1B.2** | Quản lý *(Cửa sổ 5)* | Mở **`Quản Lý Nhà Nghỉ → Vận hành → Quản lý phòng`** → mở **`Phòng 201`** → thử bấm **`Bàn giao sau bảo trì`** trên header. | **Automation D bị chặn:** `QT-06: Phòng vẫn còn phiếu bảo trì/sự cố mức Ngừng khai thác chưa xử lý xong, không thể mở lại phòng!` |
| **1B.3** | Kỹ thuật *(hoặc Quản lý)* | Mở lại phiếu bảo trì → bấm lần lượt: **`Phân công`** → **`Bắt đầu xử lý`** → thử bấm **`Xác nhận đã xử lý`** khi để trống **Kết quả xử lý** → sau đó nhập kết quả xử lý rồi bấm **`Xác nhận đã xử lý`**. | Lần 1 bị chặn: `QT-06: Vui lòng ghi kết quả xử lý trước khi hoàn tất.`<br>Lần 2 thành công → **Automation E** tự trả `Phòng 201` về **`Đang dọn`** (không nhảy thẳng về `Sẵn sàng`). |
| **1B.4** | Lễ tân *(Cửa sổ 2)* | *(Tình huống phòng đang có khách)* Tạo phiếu **Bảo trì** mức `Nghiêm trọng` gắn phòng đang `Đang có khách` → xem khung **Chatter** bên phải/dưới. | **Không khóa ngang phòng đang có khách!** Chatter tự đăng dòng cảnh báo: `Cảnh báo: Phòng ... đang có khách sử dụng, Quản lý cần điều chuyển phòng trước khi bảo trì.` |
| **1B.5** | Lễ tân → Quản lý | Vào **`Quản Lý Nhà Nghỉ → Khiếu nại khách hàng`** → tạo phiếu gắn **`Booking`** & **`Khách hàng`**, nhập **Chi phí / Bồi hoàn** > `0` → xử lý đến `Đã giải quyết` → **Lễ tân** thử bấm **`Chốt & đóng phiếu`**. | **Bị chặn quyền:** `QT-06: Chỉ Quản lý mới được phép chốt đóng phiếu có Chi phí / Bồi hoàn > 0.` Chuyển sang **Quản lý** mới bấm **`Chốt & đóng phiếu`** thành công. |
| **1B.6** | Quản lý *(Cửa sổ 5)* | Mở **`Quản Lý Nhà Nghỉ → Báo cáo & KPI`**: lần lượt bấm **`Doanh thu Booking`**, **`Tình trạng Phòng`**, **`Chi phí Bảo trì & Khiếu nại`** → chuyển chế độ **Pivot / Graph**. | Minh chứng trực tiếp KPI thời gian thực: doanh thu/tiền cọc theo trạng thái & hình thức thuê, phân bổ trạng thái phòng, và chi phí bảo trì/bồi hoàn theo hạng phòng. |

---

### QUY TRÌNH 2 — MUA HÀNG (PR → TRẢ BỔ SUNG GIỮ NGUYÊN MÃ → DUYỆT → RFQ / PO)

**Mục tiêu trình bày:**
- Phân tách rõ 3 vai trò: **người đề xuất (Buồng phòng)** ≠ **người kiểm tra kho (Thủ kho)** ≠ **người duyệt & lập PO (Quản lý)**.
- Khi trả sửa, phiếu **giữ nguyên đúng 1 mã `YCMH26-xxxxx`** để dễ truy vết lịch sử trên Chatter.
- Chỉ tạo được RFQ từ PR đã duyệt và **chặn lập trùng RFQ/PO**.

**Thanh trạng thái `Phiếu yêu cầu mua hàng`:** `Nháp` → `Thủ kho kiểm tra` ⇄ `Yêu cầu chỉnh sửa` → `Chờ quản lý duyệt` → `Đã duyệt` → `Đã tạo yêu cầu báo giá` *(nhánh dừng: `Từ chối` / `Đã hủy`)*.

**Bảng thao tác từng cú click:**

| Bước | Vai trò (Cửa sổ) | Đường dẫn menu & Thao tác chính xác (Tab → Trường → Nút) | Dữ liệu mẫu | Kết quả hiển thị & Trạng thái |
| :---: | :--- | :--- | :--- | :--- |
| **2.1** | Buồng phòng *(Cửa sổ 3)* | Vào **`Quản Lý Nhà Nghỉ → Đề xuất Kho & Mua hàng → Yêu cầu mua hàng`** → bấm **`Mới`**. Chọn **Kho** & **Ngày cần hàng**. Vào tab **`Hàng hóa / Vật tư cần mua`**, bấm *Thêm một dòng* nhập sản phẩm, SL đề xuất, NCC, đơn giá dự kiến. Vào tab **`Lý do & Phản hồi`**, nhập trường **Lý do đề xuất**. | Kho: `Kho Nhà nghỉ Hoa Phượng`<br>Sản phẩm: `Nước suối 500ml`<br>SL đề xuất: `10`<br>Đơn giá dự kiến: `5.000 ₫`<br>Lý do: `Bổ sung nước uống cuối tuần` | Lưu tự sinh mã **`YCMH26-xxxxx`**, trạng thái **`Nháp`**. |
| **2.2** | Buồng phòng *(Cửa sổ 3)* | Bấm nút **`Gửi Thủ kho kiểm tra`** trên header. | — | Trạng thái **`Thủ kho kiểm tra`**. Buồng phòng không còn nút tự sửa hay tự xác nhận kho. |
| **2.3** | Thủ kho *(Cửa sổ 4)* | Mở **`YCMH26-xxxxx`** → vào tab **`Lý do & Phản hồi`** nhập trường **Phản hồi / Lý do trả sửa** → bấm nút **`Trả để bổ sung`** trên header. | Nội dung: `Điều chỉnh SL theo định mức tuần` | Trạng thái **`Yêu cầu chỉnh sửa`**, **vẫn giữ nguyên mã phiếu `YCMH26-xxxxx`** (không sinh phiếu mới). |
| **2.4** | Buồng phòng *(Cửa sổ 3)* | Mở lại **`YCMH26-xxxxx`** → vào tab **`Hàng hóa / Vật tư cần mua`** sửa **SL đề xuất** từ `10` → **`12`** (hoặc giữ **`10`** nếu muốn khớp bộ số demo 3–5 bên dưới) → Lưu → bấm lại **`Gửi Thủ kho kiểm tra`**. | *(Gợi ý đồng bộ với Quy trình 3 & 5B: sửa lý do, để SL = **`10`**; hoặc nhập **`12`** rồi nói rõ khi chuyển sang Q3)* | Trạng thái quay lại **`Thủ kho kiểm tra`**. *(Chatter lưu đầy đủ lịch sử trả sửa và gửi lại.)* |
| **2.5** | Thủ kho *(Cửa sổ 4)* | Kiểm tra cột **SL tồn khả dụng** và **Định mức tối đa** / **SL duyệt** → bấm nút **`Xác nhận cần mua`** trên header. | *(để SL duyệt khớp `10` để nối đẹp sang Q3)* | Trạng thái **`Chờ quản lý duyệt`**. Thủ kho **không thấy** nút `Quản lý duyệt`. |
| **2.6** | Quản lý *(Cửa sổ 5)* | Mở **`YCMH26-xxxxx`** → bấm nút **`Quản lý duyệt`** trên header → sau đó bấm nút **`Tạo yêu cầu báo giá`**. | — | Chuyển **`Đã duyệt`** (lưu *Người duyệt* & *Thời điểm duyệt*) → rồi **`Đã tạo yêu cầu báo giá`**. Xuất hiện 2 smart button trên góc phải: **`Đơn mua (PO)`** (bằng `1`) và **`Phiếu nhập kho`**. Nút **`Tạo yêu cầu báo giá`** biến mất (chống lập trùng). |
| **2.7** | Quản lý *(Cửa sổ 5)* | Bấm smart button **`Đơn mua (PO)`** để mở RFQ **`P00xxx`** → bấm **`Xác nhận đơn hàng`**. *(Sau khi xác nhận)* Vào tab **`Hồ sơ mua nhà nghỉ`**, nhập nội dung trao đổi trong trường liên hệ NCC → bấm nút **`Ghi nhận liên hệ NCC`** trên header. | Liên hệ: `Đã gọi NCC xác nhận giao 10 chai trong ngày` | Đơn mua chuyển sang **`Đơn mua hàng (PO)`**, tự sinh **Phiếu nhập kho** (trên smart button **`Phiếu nhập kho`**). Nội dung & thời điểm liên hệ NCC được khóa lưu vết. |
| **2.8** | Quản lý *(Cửa sổ 5)* | ***(Nhánh ngoại lệ — Từ chối)*** Mở 1 PR khác đang ở **`Chờ quản lý duyệt`** → thử bấm **`Từ chối`** khi bỏ trống lý do → sau đó mở tab **`Lý do & Phản hồi`**, nhập lý do từ chối → bấm **`Từ chối`**. | Lý do: `Vượt ngân sách tháng` | Lần 1 **bị chặn:** `Vui lòng nhập lý do từ chối trước khi xác nhận.`<br>Lần 2 chuyển **`Từ chối`**, không thể tạo yêu cầu báo giá. |

> **Lời thoại gợi ý (Thành viên 2):**
> *"Quy trình 2 minh họa mua hàng chặt chẽ theo 3 lớp: Buồng phòng đề xuất, Thủ kho thẩm tra tồn kho và Quản lý phê duyệt. Điểm nổi bật là khi trả về chỉnh sửa bằng nút `Trả để bổ sung`, hệ thống giữ nguyên đúng một mã `YCMH26-xxxxx` để truy vết. Khi Quản lý bấm `Tạo yêu cầu báo giá`, RFQ tự liên kết ngược về PR và bị khóa không cho lập trùng. Em bàn giao PO `P00xxx` và phiếu nhập kho sang cho Thủ kho ở Quy trình 3."*

---

### QUY TRÌNH 3 — NHẬP KHO (BIÊN BẢN KIỂM HÀNG BẮT BUỘC, TỪ CHỐI LÔ LỖI & BACKORDER)

**Mục tiêu trình bày:**
- Hàng từ PO được kiểm soát bởi `homestay_inspection_required`: **không thể bấm `Xác thực` nhập kho bừa** khi chưa lập biên bản kiểm hàng.
- Tách bạch rõ **SL giao**, **SL đạt**, **Lỗi chất lượng / ghi chú** và **Hướng xử lý với NCC**.
- Hàng giao thiếu/lỗi bắt buộc tạo **phiếu nhập còn lại (Backorder)** gắn cùng PO gốc, **tồn kho chỉ tăng đúng số hàng đạt**.

**Kết quả kiểm hàng (`tab Biên bản kiểm hàng`):** `Nhận đủ` · `Nhận một phần` · `Chưa nhận hàng`.

**Bảng thao tác từng cú click:**

| Bước | Vai trò (Cửa sổ) | Đường dẫn menu & Thao tác chính xác (Tab → Trường → Nút) | Dữ liệu mẫu | Kết quả hiển thị & Tồn kho |
| :---: | :--- | :--- | :--- | :--- |
| **3.1** | Thủ kho *(Cửa sổ 4)* | Vào **`Tồn kho → Hoạt động → Nhập hàng`** (hoặc bấm smart button **`Phiếu nhập kho`** từ PR/PO ở Quy trình 2) → mở phiếu nhập **`HP3/IN/xxxxx`** (`10` chai `Nước suối 500ml`). | *(phiếu từ Q2)* | Phiếu ở trạng thái **`Sẵn sàng`**. Bảng dòng hàng hiện 3 cột mở rộng: **`SL giao`**, **`SL đạt`**, **`Lỗi chất lượng / ghi chú`**. |
| **3.2** | Thủ kho *(Cửa sổ 4)* | ***(Chốt chặn 1 — Chưa kiểm hàng)*** Thử bấm thẳng nút **`Xác thực`** trên header. | — | **Bị chặn:** `Phải lập biên bản kiểm hàng có số đạt dương trước khi nhập kho.` **Tồn kho không đổi.** |
| **3.3** | Thủ kho *(Cửa sổ 4)* | ***(Đợt 1 — Lô lỗi 0 đạt)*** Trên dòng hàng nhập **`SL giao` = `4`**, **`SL đạt` = `0`**, **`Lỗi chất lượng / ghi chú`** = lỗi bao bì. Mở tab **`Biên bản kiểm hàng`**, nhập **Số phiếu giao hàng NCC**, **Ngày giao hàng thực tế**, **Hướng xử lý với NCC** → bấm nút **`Lập biên bản kiểm hàng`** trên header → thử bấm **`Xác thực`**. | Số phiếu: `PG-LOI-01`<br>Lỗi: `Bao bì rách toàn bộ`<br>Xử lý NCC: `Trả lại toàn bộ lô lỗi` | **Kết quả kiểm hàng** = **`Chưa nhận hàng`**. Bấm `Xác thực` **tiếp tục bị chặn** (không cho nhập lô 0 đạt). **Tồn kho tăng `0`.** |
| **3.4** | Thủ kho *(Cửa sổ 4)* | ***(Đợt 2 — Nhận 1 phần & Backorder)*** Cập nhật dòng hàng **`SL giao` = `5`**, **`SL đạt` = `4`**, ghi chú `1 chai móp nắp`. Trên tab **`Biên bản kiểm hàng`**, cập nhật **Số phiếu giao hàng NCC** & **Hướng xử lý với NCC** → bấm **`Lập biên bản kiểm hàng`** → bấm **`Xác thực`**. *(Nếu hiện hộp thoại Backorder, bắt buộc chọn tạo phần chờ / Create Backorder; nếu chọn bỏ qua sẽ bị hệ thống chặn.)* | Số phiếu: `PG-DOT-02`<br>Xử lý NCC: `NCC giao bù 6 chai` | **Kết quả kiểm hàng** = **`Nhận một phần`**. Phiếu đợt 2 **`Hoàn tất`**. **Tồn kho tăng đúng `+4`**. Tự sinh **phiếu Backorder** cho **`6` chai** còn lại (vẫn gắn cùng PO `P00xxx`). |
| **3.5** | Thủ kho *(Cửa sổ 4)* | ***(Đợt 3 — Nhận đủ Backorder)*** Mở phiếu Backorder vừa sinh (`6` chai) → nhập **`SL giao` = `6`**, **`SL đạt` = `6`** (để trống lỗi) → vào tab **`Biên bản kiểm hàng`** nhập **Số phiếu giao hàng NCC** & **Ngày giao hàng thực tế** → bấm **`Lập biên bản kiểm hàng`** → bấm **`Xác thực`**. | Số phiếu: `PG-BO-03` | **Kết quả kiểm hàng** = **`Nhận đủ`**. Phiếu Backorder **`Hoàn tất`**. Tổng tồn kho tăng đủ **`+10`** (`4 + 6`), khép kín toàn bộ PO `P00xxx`. |

> **Chốt chặn bổ sung có thể nhắc miệng:**
> - Nhập hàng không đạt mà bỏ trống cột **Lỗi chất lượng / ghi chú** → bị chặn: `Hãy ghi lỗi chất lượng cho dòng có hàng không đạt.`
> - Nhập thiếu hoặc không đạt mà bỏ trống **Hướng xử lý với NCC** → bị chặn: `Hãy ghi cách xử lý hàng thiếu hoặc không đạt với nhà cung cấp.`
> - Cố tình chọn **Không tạo Backorder** khi còn hàng chưa nhận → bị chặn: `Phải tạo phiếu nhập còn lại cho hàng chưa nhận.`

> **Lời thoại gợi ý (Thành viên 3):**
> *"Ở Quy trình 3 — Nhập kho, thủ kho tuyệt đối không thể bấm `Xác thực` nhập bừa hàng về. Hệ thống bắt buộc bấm `Lập biên bản kiểm hàng` và tách rõ `SL giao`, `SL đạt` và lỗi chất lượng. Với lô lỗi `0` đạt, kho chặn nhập (`+0`). Với đợt nhận một phần `5` giao / `4` đạt, kho chỉ cộng đúng `+4` và ép tạo phiếu Backorder cho `6` chai còn thiếu trên cùng PO. Nhận xong đợt 3 (`6/6`), PO đã đủ `10/10` để Kế toán đối chiếu 3 chứng từ ở Quy trình 5B."*

---

### QUY TRÌNH 4 — XUẤT KHO (ĐỊNH MỨC, KÝ NHẬN 2 CHIỀU & 3 NHÁNH THIẾU HÀNG)

**Mục tiêu trình bày:**
- Kiểm soát chặt **định mức tối đa** trước khi cho xuất kho (tránh thất thoát minibar/vật tư buồng phòng).
- Bàn giao nội bộ **2 chiều**: Thủ kho **soạn hàng** → Người yêu cầu **ký xác nhận hàng thực nhận** → Thủ kho mới được **`Xác thực` trừ tồn**.
- Khi thiếu hàng, **chính Người yêu cầu** tự chọn 1 trong 3 phương án minh bạch: **`Xuất một phần`**, **`Chờ nhập hàng`** (tự sinh PR mua bù), hoặc **`Hủy yêu cầu`**.

**Thanh trạng thái `Phiếu yêu cầu xuất kho`:** `Nháp` → `Chờ Thủ kho kiểm tra` ⇄ `Yêu cầu chỉnh sửa` → `Đủ hàng - Chờ xuất` → `Chờ xác nhận xuất kho` → `Đã xuất đủ` *(nhánh thiếu: `Thiếu hàng - Chờ xử lý` → `Xử lý xuất một phần` / `Đã xuất một phần` hoặc `Chờ nhập hàng`, hoặc `Đã hủy`)*.

**Bảng thao tác từng cú click (Luồng xuất đủ + 3 nhánh thiếu hàng):**

| Bước | Vai trò (Cửa sổ) | Đường dẫn menu & Thao tác chính xác (Tab → Trường → Nút) | Dữ liệu mẫu | Kết quả hiển thị & Trạng thái |
| :---: | :--- | :--- | :--- | :--- |
| **4.1** | Buồng phòng *(Cửa sổ 3)* | Vào **`Quản Lý Nhà Nghỉ → Đề xuất Kho & Mua hàng → Yêu cầu xuất kho`** → bấm **`Mới`**. Chọn **Bộ phận**, **Loại xuất** (Minibar), **Vị trí nguồn** (kho chính), **Vị trí đích** (`Minibar`). Ở tab **`Vật tư / Minibar cần xuất`**, thêm `Nước suối 500ml` với **SL yêu cầu** > **Định mức tối đa** → bấm **`Gửi kiểm tra xuất kho`**. | SL yêu cầu: `8`<br>Định mức tối đa: `5` | Sinh mã **`YCXK26-xxxxx`**, trạng thái **`Chờ Thủ kho kiểm tra`**. |
| **4.2** | Thủ kho *(Cửa sổ 4)* | Mở **`YCXK26-xxxxx`** → bấm nút **`Kiểm tra định mức và tồn khả dụng`**. Sau đó mở tab **`Ghi chú & Lý do hủy`** nhập lý do trả sửa → bấm **`Trả để chỉnh sửa`**. | Lý do trả: `Vượt định mức minibar (tối đa 5)` | Khi bấm kiểm tra: bị **cảnh báo/chặn vượt định mức**. Sau khi trả: phiếu chuyển **`Yêu cầu chỉnh sửa`**. |
| **4.3** | Buồng phòng *(Cửa sổ 3)* | Sửa **SL yêu cầu** từ `8` → **`4`** → Lưu → bấm lại **`Gửi kiểm tra xuất kho`**. | SL mới: `4` | Quay lại **`Chờ Thủ kho kiểm tra`**. |
| **4.4** | Thủ kho *(Cửa sổ 4)* | Bấm **`Kiểm tra định mức và tồn khả dụng`** → khi đủ hàng bấm nút **`Tạo phiếu xuất kho`** → bấm smart button **`Phiếu xuất/chuyển`** để mở **`WH/INT/xxxxx`**. | — | Chuyển **`Đủ hàng - Chờ xuất`** → **`Chờ xác nhận xuất kho`**. Sinh phiếu điều chuyển **`WH/INT/xxxxx`**. |
| **4.5** | Thủ kho *(Cửa sổ 4)* | ***(Chốt chặn 2 chiều)*** Trên phiếu **`WH/INT/xxxxx`**, thử bấm thẳng **`Xác thực`** khi người nhận chưa ký → sau đó kiểm tra số soạn rồi bấm nút **`Xác nhận hàng đã soạn`**. | — | Lần 1 **bị chặn:** `Người nhận phải xác nhận đúng số thực nhận trước khi thủ kho xác thực.`<br>Sau khi bấm **`Xác nhận hàng đã soạn`**: hàng được giữ chỗ, **chưa trừ tồn kho chính**. |
| **4.6** | Buồng phòng *(Cửa sổ 3)* | Mở lại **`YCXK26-xxxxx`** → bấm nút **`Xác nhận hàng thực nhận`** trên header. | — | Ghi nhận **Người nhận** & **Thời điểm người nhận xác nhận** (cũng đồng bộ sang tab **`Bàn giao vật tư`** trên `WH/INT/xxxxx`). |
| **4.7** | Thủ kho *(Cửa sổ 4)* | Quay lại phiếu **`WH/INT/xxxxx`** → bấm **`Xác thực`**. | — | Phiếu **`WH/INT/xxxxx`** **`Hoàn tất`**, phiếu **`YCXK26-xxxxx`** chuyển **`Đã xuất đủ`**. Tồn kho chính giảm **`-4`**, vị trí **`Minibar`** tăng **`+4`**. |
| **4.8** | Buồng phòng → Thủ kho | ***(Nhánh A — Thiếu hàng: Xuất một phần)*** Tạo 1 YCXK mới xin vượt tồn khả dụng (vd tồn còn `6`, xin `10`) → gửi → Thủ kho bấm **`Kiểm tra định mức và tồn khả dụng`** (chuyển **`Thiếu hàng - Chờ xử lý`** kèm khung vàng cảnh báo). **Buồng phòng** bấm **`Xuất một phần`** → **Thủ kho** bấm **`Tạo phiếu xuất một phần`** → thực hiện bàn giao 2 chiều như bước 4.5–4.7. | Còn `6`, xin `10` | Trạng thái **`Đã xuất một phần`**, **không tự sinh PR mua bù**. Smart button **`Yêu cầu mua hàng`** không xuất hiện. |
| **4.9** | Buồng phòng → Thủ kho | ***(Nhánh B — Thiếu hàng: Chờ nhập hàng & mua bù)*** Tạo 1 YCXK thiếu hàng khác → kiểm tra tồn ra **`Thiếu hàng - Chờ xử lý`**. **Buồng phòng** bấm **`Chờ nhập hàng`** → **Thủ kho** bấm **`Lập yêu cầu mua bù thiếu`**. | Phần thiếu (vd `4`) | Trạng thái **`Chờ nhập hàng`**. Hiện smart button **`Yêu cầu mua hàng`** (`1`), trỏ sang **PR mua bù** mới liên kết trực tiếp với YCXK này *(nối ngược về Quy trình 2)*. |
| **4.10** | Buồng phòng *(Cửa sổ 3)* | ***(Nhánh C — Thiếu hàng: Hủy yêu cầu)*** Tạo 1 YCXK thiếu hàng → mở tab **`Ghi chú & Lý do hủy`**, nhập **Lý do hủy** → bấm **`Hủy yêu cầu`**. | Lý do: `Hết nhu cầu trong ca` | Phiếu chuyển **`Đã hủy`**, giải phóng toàn bộ hàng giữ chỗ. |

> **Lời thoại gợi ý (Thành viên 4):**
> *"Điểm khác biệt của Quy trình 4 — Xuất kho là cơ chế bàn giao 2 chiều: Thủ kho bấm `Xác nhận hàng đã soạn` vẫn chưa trừ tồn được, chỉ sau khi Buồng phòng bấm `Xác nhận hàng thực nhận` thì mới hoàn tất `Xác thực`. Ngoài ra, khi gặp thiếu hàng, chính người yêu cầu được chọn 1 trong 3 nhánh minh bạch trên giao diện: `Xuất một phần`, `Chờ nhập hàng` để sinh PR mua bù, hoặc `Hủy yêu cầu`."*

---

### QUY TRÌNH 5 — KẾ TOÁN (AR BÁN PHÒNG & AP ĐỐI CHIẾU 3 CHỨNG TỪ / DUYỆT CHI)

**Mục tiêu trình bày:** Khép kín cả hai dòng tiền của nhà nghỉ trên cùng một hệ thống Odoo 18:
- **5A — Phải thu (AR):** từ `Phiếu thuê` (Quy trình 1) → lập hóa đơn → cấn trừ tiền cọc tránh trùng → thu nốt → **`Hoàn tất`** phiếu thuê.
- **5B — Phải trả (AP):** đối chiếu 3 chứng từ (**PO – Phiếu nhập & biên bản kiểm hàng – Hóa đơn NCC**), **ẩn nút `Thanh toán`** cho đến khi Quản lý duyệt đề nghị chi (**SoD: người đề nghị ≠ người duyệt**).

---

#### Phần 5A — Phải thu khách hàng (AR)

| Bước | Vai trò (Cửa sổ) | Đường dẫn menu & Thao tác chính xác | Dữ liệu mẫu | Kết quả hiển thị & Trạng thái |
| :---: | :--- | :--- | :--- | :--- |
| **5A.1** | Kế toán *(Cửa sổ 6)* | Vào **`Kế toán nhà nghỉ → Phiếu thuê và hóa đơn`** → mở **`TH26-xxxxx`** từ Quy trình 1 (đang `Đã trả phòng`, tổng **`400.000 ₫`**, đã cọc **`300.000 ₫`**, còn thiếu **`100.000 ₫`**). | *(phiếu từ Q1)* | Cạnh trường khách hàng thấy **`Tình trạng tài chính`** = **`Chưa lập hóa đơn`**. |
| **5A.2** | Kế toán *(Cửa sổ 6)* | Chọn trường **Sản phẩm lập hóa đơn** (dịch vụ lưu trú phù hợp thuế) → bấm nút **`Tạo hóa đơn nháp`** trên header → bấm mở hóa đơn trong trường **Hóa đơn** → bấm **`Xác nhận`** (Post). | Dịch vụ lưu trú (`0%` thuế / khớp phiếu) | Sinh hóa đơn khách hàng **`INV/2026/xxxxx`**, tổng **`400.000 ₫`**, dư nợ **`400.000 ₫`**. |
| **5A.3** | Kế toán *(Cửa sổ 6)* | Quay lại **`TH26-xxxxx`** → bấm nút **`Đối soát khoản thu`** trên header. ***(Thử bấm lại lần 2 để demo chống đối soát trùng.)*** | — | Lần 1 cấn trừ khoản cọc **`300.000 ₫`** → dư nợ hóa đơn còn **`100.000 ₫`**, `Tình trạng tài chính` = **`Còn công nợ`**.<br>Lần 2 **bị chặn:** `Không có khoản thu nào chờ đối soát.` |
| **5A.4** | Lễ tân → Kế toán | Ở **`Cửa sổ 2 (Lễ tân)`**, bấm **`Ghi nhận thu / hoàn cọc`** thu nốt **`100.000 ₫`** (`Chuyển khoản`). Quay lại **`Cửa sổ 6 (Kế toán)`** bấm **`Đối soát khoản thu`** → **`Cửa sổ 2 (Lễ tân)`** bấm **`Hoàn tất`**. | `100.000 ₫` (Chuyển khoản) | `Tình trạng tài chính` = **`Đã cấn đủ`**, dư nợ hóa đơn **`0 ₫`**. Phiếu thuê **`TH26-xxxxx`** chuyển **`Hoàn tất`**. |

---

#### Phần 5B — Phải trả nhà cung cấp (AP 3-Way Matching & Duyệt chi)

**6 giai đoạn `Đối chiếu và duyệt chi` (tab riêng trên Hóa đơn NCC):** `Chờ nhà cung cấp sửa` · `Đã khớp chứng từ` · `Chờ duyệt đề nghị chi` · `Đã duyệt đề nghị chi` · `Từ chối đề nghị chi` · `Đã ghi nhận thanh toán`.

| Bước | Vai trò (Cửa sổ) | Đường dẫn menu & Thao tác chính xác (Tab → Trường → Nút) | Dữ liệu mẫu | Kết quả hiển thị & Trạng thái |
| :---: | :--- | :--- | :--- | :--- |
| **5B.1** | Kế toán *(Cửa sổ 6)* | Vào **`Kế toán → Nhà cung cấp → Hóa đơn`** (hoặc tạo từ PO `P00xxx` của Quy trình 2–3) → chọn NCC, nhập **Số hóa đơn** & **Ngày hóa đơn**, dòng hàng **`Nước suối 500ml`** `10 × 5.000 ₫ = 50.000 ₫` → mở tab **`Đối chiếu và duyệt chi`**, bấm thử **`Xem phiếu nhập và kiểm hàng`** để chỉ liên kết ngược sang 2 đợt kiểm hàng Q3. | Số HĐ: `HD-NCC-001`<br>SL: `10`, Đơn giá chuẩn: `5.000 ₫` | Mở được màn hình *Hồ sơ nhập kho* (chỉ đọc) xem lại `SL giao`, `SL đạt`, `Người kiểm hàng`. |
| **5B.2** | Kế toán *(Cửa sổ 6)* | ***(Test sai lệch giá 3-way matching)*** Tạm sửa đơn giá trên hóa đơn thành **`4.900 ₫`** → Lưu → bấm nút **`Đối chiếu ba chứng từ`** trên header. | Đơn giá sai: `4.900 ₫` | Trạng thái tab **`Đối chiếu và duyệt chi`** = **`Chờ nhà cung cấp sửa`**. **Không hiện nút `Lập đề nghị chi`** (chặn chi sai giá). |
| **5B.3** | Kế toán *(Cửa sổ 6)* | Nhập **Ghi chú đối chiếu / phản hồi** → sửa lại đơn giá đúng **`5.000 ₫`** → bấm **`Đối chiếu ba chứng từ`** → bấm **`Xác nhận`** (Post hóa đơn). ***(Chỉ cho giảng viên xem thanh header.)*** | Ghi chú: `NCC đã điều chỉnh đúng giá PO` | Trạng thái đối chiếu = **`Đã khớp chứng từ`**. **Nút `Thanh toán` mặc định của Odoo bị ẩn hoàn toàn** vì hóa đơn chưa được duyệt chi! |
| **5B.4** | Kế toán *(Cửa sổ 6)* | Bấm nút **`Lập đề nghị chi`** trên header. | — | Trạng thái = **`Chờ duyệt đề nghị chi`** (lưu *Người đề nghị chi*). Kế toán **không có nút `Duyệt đề nghị chi`**, nút **`Thanh toán`** vẫn ẩn. |
| **5B.5** | Quản lý *(Cửa sổ 5)* | Mở hóa đơn NCC → *(tùy chọn demo nhánh từ chối: nếu cần, bấm **`Từ chối đề nghị chi`** khi có lý do → Kế toán bấm **`Mở lại đối chiếu`** và lập lại)* → bấm nút **`Duyệt đề nghị chi`** trên header. | — | Trạng thái = **`Đã duyệt đề nghị chi`** (lưu *Người duyệt chi* & *Duyệt chi lúc*). Lúc này nút **`Thanh toán`** mới xuất hiện trở lại cho Kế toán! |
| **5B.6** | Kế toán *(Cửa sổ 6)* | Quay lại hóa đơn NCC → bấm **`Thanh toán`** (chọn sổ Ngân hàng / `Bank`) → xác nhận thanh toán. | `50.000 ₫` (Bank) | Sinh bút toán thanh toán, **dư nợ hóa đơn về `0 ₫`**, trạng thái hóa đơn **`Đã thanh toán` (`paid`)**, giai đoạn duyệt chi **`Đã ghi nhận thanh toán`**. |

> **Lời thoại gợi ý (Thành viên 5):**
> *"Quy trình 5 khép kín cả hai dòng tiền của ERP. Chiều phải thu (AR), kế toán không nhập tay lại tiền cọc mà bấm `Đối soát khoản thu` thẳng từ phiếu thuê và hệ thống chặn đối soát trùng. Chiều phải trả (AP), hệ thống thực hiện đối chiếu 3 chứng từ PO – Phiếu nhập & biên bản kiểm hàng – Hóa đơn NCC. Đặc biệt, nút `Thanh toán` mặc định của Odoo được ẩn đi cho đến khi Quản lý bấm `Duyệt đề nghị chi` — đảm bảo nguyên tắc phân tách nhiệm vụ: người lập đề nghị không bao giờ tự duyệt chi được."*

---

## 4. CHECKLIST SAU DIỄN TẬP, XỬ LÝ SỰ CỐ & Q&A PHẢN BIỆN

### 4.1. Checklist kiểm tra nhanh sau khi diễn tập (hoặc trước buổi bảo vệ chính thức)
- [ ] **Website `/vi`** hiện đúng giao diện OTA (nền kem `#f7f4f0`, nút cam `#f28c52`, font `Be Vietnam Pro`, **12 ảnh phòng khác nhau**).
- [ ] **Chạy `./scripts/run_5_processes.sh all`** trên máy nhóm trưởng trả về **`Đạt: 5/5`**.
- [ ] **Cả 5 cửa sổ** đã đăng nhập đúng vai trò và kiểm tra bấm vào **`Phòng 101`** mở bình thường, không lỗi popup.
- [ ] **Không để mật khẩu thật** trong slide PowerPoint hoặc bản Word nộp giảng viên.

### 4.2. Xử lý sự cố tức thời khi đang demo live

| Sự cố có thể gặp | Cách xử lý ngay trong 10 giây |
| :--- | :--- |
| Giao diện vẫn hiện màu cũ hoặc mất ảnh phòng | Bấm **`Ctrl + Shift + R`** và kiểm tra đúng URL **`http://70.153.136.111:8069/vi`** (`http`, không phải `https`). |
| Nút bấm trên header không thấy xuất hiện | Kiểm tra đúng **cửa sổ vai trò** (nhiều nút bị ẩn theo RBAC, vd `Xác nhận cần mua` chỉ Thủ kho/Quản lý thấy, `Duyệt đề nghị chi` chỉ Quản lý thấy). |
| `Tạo hóa đơn nháp` báo lỗi lệch tổng tiền | Kiểm tra trường **Sản phẩm lập hóa đơn**: chọn sản phẩm dịch vụ không cộng thêm thuế ngoài tổng phiếu thuê (hoặc chỉnh thuế sản phẩm khớp phiếu). |
| Không xuất được phiếu kho vì báo trùng vị trí | Kiểm tra **Vị trí nguồn** (kho chính) và **Vị trí đích** (`Minibar` hoặc vị trí phòng/tầng khác nguồn). |
| Cần chứng minh lại kịch bản khi không đủ thời gian thao tác tay | Chạy `./scripts/run_5_processes.sh <01..05>` để chiếu kết quả kiểm thử live kèm rollback sạch. |

### 4.3. Bộ câu hỏi phản biện dự kiến & gợi ý trả lời

| Câu hỏi từ giảng viên / hội đồng | Gợi ý trả lời ngắn gọn, trúng trọng tâm |
| :--- | :--- |
| *1. Tại sao không dùng nút `Thanh toán` mặc định của Odoo luôn mà phải thêm bước `Lập đề nghị chi` → `Duyệt đề nghị chi`?* | Để đảm bảo **phân tách nhiệm vụ (SoD)** trong kiểm soát nội bộ ERP: kế toán không thể tự chi tiền khi hóa đơn lệch PO/phiếu nhập hoặc chưa được Quản lý phê duyệt. Nút `Thanh toán` mặc định bị ẩn cho đến khi `Đã duyệt đề nghị chi`. |
| *2. Khi hàng về giao thiếu 6 chai mà thủ kho không chịu tạo Backorder thì sao?* | Hệ thống khóa cứng ở logic `_validate_backorder` — bắt buộc tạo phiếu nhập còn lại (Backorder) gắn cùng PO gốc để theo dõi công nợ và hàng chưa về, không cho "đóng ảo" đơn mua. |
| *3. Tại sao lại gộp Bảo trì và Khiếu nại vào chung 1 bảng (`homestay.complaint`) thay vì tách 2 bảng?* | Tinh gọn mô hình dữ liệu (ERD), dùng chung 4–5 trạng thái xử lý và báo cáo chi phí/chất lượng hợp nhất, nhưng phân tách rõ luồng bằng `ticket_type` (`maintenance` / `complaint`) và phân quyền Domain RBAC (nhân viên kỹ thuật/buồng phòng không xem được khiếu nại khách hàng). |
| *4. Nếu phòng đang có khách ở mà máy lạnh hỏng nặng thì hệ thống có khóa phòng ngay không?* | **Không.** Automation E phát hiện phòng đang `Đang có khách` sẽ **giữ nguyên trạng thái** để không làm gián đoạn lưu trú, đồng thời tự đăng cảnh báo lên **Chatter** yêu cầu Quản lý điều chuyển phòng trước khi bảo trì. |
| *5. Nhóm có kiểm soát trùng lịch đặt phòng và định danh khách lưu trú không?* | Có. Đặt phòng trùng khung giờ bị chặn ngay khi xác nhận; khi nhận phòng bắt buộc nhập CCCD/Hộ chiếu (**QT-04**); khi hủy phiếu bắt buộc nhập lý do (**QT-05**). |
| *6. Website khách hàng và Backend ERP có đồng bộ tức thì không?* | Có, vì website dùng trực tiếp module **`homestay_website_booking`** đọc/ghi thẳng vào bảng `homestay.room` và `homestay.booking` của Odoo 18 — không qua database trung gian hay webhook rời. |
| *7. Ngoài 5 quy trình này, hệ thống còn hỗ trợ nghiệp vụ kho nào khác?* | Đã có sẵn phân hệ **`Kiểm kho nhà nghỉ`** (`homestay.inventory.count`) với luồng chốt tồn, đếm độc lập, giải trình chênh lệch và duyệt điều chỉnh trước khi hạch toán. |
