# Quy trình Kế toán & Tài chính (FI-AR & FI-AP) — MotelHub / Pentabug ERP

*Cập nhật lần cuối: 2026-12-26 (triển khai & kiểm thử rollback-only trên VPS `70.153.136.111` / DB `neondb`).*

## 1. Tổng quan cơ chế đang vận hành trên server

1. **FI-AR — Check-out & Thanh toán trả phòng:**
   - Check-out (`action_checkout`) tự động tạo Hóa đơn bán ở trạng thái **`draft`** (`_create_draft_checkout_invoice`), **tuyệt đối không tự gọi `action_post()`**.
   - Lễ tân rà soát và bấm **Confirm** (`posted`), sau đó thu đủ 100% tiền mặt (`CSH1`) hoặc chuyển khoản (`BNK1`) → hóa đơn chuyển sang **`in_payment`** (treo tài khoản trung gian `1131`/`1132`).
   - Dọn phòng bắt buộc hoàn thành đủ **4/4 checklist** (`checklist_bed`, `checklist_bathroom`, `checklist_amenities`, `checklist_equipment`); khi hoàn thành dọn phòng và đã thanh toán/đối soát, hệ thống tự động gọi **`_try_auto_done()`** để chuyển phiếu thuê sang `done` (gọi lại `action_done()` an toàn idempotent).
2. **Bảng kê chốt ca / Nộp quỹ tiền mặt (`homestay.cash.handover`):**
   - Mặc định Lễ tân chỉ nạp các khoản thu tiền mặt `in_process` do **chính Lễ tân lập ca tạo** (`create_uid == receptionist_id`), tránh gom nhầm tiền của nhân viên khác.
   - Tùy chọn **`include_all_cashiers` (Gom toàn bộ sổ quỹ)** chỉ cho phép **Quản lý hoặc Kế toán** bật; Lễ tân thuần bị chặn (`AccessError`).
   - Tự động tính và hiển thị cảnh báo **`prior_unsettled_count` / `prior_unsettled_amount`** nếu còn khoản thu tiền mặt tồn đọng từ các ca/ngày trước chưa bàn giao.
   - Khi có **chênh lệch quỹ** (`actual_amount != expected_amount`): bắt buộc nhập **`discrepancy_note`** trước khi nộp; Kế toán/Quản lý có thể **Xác nhận nhận quỹ & Đối soát** (ghi nhận rõ chênh lệch + giải trình vào Chatter) hoặc bấm **Trả lại Lễ tân kiểm tra** (`action_return_to_draft`). Lễ tân không được tự xác nhận đối soát quỹ.
3. **FI-AP — Đối chiếu 3 chiều, Thuế GTGT đầu vào (`TK 1331`) & Duyệt chi SoD:**
   - Các vật tư mua vào đang hoạt động trên `Pentabug` (`HP-NUOC`, `HP-KHAN`, `HP-VESINH`) đã gắn **thuế mua vào 10%** (`account.tax` ID `18`) trỏ đúng **`TK 1331`** (`account_id = 289`).
   - Khôi phục đầy đủ luồng bắt buộc **SoD** trên `vendor_bill.py` & `bpmn_views.xml` (đồng thời giữ nguyên `_compute_payment_state()` auto-sync từ hotfix server):
     `to_match → matched → requested → approved / rejected → in_payment → paid`.
   - Chặn `action_post()` nếu chưa khớp 3 chiều; chặn `Register Payment` nếu chưa được Quản lý duyệt chi (`approved`); chặn Kế toán tự duyệt chi (`AccessError`); Quản lý từ chối bắt buộc nhập lý do (`UserError`).
4. **Phân quyền Lễ tân thuần (ACL & Record Rules FI-AR):**
   - Đọc/tạo/sửa trên `account.move` giới hạn đúng phạm vi Hóa đơn bán (`out_invoice`) và bút toán thu KH (`inbound`).
   - Bị chặn tạo `in_invoice`, `entry` và bị chặn **`unlink`** (xóa chứng từ).

## 2. Kết quả kiểm thử Rollback-Only trên VPS (`2026-12-26`)

- **Backup DB trước nâng cấp:** `~/backups/neondb_pre_fi_upgrade_20261226_152208.dump` (`7.0M`).
- **Baseline & After (`neondb`):** `account_move=147`, `account_payment=56`, `homestay_booking=15`, `homestay_cash_handover=1`, `homestay_housekeeping=13` → **0 bản ghi tồn dư**.

| Ca kiểm thử | Kết quả | Chi tiết xác minh |
|---|---|---|
| FI-AR Check-out tạo hóa đơn nháp | **PASS** | `state = draft`, `400,000 ₫` |
| FI-AR Tiền mặt + lọc theo người tạo | **PASS** | Chặn Lễ tân bật `include_all_cashiers`; chỉ nạp `PCSH1/2026/00025` của chính Lễ tân |
| Cảnh báo khoản thu tồn ca trước | **PASS** | Phát hiện đúng `1 khoản (350,000 ₫)` từ ngày hôm trước |
| Chênh lệch quỹ & Trả lại Lễ tân | **PASS** | Thiếu giải trình bị chặn; chặn Lễ tân tự đối soát; Kế toán `action_return_to_draft` OK; nộp lại & đối soát `CQ/2026/0010` → `paid` |
| Checklist 4/4 & `_try_auto_done()` | **PASS** | Thiếu checklist bị chặn (`UserError`); đủ 4/4 tự động `done`, gọi lại `action_done()` idempotent |
| FI-AR Chuyển khoản (`BNK1`) | **PASS** | `PBNK1/2026/00034` → `homestay.reconciliation.wizard` → `INV/2026/00034` `paid` → tự động `done` |
| FI-AP 3-Way Matching + `TK 1331` | **PASS** | Sai lệch giá (`4,900 vs 5,000`) chặn Confirm; khớp `BILL/2026/12/0003` hạch toán **Nợ `1331` = `5,000 ₫`**, **Có `3311` = `55,000 ₫`** |
| FI-AP SoD Từ chối & Duyệt chi | **PASS** | Chặn `Register Payment` trước duyệt; chặn Kế toán tự duyệt; chặn Quản lý từ chối thiếu lý do; từ chối có lý do → `rejected` → gửi lại → duyệt → `in_payment` → đối soát NH → `paid` |
| ACL Lễ tân thuần (`out_invoice` scope) | **PASS** | Thêm `homestay.service.line` OK; tạo `out_invoice` OK; chặn `in_invoice`, `entry`, `unlink` |
| Log `odoo-motel-web-1` sau nâng cấp & test | **PASS** | `0` `ERROR`/`CRITICAL`/`Traceback` mới |

*(Lưu ý phụ: trước lúc nâng cấp hoàn tất lúc `15:23`, log cũ ghi nhận lỗi `TypeError: inconsistent models in: res.partner() - res.users(46,)` trên một HTTP request không liên quan đến đợt upgrade/test FI; sau restart và suốt quá trình kiểm thử không phát sinh lỗi mới.)*
