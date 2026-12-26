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

## 3. Liên kết Kiểm kho ↔ Kế toán (`homestay_inventory_ops` `18.0.1.5.0`)

*Cập nhật: 2026-12-27 (triển khai & kiểm thử rollback-only trên VPS `70.153.136.111` / DB `neondb`).*

1. **Chế độ định giá kho thực tế & Phương án hạch toán chênh lệch:**
   - Toàn bộ nhóm sản phẩm trên DB live `neondb` (Công ty `Pentabug`, kể cả `HP-NUOC`, `HP-KHAN`, `HP-VESINH`) đang dùng **`manual_periodic`** (`standard` cost method).
   - Trên mỗi dòng kiểm kho (`homestay.inventory.count.line`), hệ thống chốt cứng **`unit_cost`** từ `standard_price` tại thời điểm chốt tồn/báo cáo (không trôi theo biến động giá vốn về sau) và tính **`difference_value = difference * unit_cost`**.
   - Trên đầu phiếu (`homestay.inventory.count`), tổng hợp **`surplus_value`**, **`shortage_value`**, **`net_difference_value`** (VNĐ) và hiển thị Smart Button dẫn tới `stock.move` (`move_count`) và `account.move` (`account_move_count`).
   - **Tạo bút toán điều chỉnh nháp (`draft`):** Với các phiên đã `done`, có chênh lệch giá trị và chưa tự sinh bút toán định giá kho tự động, Kế toán bấm **`Tạo bút toán điều chỉnh (Nháp)`** trên sổ `STJ` (hoặc `MISC`):
     - Kiểm kê **thiếu**: Nợ **`TK 632`** (fallback `13811`/`1381`/`6428`) / Có **`TK 156`** (fallback `152`/`155`).
     - Kiểm kê **thừa**: Nợ **`TK 156`** / Có **`TK 711`** (fallback `33811`/`3381`).
     - **Không tự động `action_post()`** để Kế toán rà soát và tự xác nhận.
   - Sau khi kiểm tra chứng từ, Kế toán bấm **`Xác nhận đã đối chiếu Kế toán`** (`accountant_review_state`: `pending → reviewed`, lưu người & thời điểm đối chiếu).
2. **Phân quyền Kế toán & Bảo mật đếm mù (Blind Count / SoD):**
   - Menu mới: **`Kế toán nhà nghỉ → Đối chiếu kiểm kho`** (lọc sẵn phiên có chênh lệch `has_difference = True`).
   - `group_homestay_accountant` chỉ có quyền **đọc (`1,0,0,0`)** trên `homestay.inventory.count`, `line_ids`, `entry_ids` (chỉ bản ghi đã `released = True`), `stock.warehouse` và `stock.move` gắn `homestay_inventory_count_id`; **bị ẩn hoàn toàn** các phiên ở trạng thái `draft`, `planned`, `counting` và bị chặn sửa/duyệt/áp dụng điều chỉnh kho.
   - **Tách nhiệm vụ Người đếm ↔ Người duyệt (`_check_counter_not_approver`):** Chặn cứng `counter_a_id` / `counter_b_id` tự bấm `action_approve()`, `action_reject()` hoặc `action_apply()` cho chính phiên mình đếm kể cả khi user có nhóm `group_homestay_manager`.
   - **Thông báo khóa tồn thân thiện khi `counting`:** Khi Lễ tân xuất Minibar hoặc Thủ kho nhập/xuất hoặc chỉnh tay `stock.quant` trong phạm vi đang đếm, hệ thống báo rõ mã phiên, tên sản phẩm, vị trí (`HP3/Stock` / `HP3/Minibar`) và hướng dẫn chờ hoàn tất đếm mù.
3. **Danh sách tài khoản có nhóm `group_inventory_counter` trên `neondb`:**
   - Tài khoản vận hành demo (được cấp tự động qua migration `18.0.1.5.0/post-migrate.py`):
     - `demo.letan@hoaphuong.invalid` (`uid=45`, `[DEMO] Lễ tân`)
     - `demo.buongphong@hoaphuong.invalid` (`uid=46`, `[DEMO] Buồng phòng`)
     - `demo.kythuat@hoaphuong.invalid` (`uid=50`, `[DEMO] Kỹ thuật`)
   - Tài khoản kiểm đếm seed sẵn: `seed.counter1@hoaphuong.example` (`uid=66`), `seed.counter2@hoaphuong.example` (`uid=67`).
   - *Không cấp* cho `Quản lý`, `Thủ kho`, `Kế toán` để giữ tách nhiệm vụ rõ ràng.
4. **Kết quả kiểm thử liên luồng Kiểm kho ↔ Kế toán (`2026-12-27`, rollback-only):**
   - **Backup trước nâng cấp:** `~/backups/neondb_pre_count_acct_20261226_171830.dump` (`7.0M`).
   - **Backfill dữ liệu cũ:** `KK26-00022` (`HP-NUOC`: `cutoff=236`, `agreed=235`, `diff=-1`, `unit_cost=5,000`, `difference_value=-5,000 ₫`, `can_create_adjustment_entry=True`).
   - **Baseline & After Rollback:** `homestay_inventory_count=3`, `line=9`, `entry=6`, `stock_move=46`, `account_move=150`, `res_users=15` → **0 bản ghi tồn dư**, **0 lỗi log mới**.
