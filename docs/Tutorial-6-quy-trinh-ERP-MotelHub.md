# HƯỚNG DẪN THỰC HÀNH & DEMO 6 QUY TRÌNH ERP — MOTELHUB (PENTABUG)

> **Tài liệu nội bộ dành cho thành viên nhóm.** Toàn bộ tên menu, nút bấm, tab, trạng thái, định khoản VAS và câu thông báo lỗi đều đối chiếu trực tiếp từ hệ thống **Odoo 18.0 Community** đang chạy thực tế tại **https://70-153-136-111.sslip.io**.

---

## MỤC LỤC

1. [Truy cập hệ thống, tài khoản & chuẩn bị trước khi demo](#1-truy-cập-hệ-thống-tài-khoản--chuẩn-bị-trước-khi-demo)
2. [Sơ đồ liên thông chứng từ & phân công nhóm](#2-sơ-đồ-liên-thông-chứng-từ--phân-công-nhóm)
3. [Quy trình 1 — Bán hàng (Đặt phòng → Check-in → Check-out → Dọn phòng)](#3-quy-trình-1--bán-hàng)
4. [Quy trình 2 — Mua hàng (YCMH → Trả sửa giữ mã → Duyệt → PO)](#4-quy-trình-2--mua-hàng)
5. [Quy trình 3 — Nhập kho (Biên bản kiểm hàng & Backorder bắt buộc)](#5-quy-trình-3--nhập-kho)
6. [Quy trình 4 — Xuất kho (Định mức, ký nhận 2 chiều & 3 nhánh thiếu hàng)](#6-quy-trình-4--xuất-kho)
7. [Quy trình 5 — Kiểm kê kho (2 người đếm độc lập & duyệt điều chỉnh)](#7-quy-trình-5--kiểm-kê-kho)
8. [Quy trình 6 — Kế toán FI-AR & FI-AP (Tách `in_payment` ↔ `paid` & SoD)](#8-quy-trình-6--kế-toán-fi-ar--fi-ap)
9. [Chạy kiểm thử tự động & xử lý sự cố nhanh](#9-chạy-kiểm-thử-tự-động--xử-lý-sự-cố-nhanh)
10. [Bộ câu hỏi Q&A phản biện thường gặp](#10-bộ-câu-hỏi-qa-phản-biện-thường-gặp)

---

## 1. Truy cập hệ thống, tài khoản & chuẩn bị trước khi demo

### 1.1. Địa chỉ truy cập
| Mục đích | URL chính (HTTPS — Let's Encrypt) | HTTP dự phòng |
| :--- | :--- | :--- |
| **Trang chủ khách hàng (Tiếng Việt)** | `https://70-153-136-111.sslip.io/vi` | `http://70.153.136.111:8069/vi` |
| **Tìm & đặt phòng trực tuyến (OTA)** | `https://70-153-136-111.sslip.io/vi/dat-phong` | `http://70.153.136.111:8069/vi/dat-phong` |
| **Đăng ký tài khoản khách hàng** | `https://70-153-136-111.sslip.io/web/signup` | `http://70.153.136.111:8069/web/signup` |
| **Đặt phòng của tôi (Portal)** | `https://70-153-136-111.sslip.io/dat-phong/cua-toi` | `http://70.153.136.111:8069/dat-phong/cua-toi` |
| **Đăng nhập nội bộ ERP (Backend)** | `https://70-153-136-111.sslip.io/web/login` | `http://70.153.136.111:8069/web/login` |

> **Công ty thao tác mặc định:** **`Pentabug`** (`VND`, hệ thống tài khoản Việt Nam `l10n_vn` — TT200).

### 1.2. Tài khoản theo từng vai trò (mở sẵn mỗi vai trò 1 Chrome/Edge Profile)
| Profile | Vai trò | Email đăng nhập | Quyền chính |
| :---: | :--- | :--- | :--- |
| **P1** | **Khách hàng** | Tự đăng ký tại `/web/signup` | Tìm phòng, xem ảnh riêng từng phòng, gửi yêu cầu đặt phòng |
| **P2** | **Lễ tân** | `demo.letan@hoaphuong.invalid` | Xác nhận đơn, Check-in/Check-out, phụ phí, **Confirm & Register Payment 100% Hóa đơn bán (`out_invoice`)**, lập **Bảng kê chốt ca tiền mặt** |
| **P3** | **Buồng phòng** | `demo.buongphong@hoaphuong.invalid` | Dọn phòng (checklist 4 mục), lập Yêu cầu mua hàng (PR), Yêu cầu xuất kho (YCXK), ký xác nhận thực nhận |
| **P4** | **Thủ kho** | `demo.thukho@hoaphuong.invalid` | Thẩm tra PR, lập biên bản kiểm hàng & nhập kho, kiểm tra tồn/định mức, soạn hàng & xuất kho, chốt tồn kiểm kê |
| **P5** | **Quản lý** | `demo.quanly@hoaphuong.invalid` | Duyệt PR & tạo PO, **Duyệt/Từ chối đề nghị chi (SoD)**, duyệt & áp dụng kiểm kê kho, đóng khiếu nại có chi phí, xem Báo cáo KPI |
| **P6** | **Kế toán** | `demo.ketoan@hoaphuong.invalid` | **Đối soát Quỹ & Ngân hàng (`in_payment → paid`)**, đối chiếu 3 chiều Vendor Bill (PO–Receipt–Bill), lập đề nghị chi, chi tiền NCC sau khi duyệt |
| **P7** *(tùy chọn)* | **Kỹ thuật** | `demo.kythuat@hoaphuong.invalid` | Tiếp nhận & xử lý phiếu bảo trì phòng |

> **Bảo mật:** Tài liệu này cố ý **không ghi mật khẩu**. Liên hệ nhóm trưởng để nhận mật khẩu demo trước giờ trình bày. Không chia sẻ mật khẩu qua Git, slide hoặc báo cáo công khai.

### 1.3. Checklist 5 phút trước giờ thuyết trình
1. Dùng **`Ctrl + Shift + R`** tải cứng 1 lần trên từng Profile để đảm bảo nhận đủ CSS và ảnh mới nhất.
2. Mở sẵn 6 tab/Profile (P1–P6) để chuyển vai trò chỉ trong 1 giây, không cần đăng xuất/đăng nhập lại.
3. Kiểm tra có ít nhất 1 phòng ở trạng thái **`Sẵn sàng`** tại **`Quản Lý Nhà Nghỉ → Quy trình Bán hàng → Quản lý phòng`** (vd `101`, `102`, `201`).
4. Chuẩn bị 1 tờ giấy nháp (hoặc Notepad) ghi lại mã chứng từ sinh ra để chuyển giao giữa các thành viên:
   `TH26-...` → `INV/2026/...` → `CQ/2026/...` | `YCMH26-...` → `P00...` → `HP3/IN/...` → `BILL/2026/...` | `YCXK26-...` → `WH/INT/...` | `KK26-...`.

---

## 2. Sơ đồ liên thông chứng từ & phân công nhóm

```mermaid
flowchart LR
    A["QT1: Bán hàng\n(Phiếu thuê TH26-...)"] -->|"Check-out tự sinh Draft Invoice"| F1["QT6A: FI-AR\n(Confirm -> Thu 100% -> in_payment -> Đối soát -> paid)"]
    B["QT2: Mua hàng\n(PR -> PO)"] -->|"Tự sinh phiếu nhập"| C["QT3: Nhập kho\n(Biên bản kiểm hàng + Backorder)"]
    C -->|"Đối chiếu 3 chiều"| F2["QT6B: FI-AP\n(Match -> Confirm -> Duyệt chi SoD -> in_payment -> paid)"]
    D["QT4: Xuất kho\n(YCXK -> Ký nhận 2 chiều)"] -.->|"Nhánh thiếu hàng: Chờ nhập bù"| B
    E["QT5: Kiểm kê kho\n(2 người đếm độc lập -> Apply)"]
```

| Thứ tự | Quy trình | Người phụ trách gợi ý | Thời lượng | Bàn giao sang bước sau |
| :---: | :--- | :--- | :---: | :--- |
| **1** | **Bán hàng** *(+ Bảo trì/Khiếu nại nếu hỏi)* | Thành viên 1 | ~4–5 phút | Mã `TH26-...` (đang `Đã trả phòng`, đã có **Draft Customer Invoice**) → giao **Kế toán / Lễ tân QT6A** |
| **2** | **Mua hàng** | Thành viên 2 | ~4 phút | Mã `PO` (`10` chai) + phiếu nhập `IN` → giao **Thủ kho QT3** |
| **3** | **Nhập kho** | Thành viên 3 | ~4 phút | `PO` đã nhập đủ `10/10` (qua 2 đợt kiểm hàng & Backorder) → giao **Kế toán QT6B** |
| **4** | **Xuất kho** | Thành viên 4 | ~5 phút | Demo đủ hàng + 3 nhánh thiếu hàng (tự sinh PR nối ngược về QT2) |
| **5** | **Kiểm kê kho** | Thành viên 4 hoặc 5 | ~4 phút | Phiên kiểm kê `KK...` đã in PDF, duyệt & Apply điều chỉnh |
| **6** | **Kế toán (FI-AR & FI-AP)** | Thành viên 5 *(phối hợp Lễ tân & Quản lý)* | ~6 phút | Khép kín dòng tiền về `paid` cả chiều thu khách & chi NCC |

---

## 3. Quy trình 1 — Bán hàng

> **Điểm mới quan trọng:** Đã **gỡ bỏ hoàn toàn yêu cầu đặt cọc trước Check-in**. Lễ tân Check-in thẳng từ `Đã xác nhận` (vẫn bắt buộc nhập CCCD và xác nhận đã kiểm tra giấy tờ gốc theo **QT-04**). Khi Check-out, hệ thống chỉ tạo Hóa đơn bán nháp (`draft`); Lễ tân rà soát phụ phí rồi mới bấm **Confirm**.

**Luồng trạng thái Phiếu thuê:** `Chờ xác nhận` → `Đã xác nhận` → `Đang lưu trú` → `Đã trả phòng` → `Hoàn tất` *(nhánh hủy: `Đã hủy`)*.

**Luồng trạng thái phòng sau Check-out:** `Đang có khách` → `Chờ dọn` (`to_clean`) → `Đang dọn` (`cleaning`) → `Sẵn sàng` hoặc `Đã đặt` nếu có lịch giữ phòng kế tiếp. Phòng ở cả hai trạng thái dọn đều không được đặt/nhận khách.

| Bước | Vai trò | Thao tác chi tiết (Menu → Tab → Nút) | Dữ liệu mẫu | Kết quả / Chốt chặn |
| :---: | :--- | :--- | :--- | :--- |
| **1.1** | Khách hàng *(P1)* | Mở `https://70-153-136-111.sslip.io/vi` → bấm **`Đặt phòng`** → chọn phòng đang `Sẵn sàng` → bấm **`Xem chi tiết & Đặt phòng`** → đăng ký/đăng nhập → gửi yêu cầu đặt phòng. | Phòng `102`, gói *Qua đêm* | Sinh phiếu thuê **`TH26-...`** trạng thái `Chờ xác nhận`. |
| **1.2** | Lễ tân *(P2)* | **`Quản Lý Nhà Nghỉ → Quy trình Bán hàng → Đơn đặt phòng / Bán hàng`** → mở `TH26-...` → bấm **`Xác nhận đơn`**. | — | Chuyển `pending → confirmed` (**Đã xác nhận**). Phòng chuyển **`Đã đặt`**; không yêu cầu khách thanh toán trước Check-in. |
| **1.3** | Lễ tân *(P2)* | ***(Test QT-04)*** Mở wizard **Check-in**, để trống **Số CCCD/Hộ chiếu** hoặc không tích **Đã kiểm tra giấy tờ bản gốc**. | *(bỏ trống CCCD / chưa xác minh)* | **Bị chặn:** QT-04 yêu cầu CCCD/Hộ chiếu và xác nhận đã đối chiếu bản gốc; trạng thái phiếu/phòng không đổi. |
| **1.4** | Lễ tân *(P2)* | Nhập CCCD hoặc quét/dán chuỗi QR CCCD đủ 7 trường; kiểm tra tên QR khớp khách; xem lại số giấy tờ và tích **Đã kiểm tra CCCD/Hộ chiếu bản gốc** → **Xác nhận Check-in**. | CCCD: `001234567890` | Lưu CCCD vào phiếu và hồ sơ khách nếu chưa có; chuyển `confirmed → checked_in`, phòng `reserved → occupied`. |
| **1.5** | Lễ tân *(P2)* | Tab **`Dịch vụ/phụ thu`** → thêm dòng phát sinh (minibar, giặt ủi, bồi thường hư hỏng...). | `Giặt ủi` × `1` = `50.000 ₫` | Tổng tiền tự cộng (vd phòng `350.000 ₫` + phụ thu `50.000 ₫` = **`400.000 ₫`**). |
| **1.6** | Lễ tân *(P2)* | Bấm **`Trả phòng`**. Chưa bấm **Hoàn tất**. | — | Phiếu chuyển `checked_in → checkout`; phòng `occupied → to_clean` (**Chờ dọn**); tự sinh công việc `todo`. Tạo Hóa đơn bán `draft`; không tự `posted`. Với giờ đã đặt, mặc định `motelhub.hourly_grace_minutes = 15`: ở thực tế `65` phút tính `1` giờ, `76` phút tính `2` giờ; không giảm số giờ đã đặt nếu khách trả sớm. |
| **1.7** | Buồng phòng *(P3)* | Mở **`Quản Lý Nhà Nghỉ → Buồng phòng → Công việc dọn phòng`** → mở việc của phòng vừa trả → **Bắt đầu dọn** → tích đủ **4 mục checklist** → **Xác nhận đã dọn**. Nếu phát hiện hỏng hóc, bấm **Báo sự cố / Bảo trì**, mô tả lỗi và gửi phiếu. | 4/4 checklist | Khi bắt đầu: task `todo → in_progress`, phòng `to_clean → cleaning`. Khi hoàn tất: task `done`, booking được đánh dấu đã dọn; phòng chỉ về `available`/`reserved` nếu không còn việc dọn hoặc sự cố chặn phòng. |
| **1.8** | Lễ tân *(P2)* | Mở hóa đơn `draft`, rà soát/chỉnh phụ phí rồi bấm **Confirm**; sau đó **Register Payment** thu đủ 100% số dư. | Tổng hóa đơn sau rà soát | Chỉ khi hóa đơn `posted`, số dư bằng 0 và công việc dọn đã `done`, phiếu tự chuyển `checkout → done`. Hai điều kiện có thể hoàn tất theo thứ tự nào trước cũng được; hệ thống tự hoàn tất khi điều kiện cuối cùng được đáp ứng. `in_payment` được chấp nhận khi số dư đã bằng 0, không cần chờ Kế toán đối soát cuối ngày. |
| **1.9** | Lễ tân *(P2)* | ***(Test QT-05)*** Tạo 1 phiếu thuê khác → bỏ trống **Lý do hủy** (tab **`Ghi chú`**) → bấm **`Hủy đơn`**. Sau đó nhập lý do → bấm **`Hủy đơn`** lại. | `Khách thay đổi lịch` | Lần 1 bị chặn bởi **QT-05**. Lần 2 chuyển **`Đã hủy`**. |

*(Nếu giảng viên hỏi phần mở rộng **Bảo trì & Khiếu nại QT-06**: vào `Bảo trì & Sửa chữa` tạo sự cố mức `Nghiêm trọng` → phòng tự bị khóa `Bảo trì` (Automation E), thử bấm `Bàn giao sau bảo trì` sẽ bị chặn (Automation D) đến khi kỹ thuật xác nhận đã xử lý. Phiếu có `Chi phí / Bồi hoàn > 0` chỉ **Quản lý** mới đóng được.)*

---

## 4. Quy trình 2 — Mua hàng

**Luồng trạng thái YCMH:** `Nháp` → `Thủ kho kiểm tra` ⇄ `Yêu cầu chỉnh sửa` → `Chờ quản lý duyệt` → `Đã duyệt` → `Đã tạo yêu cầu báo giá` *(nhánh dừng: `Từ chối` / `Đã hủy`)*.

| Bước | Vai trò | Thao tác chi tiết | Dữ liệu mẫu | Kết quả / Chốt chặn |
| :---: | :--- | :--- | :--- | :--- |
| **2.1** | Buồng phòng *(P3)* | **`Quản Lý Nhà Nghỉ → Đề xuất Kho & Mua hàng → Yêu cầu mua hàng`** → **`Mới`** → chọn Kho, Ngày cần hàng, thêm dòng hàng (`Hàng hóa / Vật tư cần mua`), nhập **Lý do đề xuất** → bấm **`Gửi Thủ kho kiểm tra`**. | `Nước suối 500ml`, SL `10`, giá dự kiến `5.000 ₫` | Sinh mã **`YCMH26-...`**, trạng thái `Thủ kho kiểm tra`. Buồng phòng bị chặn tự xác nhận kho. |
| **2.2** | Thủ kho *(P4)* | Mở `YCMH26-...` → nhập **Nội dung cần sửa** (tab `Lý do & Phản hồi`) → bấm **`Trả để bổ sung`**. | `Điều chỉnh SL theo định mức tuần` | Chuyển `Yêu cầu chỉnh sửa`, **giữ nguyên mã `YCMH26-...`**. |
| **2.3** | Buồng phòng *(P3)* | Mở lại đúng mã `YCMH26-...` → sửa SL (vd `10 → 12`, hoặc giữ `10` để nối đẹp sang QT3 & QT6B) → Lưu → bấm **`Gửi Thủ kho kiểm tra`**. | SL `10` hoặc `12` | Quay lại `Thủ kho kiểm tra`, Chatter lưu đầy đủ lịch sử. |
| **2.4** | Thủ kho *(P4)* | Kiểm tra cột tồn khả dụng & định mức → bấm **`Xác nhận cần mua`**. | — | Chuyển `Chờ quản lý duyệt`. Thủ kho **không có** nút duyệt thay Quản lý. |
| **2.5** | Quản lý *(P5)* | Mở `YCMH26-...` → bấm **`Quản lý duyệt`** → bấm **`Tạo yêu cầu báo giá`**. | — | Sinh RFQ **`P00xxx`** (nút tạo RFQ biến mất chống tạo trùng). |
| **2.6** | Quản lý *(P5)* | Mở smart button **`Đơn mua (PO)`** → bấm **`Xác nhận đơn hàng`** → vào tab **`Hồ sơ mua nhà nghỉ`**, nhập nội dung trao đổi NCC → bấm **`Ghi nhận liên hệ NCC`**. | `Đã xác nhận giao hàng trong ngày` | PO chuyển `purchase`, tự sinh **Phiếu nhập kho** (`HP3/IN/...`). |
| **2.7** | Quản lý *(P5)* | ***(Nhánh từ chối)*** Trên 1 PR khác đang `Chờ quản lý duyệt`: thử bấm **`Từ chối`** khi trống lý do (bị chặn), sau đó nhập **Lý do từ chối** → bấm **`Từ chối`**. | `Vượt ngân sách tháng` | Chuyển `Từ chối`, chặn tạo RFQ từ PR này. |

---

## 5. Quy trình 3 — Nhập kho

**Mục tiêu:** Chặn xác thực nhập kho khi chưa có biên bản kiểm hàng; lô `0` đạt giữ nguyên tồn; nhận thiếu bắt buộc sinh **Backorder** gắn cùng PO gốc.

| Bước | Vai trò | Thao tác chi tiết | Dữ liệu mẫu | Kết quả / Tồn kho |
| :---: | :--- | :--- | :--- | :--- |
| **3.1** | Thủ kho *(P4)* | Mở phiếu nhập `HP3/IN/...` từ smart button trên PO (hoặc **`Tồn kho → Hoạt động → Nhập hàng`**). Thử bấm thẳng **`Xác thực`**. | — | **Bị chặn:** chưa lập biên bản kiểm hàng có số đạt dương. |
| **3.2** | Thủ kho *(P4)* | ***(Đợt 1 — Lô lỗi 0 đạt)*** Nhập `SL giao = 4`, `SL đạt = 0`, ghi lỗi chất lượng → mở tab **`Biên bản kiểm hàng`**, nhập **Số phiếu giao**, **Ngày giao**, **Xử lý với NCC** → bấm **`Lập biên bản kiểm hàng`** → thử bấm **`Xác thực`**. | `PG-LOI-01` / `Bao bì rách toàn bộ` | Kết quả: **`Chưa nhận hàng`**. Bị chặn nhập kho, tồn tăng **`0`**. |
| **3.3** | Thủ kho *(P4)* | ***(Đợt 2 — Nhận 1 phần & Backorder)*** Nhập `SL giao = 5`, `SL đạt = 4`, ghi lỗi `1 chai móp` → cập nhật `PG-DOT-02` → **`Lập biên bản kiểm hàng`** → **`Xác thực`** → chọn tạo **Backorder**. | `PG-DOT-02` / `Giao bù 6 chai` | Kết quả: **`Nhận một phần`**. Tồn tăng đúng **`+4`**. Tự sinh **Backorder `6` chai** (cấm bỏ qua Backorder). |
| **3.4** | Thủ kho *(P4)* | ***(Đợt 3 — Nhận đủ Backorder)*** Mở phiếu Backorder `6` chai → nhập `SL giao = 6`, `SL đạt = 6`, số phiếu `PG-BO-03` → **`Lập biên bản kiểm hàng`** → **`Xác thực`**. | `PG-BO-03` | Kết quả: **`Nhận đủ`**. Tổng tồn kho tăng đủ **`+10`** (`4 + 6`), khép kín PO. |

---

## 6. Quy trình 4 — Xuất kho

**Mục tiêu:** Chặn vượt định mức; **bàn giao 2 chiều** (Thủ kho soạn → Người yêu cầu ký thực nhận → Thủ kho mới được Validate); đủ **3 nhánh thiếu hàng**.

| Bước | Vai trò | Thao tác chi tiết | Dữ liệu mẫu | Kết quả / Chốt chặn |
| :---: | :--- | :--- | :--- | :--- |
| **4.1** | Buồng phòng *(P3)* | **`Quản Lý Nhà Nghỉ → Đề xuất Kho & Mua hàng → Yêu cầu xuất kho`** → **`Mới`** → chọn Vị trí nguồn (kho chính), đích (`Minibar`) → nhập dòng có **SL yêu cầu > Định mức tối đa** → **`Gửi kiểm tra xuất kho`**. | `SL = 8`, `Định mức = 5` | Sinh `YCXK26-...`, trạng thái `Chờ Thủ kho kiểm tra`. |
| **4.2** | Thủ kho *(P4)* | Bấm **`Kiểm tra định mức và tồn khả dụng`** → bị chặn vượt định mức → nhập lý do trả sửa → bấm **`Trả để chỉnh sửa`**. | `Vượt định mức minibar` | Chuyển `Yêu cầu chỉnh sửa`. |
| **4.3** | Buồng phòng → Thủ kho | Buồng phòng sửa `SL = 4` → gửi lại → Thủ kho **`Kiểm tra định mức và tồn khả dụng`** → **`Tạo phiếu xuất kho`** → mở `WH/INT/...`. | `SL = 4` | Sinh phiếu `WH/INT/...`. |
| **4.4** | Thủ kho *(P4)* | ***(Chốt chặn 2 chiều)*** Thử bấm thẳng **`Xác thực`** trên `WH/INT/...` (bị chặn) → bấm **`Xác nhận hàng đã soạn`**. | — | Chưa trừ tồn kho vì người nhận chưa ký xác nhận. |
| **4.5** | Buồng phòng → Thủ kho | Buồng phòng mở lại `YCXK26-...` → bấm **`Xác nhận hàng thực nhận`**. Thủ kho quay lại `WH/INT/...` → bấm **`Xác thực`**. | — | `YCXK26-...` → **`Đã xuất đủ`**, kho chính `-4`, `Minibar` `+4`. |
| **4.6** | **3 nhánh thiếu hàng** | Khi tồn không đủ, phiếu chuyển **`Thiếu hàng - Chờ xử lý`** (chỉ **Người yêu cầu** được chọn nhánh, chặn Thủ kho chọn thay):<br>• **Nhánh A (`Xuất một phần`):** xuất hết số còn tồn (`partial_done`), **không** sinh PR.<br>• **Nhánh B (`Chờ nhập hàng`):** Thủ kho bấm lập PR mua bù tự động → nhập hàng xong phiếu tự kiểm tra lại tồn để xuất đủ.<br>• **Nhánh C (`Hủy yêu cầu`):** bắt buộc nhập lý do hủy → giải phóng giữ chỗ. | — | Minh bạch toàn bộ 3 phương án theo BPMN. |

---

## 7. Quy trình 5 — Kiểm kê kho

**Mục tiêu:** **2 người đếm độc lập** (không nhìn thấy số của nhau), chốt tồn tại giờ G, bắt buộc giải trình chênh lệch trước khi lập báo cáo PDF, và chỉ **Quản lý** mới được duyệt & áp dụng điều chỉnh tồn.

| Bước | Vai trò | Thao tác chi tiết | Kết quả / Chốt chặn |
| :---: | :--- | :--- | :--- |
| **5.1** | Quản lý *(P5)* | Mở menu **Kiểm kê kho** → **`Mới`** → chọn Kho, Vị trí, **2 người đếm khác nhau** (`counter_a`, `counter_b`), danh sách sản phẩm → bấm **Gửi kế hoạch**. | Sinh phiên kiểm kê `KK...`. Chặn Apply sớm trước khi đếm. |
| **5.2** | Thủ kho *(P4)* | Bấm **Bắt đầu kiểm đếm (Chốt tồn)** tại giờ G. | Hệ thống chụp số **tồn sổ sách (`cutoff_qty`)** và thời điểm chốt. |
| **5.3** | 2 Người đếm độc lập | Mỗi người đăng nhập tài khoản riêng, nhập số lượng đếm được vào bảng riêng của mình → bấm **Gửi kết quả đếm**. | Nếu khớp nhau → tính `agreed_qty` và `difference = agreed_qty - cutoff_qty`. Giữ nguyên 2 bản ghi đếm riêng (không gộp). |
| **5.4** | Thủ kho *(P4)* | Nếu có lệch: thử bấm **Lập báo cáo kiểm kê** khi bỏ trống giải trình (bị chặn) → nhập **Giải trình chênh lệch** → bấm **Lập báo cáo kiểm kê** → in **Biên bản kiểm kê PDF**. | Thủ kho bị chặn tự bấm **Duyệt**. |
| **5.5** | Quản lý *(P5)* | Xem báo cáo PDF & giải trình → bấm **Duyệt** → bấm **Áp dụng điều chỉnh**. | Tồn kho thực tế tại vị trí cập nhật đúng bằng số đếm (`agreed_qty`). |

---

## 8. Quy trình 6 — Kế toán (FI-AR & FI-AP)

> **Vòng đời chuẩn trên Odoo 18 Community:** **`draft` → `posted` → `in_payment` (treo TK trung gian `1131`/`1132`) → `paid` (sau khi Kế toán đối soát quỹ / sao kê ngân hàng)**.

### 8A. Kế toán Phải thu (FI-AR — Thanh toán trả phòng)

| Bước | Vai trò | Thao tác chi tiết | Định khoản / Trạng thái |
| :---: | :--- | :--- | :--- |
| **6A.1** | Lễ tân *(P2)* | Từ phiếu thuê `TH26-...` đã Check-out ở QT1, bấm smart button **`Hóa đơn`** để mở **Hóa đơn bán nháp**. | Trạng thái **`draft`** (tự sinh lúc check-out, **không** tự `posted`). Nếu thêm phụ phí lúc hóa đơn còn `draft`, dòng hóa đơn tự đồng bộ; sau khi `posted` sẽ bị khóa sửa phụ phí. |
| **6A.2** | Lễ tân *(P2)* | Kiểm tra số tiền với khách → bấm **`Xác nhận hóa đơn` (`Confirm`)**. | **`posted`**: `Dr 1311 / Cr 5111` (doanh thu thuần) + `Cr 33311` (thuế GTGT `10%` đã gồm giá). |
| **6A.3** | Lễ tân *(P2)* | Bấm **`Thu tiền (Register Payment)`** → chọn sổ **`CSH1` (Tiền mặt)** hoặc **`BNK1` (Chuyển khoản)**, thu đủ **100%** (thử nhập `30%` sẽ bị chặn!) → xác nhận. | Sinh `account.payment` (`state='in_process'`), bút toán `Dr 1131 / Cr 1311`. Hóa đơn chuyển **`in_payment`**. |
| **6A.4a** *(Tiền mặt)* | Lễ tân *(P2)* → Kế toán *(P6)* | **Lễ tân:** vào **`Quản Lý Nhà Nghỉ → Tài chính & Chốt ca → Bảng kê chốt ca / Nộp quỹ`** → **`Mới`** → bấm **`Tải khoản thu tiền mặt`** → kiểm tra tiền thực nộp → bấm **`Nộp quỹ cho Kế toán`** (mã `CQ/2026/XXXX`).<br>*(Thử để Lễ tân bấm `Xác nhận nhận quỹ & Đối soát` → bị chặn SoD!)*<br>**Kế toán:** mở `CQ/2026/XXXX` → bấm **`Xác nhận nhận quỹ & Đối soát`**. | `Dr 111 / Cr 1131` (đối trừ `1131`).<br>Payment → **`paid`**, Hóa đơn → **`paid`**, Bảng kê → **`Đã đối soát quỹ`**. |
| **6A.4b** *(Chuyển khoản)* | Kế toán *(P6)* | Vào **`Kế toán nhà nghỉ → Đối soát Quỹ & Ngân hàng`** → tích chọn các khoản thu `BNK1` đang `in_process` → bấm **`Đối soát sao kê đã chọn`** → nhập **Ngày sao kê** & **Số sao kê** → bấm **`Xác nhận đối soát sao kê`**. | `Dr 112 / Cr 1131` (đối trừ `1131`).<br>Payment → **`paid`**, Hóa đơn → **`paid`**. |

### 8B. Kế toán Phải trả (FI-AP — 3-Way Matching & SoD Duyệt chi)

*(Áp dụng bắt buộc cho **toàn bộ Hóa đơn NCC (`in_invoice`)**, gồm cả PO từ PR lẫn PO chuẩn.)*

| Bước | Vai trò | Thao tác chi tiết | Định khoản / Chốt chặn SoD |
| :---: | :--- | :--- | :--- |
| **6B.1** | Kế toán *(P6)* | Mở PO `P00xxx` từ QT2–QT3 → bấm **`Create Bill`** → nhập **Bill Reference** (số hóa đơn NCC) & **Bill Date**. | Draft Vendor Bill (`state='draft'`, `to_match`). |
| **6B.2** | Kế toán *(P6)* | ***(Test sai lệch 3-Way Matching)*** Cố tình sửa đơn giá sai (vd `50.000 → 48.000`) → bấm **`Đối chiếu ba chứng từ`** → thử bấm **`Confirm`**. | Chuyển **`Sai lệch - Chờ NCC xử lý` (`mismatch`)**. **Chặn `Confirm`**! *(Nếu NCC hủy giao dịch: bấm **`Cancel`** để chuyển Bill sang `cancel`.)* |
| **6B.3** | Kế toán *(P6)* | Sửa lại đúng đơn giá (`50.000`) → stage tự reset về **`Chờ đối chiếu 3 chiều` (`to_match`)** → bấm **`Đối chiếu ba chứng từ`** lần nữa → bấm **`Confirm`**. | **`matched`** → **`posted`**: `Dr 632/Kho + Dr 1331 / Cr 3311`. |
| **6B.4** | Kế toán *(P6)* | ***(Test SoD)*** Thử thanh toán trước khi Quản lý duyệt chi → bấm **`Lập đề nghị chi`** → thử tự duyệt chi. | • Nút `Pay` bị ẩn và Backend **chặn `UserError`** nếu gọi `Register Payment` khi chưa duyệt.<br>• Stage chuyển **`requested`** (đã tắt hoàn toàn `auto_approve`).<br>• Kế toán bị **chặn `AccessError`** nếu tự duyệt chi. |
| **6B.5** | Quản lý *(P5)* | Vào **`Kế toán nhà nghỉ → Đề nghị duyệt chi (AP)`** → mở Bill đang `requested`:<br>• **Test từ chối:** bỏ trống ghi chú bấm **`Từ chối đề nghị chi`** (bị chặn) → nhập lý do → từ chối (`rejected`) → Kế toán gửi lại.<br>• **Duyệt:** bấm **`Duyệt đề nghị chi`**. | Chuyển **`approved`** (lưu *Người duyệt chi* & thời gian duyệt; Quản lý cũng không tự duyệt phiếu do chính mình lập). |
| **6B.6** | Kế toán *(P6)* | Mở Bill đã `approved` → bấm **`Pay` (`Register Payment`)** trên sổ **`BNK1`** → xác nhận. | Sinh Phiếu chi `Dr 3311 / Cr 1132`. Bill chuyển **`in_payment`** (`stage = in_payment`). |
| **6B.7** | Kế toán *(P6)* | Vào **`Kế toán nhà nghỉ → Đối soát Quỹ & Ngân hàng`** → chọn phiếu chi NCC vừa tạo → bấm **`Đối soát sao kê đã chọn`** → nhập số sao kê → **`Xác nhận đối soát sao kê`**. | `Dr 1132 / Cr 112` (đối trừ `1132`).<br>Payment → **`paid`**, Bill → **`payment_state = paid`**, `stage = paid`. |

---

## 9. Chạy kiểm thử tự động & xử lý sự cố nhanh

### 9.1. Chạy toàn bộ 6 quy trình tự động (chế độ an toàn rollback)
Nhóm trưởng chạy trên VPS (hoặc qua SSH):
```bash
./scripts/run_5_processes.sh all
```
Mặc định chạy `PROCESS_COMMIT=0` (tự động rollback toàn bộ, **không** để lại dữ liệu rác trong `neondb`), kết quả chuẩn phải đạt **`Đạt: 6/6`**.

### 9.2. Xử lý sự cố tức thời khi demo
| Tình huống | Cách xử lý trong 10 giây |
| :--- | :--- |
| Giao diện cũ / thiếu ảnh | Bấm **`Ctrl + Shift + R`**, kiểm tra đúng URL **`https://70-153-136-111.sslip.io/vi`**. |
| Không thấy nút nghiệp vụ trên header | Kiểm tra đang ở đúng **Profile vai trò** (nhiều nút bị ẩn đúng phân quyền RBAC/SoD). |
| Lễ tân không thấy nút `Pay` trên Hóa đơn NCC | Đúng thiết kế! Lễ tân chỉ xem và thao tác trên **`out_invoice`** (hóa đơn bán phòng). |
| Kế toán không thấy nút `Pay` trên Vendor Bill | Kiểm tra tab **`Đối chiếu 3 chiều & Duyệt chi`**: Bill phải đạt trạng thái **`Đã duyệt chi` (`approved`)** từ Quản lý. |
| Không đối soát được bảng kê chốt ca tiền mặt | Kiểm tra **Tiền mặt thực nộp** khớp **Tổng theo hệ thống** và đang đăng nhập đúng tài khoản **Kế toán** (`demo.ketoan@hoaphuong.invalid`). |

---

## 10. Bộ câu hỏi Q&A phản biện thường gặp

1. **Tại sao hóa đơn không nhảy thẳng sang `paid` khi bấm `Register Payment`?**
   - Hệ thống cấu hình tài khoản trung gian VAS **`1131` (Outstanding Receipts)** & **`1132` (Outstanding Payments)** và bật trạng thái chuẩn `'in_payment'` trên Odoo 18 Community. Tiền thu tại quầy hoặc ủy nhiệm chi phải chờ Kế toán đối soát bảng kê chốt ca / sao kê ngân hàng mới được ghi nhận `paid`.
2. **Tại sao Odoo 18 Community lại có màn hình Đối soát Quỹ & Ngân hàng riêng?**
   - Widget đối soát ngân hàng tự động chỉ có ở bản Enterprise. Nhóm tự xây `homestay.cash.handover` (cho chốt ca tiền mặt của Lễ tân) và `homestay.reconciliation.wizard` (đối soát sao kê `account.bank.statement.line` và `.reconcile()` trực tiếp lên dòng `1131`/`1132` chuẩn kế toán).
3. **Nếu Kế toán cố tình gọi API/RPC bỏ qua giao diện để `Register Payment` Vendor Bill chưa duyệt thì sao?**
   - Chốt chặn SoD được đặt ở **4 lớp Backend** (`action_register_payment`, `account.payment.register._create_payments`, `account.partial.reconcile.create`, `account.payment.create/write`) nên mọi hành vi vượt quyền đều bị chặn bằng `UserError`/`AccessError`.
4. **Tại sao không bắt đặt cọc 30% trước khi Check-in?**
   - Theo nghiệp vụ FI-AR mới của hệ thống, khách thanh toán **100%** tiền phòng + toàn bộ phụ phí phát sinh (minibar, quá giờ, hư hỏng) tại bước Check-out trên Hóa đơn bán chính thức, đảm bảo số liệu kế toán và doanh thu chính xác một lần duy nhất.
