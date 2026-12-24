# Bộ script 5 quy trình ERP — Pentabug / Hoa Phượng (Odoo 18)

Thư mục này đóng gói 5 quy trình nghiệp vụ cốt lõi thành các script độc lập, chạy qua `odoo shell`.
Mặc định chạy ở chế độ **an toàn (`savepoint` + `rollback`)** — kiểm chứng đầy đủ luồng chính và chốt chặn nghiệp vụ mà **không tạo rác database**.

## Danh sách file

| File | Quy trình | Phạm vi & chốt chặn kiểm tra |
| :--- | :--- | :--- |
| `_common.py` | Dùng chung | Ngữ cảnh công ty `Pentabug` (VND), 6 vai trò demo, kho, sổ nhật ký và các helper |
| `01_ban_hang.py` | **01 — Bán hàng** | Đặt phòng → Xác nhận → Cọc & dịch vụ → **QT-04** (chặn thiếu CCCD) → Check-in → Check-out → Checklist dọn phòng 4 mục → **QT-05** (chặn hủy thiếu lý do) |
| `02_mua_hang.py` | **02 — Mua hàng** | YCMH (`PR`) → chặn người lập tự xác nhận → trả sửa giữ mã PR → gửi lại → chặn Thủ kho duyệt → Quản lý duyệt → lập RFQ (chặn trùng) → PO → nhánh từ chối |
| `03_nhap_kho.py` | **03 — Nhập kho** | Chặn Validate chưa kiểm hàng → giao 4/đạt 0 (`rejected`) → giao 5/đạt 4 + sinh Backorder 6 → hoàn tất Backorder (+10 tồn) |
| `04_xuat_kho.py` | **04 — Xuất kho** | Chặn vượt định mức → trả sửa → xuất đủ (chặn Validate trước ký nhận & Thủ kho ký thay) → 3 nhánh thiếu hàng: xuất 1 phần / chờ mua bù (tự sinh PR → nhập → xuất) / hủy |
| `05_ke_toan.py` | **05 — Kế toán** | **5A Phải thu (AR)**: xuất hóa đơn từ booking, đối soát cọc 300k (chặn trùng), thu nốt 100k → `settled`. **5B Phải trả (AP)**: đối chiếu 3 chứng từ (chặn sai giá 4.900 vs 5.000), chặn chi trước duyệt, chặn Kế toán tự duyệt, Quản lý duyệt → chi tiền (`paid`) |

## Cách chạy

```bash
# Chạy toàn bộ 5 quy trình trên VPS (an toàn, rollback)
./scripts/run_5_processes.sh all

# Chạy riêng từng quy trình (01 | 02 | 03 | 04 | 05)
./scripts/run_5_processes.sh 01
./scripts/run_5_processes.sh 03

# Chạy trên container local
./scripts/run_5_processes.sh all --local

# Lưu dữ liệu thật vào DB (chỉ dùng khi muốn tạo dữ liệu demo)
./scripts/run_5_processes.sh all --commit
```

## Biến môi trường tùy chọn
- `VPS_HOST` (mặc định `azureuser@70.153.136.111`)
- `VPS_KEY` (mặc định `/home/kedora/SEM5/ERP/project/motelhub_key.pem`)
- `ODOO_CONTAINER` (mặc định `odoo-motel-web-1`)
