# MotelHub / Hoa Phượng (Pentabug) — Odoo 18 Community ERP

Hệ thống Quản lý Nhà nghỉ triển khai trên **Odoo 18.0 Community** (**HTTPS:** `https://70-153-136-111.sslip.io` | HTTP dự phòng: `http://70.153.136.111:8069`), PostgreSQL 18 (`neondb`), Nginx + Caddy reverse proxy (Let's Encrypt TLS-ALPN-01 tự gia hạn qua cổng `443`). Công ty vận hành chính: **Pentabug** (`res.company` ID `3`, VND, hệ thống tài khoản Việt Nam `l10n_vn` TT200).

## 1. Cấu trúc Custom Addons
| Addon | Version | Vai trò chính |
| :--- | :--- | :--- |
| `homestay_booking` | `18.0.1.6.0` | Quản lý phòng, đặt phòng, QT-01/02/04/05/06, trạng thái `to_clean`/`cleaning`, checklist housekeeping và ân hạn thuê giờ 15 phút. |
| `homestay_website_booking` | `18.0.1.3.0` | Website đặt phòng OTA công khai (`/`, `/dat-phong`, `/dat-phong/phong/<id>`, `/web/signup`) và nhãn trạng thái khách hàng đồng bộ. |
| `homestay_account` | `18.0.2.1.0` | **Phân hệ FI-AR**: tạo Draft Customer Invoice khi check-out, rà soát rồi Confirm/thu tiền; tự hoàn tất phiếu khi hóa đơn đủ điều kiện và phòng đã dọn; quyền AR tối thiểu cho Lễ tân, Bảng kê nộp quỹ và đối soát trên Odoo 18 Community. |
| `homestay_roles` | `18.0.1.0.0` | Kế thừa nhóm quyền chuẩn Odoo (`stock`, `purchase`, `account`). |
| `homestay_inventory_ops` | `18.0.1.2.0` | Yêu cầu mua hàng, xuất kho, kiểm hàng, kiểm kê và **Phân hệ FI-AP**: đối chiếu 3 chiều (PO – Receipt – Bill), chặn Confirm khi chưa khớp, duyệt chi SoD và đối soát thanh toán NCC. |

## 2. Cấu hình Kế toán VAS (`Pentabug` ID `3`)
Script cấu hình idempotent: [`scripts/setup_fi_ar_ap_pentabug.py`](scripts/setup_fi_ar_ap_pentabug.py).

- **Tài khoản chính:**
  - `111`: Tiền mặt (`CSH1` default)
  - `112`: Tiền gửi ngân hàng (`BNK1` default)
  - `1121`: Bank Suspense Account
  - `1131`: **Outstanding Receipts** (TK trung gian thu tiền, `reconcile=True`) — gắn trên `inbound_payment_method_line_ids` của `CSH1` & `BNK1`
  - `1132`: **Outstanding Payments** (TK trung gian chi tiền, `reconcile=True`) — gắn trên `outbound_payment_method_line_ids` của `CSH1` & `BNK1`
  - `1311`: Phải thu khách hàng ngắn hạn
  - `1331`: Thuế GTGT được khấu trừ (đầu vào)
  - `3311`: Phải trả nhà cung cấp ngắn hạn
  - `33311`: Thuế GTGT đầu ra phải nộp
  - `5111`: Doanh thu bán hàng và cung cấp dịch vụ lưu trú (default sổ `INV` và sản phẩm phòng/phụ phí)
- **Thuế GTGT đầu ra:** `10% GTGT (Đã gồm thuế)` (`price_include=True`, repartition TK `33311`) — đảm bảo tổng tiền khách trả khớp 100% giá niêm yết trên phiếu thuê trong khi sổ cái tách đúng `Dr 1311 / Cr 5111 + Cr 33311`.
- **Tách trạng thái `in_payment` và `paid` trên Odoo 18 Community:** `homestay_account` override `AccountMove._get_invoice_in_payment_state()` trả về `'in_payment'` kết hợp TK trung gian `1131`/`1132` → vòng đời chứng từ chuẩn `draft → posted → in_payment → paid`.

## 3. Hai luồng Kế toán Độc lập (FI-AR & FI-AP)

### Luồng 1: Kế toán Phải thu (`FI-AR` — Thanh toán trả phòng)
*(Đã gỡ bỏ ràng buộc đặt cọc 30% trước Check-in; vẫn giữ bắt buộc CCCD/Hộ chiếu theo QT-04.)*
1. **Lễ tân** chốt phụ phí (minibar, quá giờ, bồi thường hư hỏng) trước/lúc trả phòng.
2. **Odoo** tự động sinh **Draft Customer Invoice** (`state='draft'`, **tuyệt đối không tự `action_post()`**); tự đồng bộ phụ phí nếu hóa đơn còn `draft`.
3. **Lễ tân** kiểm tra và bấm **Confirm** (`draft → posted`) → hạch toán `Dr 1311 / Cr 5111 + Cr 33311`.
4. **Lễ tân** thu đủ **100%** (chặn trả thiếu) qua **Register Payment** (`CSH1` hoặc `BNK1`) → sinh `account.payment` (`state='in_process'`), bút toán `Dr 1131 / Cr 1311`, hóa đơn chuyển **`in_payment`**.
5. **Nhánh Tiền mặt:** Lễ tân lập **Bảng kê chốt ca / Phiếu nộp quỹ** (`homestay.cash.handover`, menu *Tài chính & Chốt ca*), nạp các khoản thu tiền mặt trong ca và nộp cho Kế toán.
   **Nhánh Chuyển khoản:** Chuyển thẳng sang đối soát sao kê ngân hàng.
6. **Kế toán** xác nhận nhận quỹ trên bảng kê chốt ca hoặc dùng **Đối soát Quỹ & Ngân hàng** (`homestay.reconciliation.wizard`) → sinh sao kê `Dr 111/112 / Cr 1131` và đối trừ `1131` → hóa đơn chuyển **`in_payment → paid`**.
7. Phiếu thuê chỉ tự chuyển `checkout → done` khi công việc dọn phòng đã hoàn tất và hóa đơn đã `posted`, số dư phải thu bằng 0 (`in_payment` hoặc `paid`). Check-out đưa phòng sang `to_clean`; bắt đầu checklist chuyển sang `cleaning`; hoàn tất checklist mới mở lại phòng nếu không có sự cố chặn.

### Luồng 2: Kế toán Phải trả (`FI-AP` — Hóa đơn & Thanh toán NCC)
*(Áp dụng bắt buộc cho toàn bộ `account.move` loại `in_invoice`, bao gồm cả PO từ PR lẫn PO chuẩn.)*
1. **Kế toán** tạo *Draft Vendor Bill* từ PO (`purchase.order`).
2. **Kế toán** bấm **Đối chiếu ba chứng từ** (`3-Way Matching`: PO – Phiếu nhập kho – Hóa đơn). Mọi chỉnh sửa trên Draft Bill tự reset trạng thái về `to_match`.
3. Sai lệch → sửa Draft Bill rồi đối chiếu lại, hoặc **Cancel** nếu hủy giao dịch / trả hàng.
   **Chặn `Confirm` (`action_post()`)** nếu Bill chưa đạt trạng thái `matched`.
4. **Kế toán** bấm **Confirm** (`draft → posted`) → hạch toán `Dr Chi phí/Kho + Dr 1331 / Cr 3311`.
5. **Kế toán** lập **Đề nghị chi** (`requested` — đã tắt hoàn toàn `auto_approve`).
6. **Quản lý** xem xét tại menu *Kế toán nhà nghỉ → Đề nghị duyệt chi (AP)*:
   - **Từ chối:** bắt buộc nhập lý do (`rejected`), trả về Kế toán.
   - **Phê duyệt:** mở khóa (`approved`).
7. **Kế toán** bấm **Register Payment** → sinh Phiếu chi (`Dr 3311 / Cr 1132`), Bill chuyển **`in_payment`**.
   **Chốt chặn SoD Backend:** chặn `Register Payment` ở cả `action_register_payment`, `account.payment.register._create_payments`, `account.partial.reconcile`, và `account.payment` nếu Bill chưa được Quản lý phê duyệt chi.
8. **Kế toán** đối soát sao kê ngân hàng/quỹ (`Dr 1132 / Cr 112/111`) → Bill chuyển **`in_payment → paid`**.

## 4. Phân quyền & Kiểm soát nội bộ (SoD)
| Chức năng | Lễ tân | Kế toán | Quản lý |
| :--- | :---: | :---: | :---: |
| Xem / Confirm / Register Payment 100% Hóa đơn bán (`out_invoice`) | ✅ | ✅ | ✅ |
| Lập & nộp Bảng kê chốt ca tiền mặt (`homestay.cash.handover`) | ✅ | ❌ | ✅ |
| Xem / sửa Hóa đơn NCC (`in_invoice`), bút toán tổng hợp | ❌ | ✅ | ✅ |
| Đối chiếu 3 chiều & Lập đề nghị chi (`in_invoice`) | ❌ | ✅ | ❌ |
| Duyệt / Từ chối đề nghị chi (SoD: khác người lập) | ❌ | ❌ | ✅ |
| Chi tiền NCC (`Register Payment` sau khi đã duyệt) | ❌ | ✅ | ❌ |
| Đối soát Quỹ / Ngân hàng (`in_payment → paid`) | ❌ | ✅ | ❌ |

## 5. Vận hành trên VPS (`70.153.136.111`)
- Backup DB & filestore: `bash ~/odoo-motel/scripts/backup_vps.sh`
- Nâng cấp module (luôn dùng `--no-http --stop-after-init` kèm cờ DB):
  ```bash
  docker exec odoo-motel-web-1 sh -c 'odoo -c /etc/odoo/odoo.conf --no-http --stop-after-init -d neondb --db_host="$HOST" --db_port="$PORT" --db_user="$USER" --db_password="$PASSWORD" -u homestay_booking,homestay_roles,homestay_account,homestay_inventory_ops,homestay_website_booking'
  ```
- Không bao giờ chạy `docker compose down -v`.
