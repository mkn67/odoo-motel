# Báo cáo nâng cấp quy trình BPMN Pentabug IS336

## A. Tổng quan

Bản nâng cấp đưa năm quy trình mua hàng, nhập kho, xuất kho, xử lý thiếu hàng và kiểm kho trên Odoo 18 Community về cùng luồng chứng từ của chín sơ đồ BPMN. Kho dùng số lượng và dịch chuyển của Odoo. Kế toán tạo hóa đơn và thanh toán Odoo trên chứng từ đã đối chiếu và duyệt chi. Yêu cầu vật tư từ phiếu thuê, buồng phòng và khiếu nại vẫn đi qua luồng xuất kho.

Báo cáo IS336 mô tả kho, kế toán, phòng và các bộ phận cùng dùng dữ liệu quản lý trên Odoo 18 Community và PostgreSQL. Việc nối nguồn yêu cầu, chứng từ kho và hồ sơ đối chiếu phù hợp với phạm vi đó. Chín trang Draw.io quyết định chi tiết nghiệp vụ của bản nâng cấp. [Ma trận từng hoạt động và cổng quyết định](Ma-tran-doi-chieu-BPMN-IS336.md)

## B. Đối chiếu năm quy trình

| Quy trình | Yêu cầu BPMN | Trước khi sửa | Sau khi sửa | Ca kiểm thử |
| --- | --- | --- | --- | --- |
| Mua hàng | PR, thủ kho trả sửa, quản lý duyệt, RFQ/PO, hồ sơ nhập, đối chiếu và duyệt chi | Có PR → PO. Thiếu vòng trả sửa, hồ sơ nghiệm thu và duyệt chi | Giữ cùng mã PR khi sửa. PO sinh từ PR đã duyệt. Vendor Bill đối chiếu và giữ đề nghị chi trước khi kế toán thanh toán | MH-01 đến MH-03 |
| Nhập kho | Nhận đủ, nhận một phần, không có hàng đạt, theo dõi phần chờ | Receipt và Backorder chuẩn. Thiếu bước kiểm hàng bắt buộc | Biên bản ghi số giao, số đạt, số loại, số còn thiếu và xử lý NCC. Chỉ xác thực số đạt | NK-01, NK-02 |
| Xuất kho | Chờ kiểm tra, đủ tồn, phiếu WH/OUT/WH/INT, bàn giao rồi trừ kho | Gửi yêu cầu đã kiểm tồn tự động. Chưa xác nhận người nhận | Thủ kho xem định mức và tồn khả dụng, có vòng trả sửa. Người yêu cầu xác nhận số soạn trước Validate | XK-01, XK-02, RG-01 |
| Thiếu hàng | A xuất phần có. B chờ bù. C hủy | Thủ kho chọn. Có thể nối A sang mua bù | Người yêu cầu chọn. A đóng theo thực xuất. B có PR bù riêng và kiểm lại khi Receipt được xác thực. C hủy và nhả đặt trước chưa bàn giao | TH-01 đến TH-03 |
| Kiểm kho | Kế hoạch, chốt tồn, hai bảng đếm, đếm lại, giải trình, duyệt và Apply | Thao tác kiểm kê gốc, chưa có phiên và phê duyệt theo BPMN | Hai bảng riêng, giữ lượt cũ, so sánh với giờ chốt. Chỉ quản lý Apply. Biến động sau báo cáo trả về đối chiếu và duyệt lại | KK-01 đến KK-03 |

## C. Thay đổi nghiệp vụ

- **Thủ kho và quản lý mua hàng.** Thủ kho kiểm tra tồn, định mức nếu áp dụng và chuyển quản lý xem nhu cầu, dự toán. Quản lý duyệt hoặc từ chối. Quyết định, thời điểm và lý do lưu trên PR. Nhận xét trả sửa và thông báo từ chối giữ cùng hồ sơ.
- **Nhận hàng và đối chiếu.** Receipt giữ PO, số phiếu giao, ngày giao, số lượng và nhận xét theo dòng. Hàng không đạt trước khi nhập được ghi trong biên bản và phản hồi NCC. Với hàng đã nhập cần trả, dùng Return chuẩn của Odoo. Phần chờ dùng Backorder cùng PO.
- **Đề nghị chi và thanh toán.** So khớp NCC, công ty, tiền tệ, tham chiếu hóa đơn, từng dòng PO, số đã nhập đạt còn đủ điều kiện lập hóa đơn, giá, chiết khấu và thuế. Sai lệch cần phản hồi và đối chiếu lại. Kế toán lập đề nghị từ hóa đơn vào sổ. Quản lý khác người lập duyệt hoặc bác. Wizard, gắn thanh toán và đối soát công nợ đều có kiểm tra ở máy chủ trong phạm vi hóa đơn này. [Chính sách lập hóa đơn mua hàng của Odoo 18](https://www.odoo.com/documentation/18.0/applications/inventory_and_mrp/purchase/manage_deals/control_bills.html)
- **Xuất kho và nguồn phòng.** Kho soạn và giữ hàng từ vị trí đã duyệt. Người lập xem số soạn trên yêu cầu và xác nhận. Thủ kho Validate làm phát sinh Stock Move. Kỹ thuật vẫn mở yêu cầu từ khiếu nại được giao. Khiếu nại có yêu cầu vật tư mở cần hoàn tất bàn giao hoặc hủy yêu cầu trước khi giải quyết.
- **Kiểm kho.** Hàng thuộc phạm vi được chốt trong lúc hai người đếm. Các lượt gửi độc lập và lịch sử đếm lại được giữ. Sau khi thống nhất, nhập và xuất thường có thể tiếp tục. Mức điều chỉnh là số đếm thống nhất trừ tồn tại giờ chốt, áp dụng vào tồn mới sau khi rà biến động. Thủ kho lưu giải trình theo dòng. Người quản lý duyệt lại khi có dịch chuyển mới sau báo cáo. Chứng từ điều chỉnh dùng Stock Move chuẩn có mã phiên. [Physical Inventory của Odoo 18](https://www.odoo.com/documentation/18.0/applications/inventory_and_mrp/inventory/warehouses_storage/inventory_management/count_products.html)

## D. Thay đổi mã nguồn

| Nhóm | File và thành phần |
| --- | --- |
| Addon | `addons/homestay_inventory_ops` lên `18.0.1.2.0`. Các addon đặt phòng, website và kế toán nhà nghỉ tiếp tục được nạp cùng addon này |
| PR, xuất và tích hợp phòng | `models/purchase_request.py`, `models/stock_request.py`, `models/operations.py` |
| Nhập, thanh toán và kiểm kho | `models/receiving.py` mở rộng `stock.picking`, `stock.move`. `models/vendor_bill.py` mở rộng hóa đơn, dòng kế toán, wizard, thanh toán và đối soát. `models/inventory_count.py` thêm phiên, dòng phạm vi, bảng đếm và liên kết điều chỉnh chuẩn |
| Dữ liệu và giao diện | `data/ir_sequence.xml`, `views/purchase_request_views.xml`, `views/stock_request_views.xml`, `views/bpmn_views.xml`, `views/count_views.xml`. `__manifest__.py` và `models/__init__.py` nạp các phần mới |
| Phân quyền | `security/inventory_security.xml`, `security/count_security.xml`, `security/ir.model.access.csv`. Vai trò kiểm đếm và quy tắc theo công ty, người được phân công và trạng thái mở bảng |
| Nâng cấp dữ liệu | Cấu trúc mới được Odoo tạo khi nâng cấp module. Chứng từ mua và xuất đã tồn tại giữ chế độ cũ. RFQ mới sinh từ PR và yêu cầu xuất mới theo các chốt BPMN. Không cần cập nhật lại số lượng, giá hoặc trạng thái đã lưu |
| Kiểm thử và demo | `tests/test_inventory_ops.py`, `scripts/check_demo_flows.py`, `scripts/seed_pentabug_bpmn.py` |

## E. Kết quả kiểm thử

Odoo báo **25/25 test đạt, 0 lỗi** trên DB cài mới `pentabug_bpmn_final` với bốn addon kiểm tra. Sau chỉnh sửa cuối ở addon kho, chạy lại riêng addon đạt **8/8**. Các ca dùng người dùng, hàng hóa và giao dịch giả lập, chạy qua phương thức phục vụ các nút nghiệp vụ. Odoo rollback các bản ghi sinh trong suite.

| ID | Tình huống và chứng từ kiểm | Kỳ vọng kiểm | Kết quả thực tế |
| --- | --- | --- | --- |
| MH-01 | PR trả sửa, gửi lại, quản lý bác | Giữ mã PR và chặn RFQ khi bị bác | Đạt. Thủ kho không thể bác thay quản lý, mã PR được giữ và nút lập RFQ bị chặn |
| MH-02 | PR duyệt → RFQ → PO → WH/IN | Giữ liên kết, RFQ chỉ lập một lần | Đạt. Một PO từ PR, gọi lại nút lập RFQ bị chặn, Receipt từ PO |
| MH-03 | Vendor Bill sai giá, sau đó sửa và duyệt chi | Sai giá dừng lại, chặn chi trước duyệt | Đạt. Nhận sai giá 4.900 thay vì 5.000, đối chiếu lại thành công. Sau duyệt sinh một thanh toán, số dư về 0 trong DB test |
| NK-01 | PO 10 chai, Receipt nhận đủ 10 | Tồn tăng sau Validate | Đạt. Phiếu nhập hoàn tất sau biên bản, số đạt 10 |
| NK-02 | PO 10, đạt 0 rồi nhận đạt 4 và thêm 6 | Tồn lần lượt 0, 4 rồi 10 | Đạt. Backorder 6 giữ cùng PO và cần biên bản riêng |
| XK-01 | Yêu cầu 8 vượt định mức 5, sửa thành 3 | Trả sửa giữ phiếu, số mới hợp lệ | Đạt. Thủ kho bị chặn ở 8, xác nhận được sau khi người lập sửa còn 3 |
| XK-02 | Yêu cầu xuất đủ 6 sau soạn và xác nhận | Thiếu xác nhận thì không trừ tồn | Đạt. Sai người nhận và Validate sớm bị chặn. WH/INT thực xuất 6 |
| TH-01 | Có 4, yêu cầu 10, chọn xuất một phần | Xuất 4 và giữ yêu cầu gốc | Đạt. Thực xuất 4, yêu cầu 10 và không sinh PR mua bù |
| TH-02 | Chờ 6, tạo PR bù, Receipt từ PO nhập 6 | Một PR bù, kiểm lại sau nhập | Đạt. Lập mua bù lần hai không trùng. Sau nhập 6, phiếu chuyển đủ hàng rồi hoàn tất xuất |
| TH-03 | Tồn 0, người yêu cầu chọn hủy | Đóng phiếu với lý do | Đạt. Thủ kho bị chặn chọn thay. Yêu cầu ghi lý do và chuyển đã hủy |
| KK-01 | Hai người đếm 8 và 9, sau đó cùng đếm lại 8 | Kết quả kín, giữ hai lượt | Đạt. Người thứ hai chỉ thấy bảng của mình trước khi nộp. Hồ sơ giữ bốn dòng |
| KK-02 | Tồn chốt 10, đếm 8, nhập 5 sau báo cáo | Duyệt lại, tồn cuối 13 | Đạt. Apply trực tiếp bị chặn. Duyệt lại và Apply một lần tạo một Stock Move, tồn 13 |
| KK-03 | Đếm khớp tồn, hoặc quản lý bác đề xuất lệch | Không có điều chỉnh | Đạt. Phiên đóng không sinh Stock Move và giữ lý do bác, lịch kỳ sau |
| RG-01 | Khiếu nại kỹ thuật kèm yêu cầu vật tư | Chờ bàn giao mới giải quyết | Đạt. Giải quyết bị chặn trước khi xuất, nghiệp vụ giải quyết và đóng thành công sau bàn giao |
| RG-02 | Đặt phòng, trạng thái phòng, tiền cọc, thanh toán và website | Test nhà nghỉ tiếp tục đạt | Đạt trong suite 25/25 |
| MIG-01 | Cơ sở dữ liệu cũ giả lập → bản sao `pentabug_bpmn_upgrade` | Cùng mã, trạng thái, liên kết, tồn và số tiền | Đạt. `YCMH26-00002` → `P00002` → `WH/IN/00002`. Hóa đơn `BILL/2026/12/0001` vẫn posted 15,00. `YCXK26-00001` và `WH/INT/00001` vẫn done, tồn tại kho xuất 2 |
| MIG-02 | Bản sao của `pentabug_rehearsal_v2` trên DB cục bộ riêng | Giữ dữ liệu từ bản diễn tập sẵn có | Đạt. Sau nâng cấp vẫn có 2 PR, 2 PO, 7 phiếu kho, 4 yêu cầu xuất, 10 Stock Move hoàn tất, 7 bút toán vào sổ tổng 1.350.000, 12 phiếu thuê và 1 khiếu nại |
| UI-01 | DB `pentabug_bpmn_dev` và bảy vai trò mẫu | Web và menu theo vai trò nạp được | Đạt. HTTP 200 ở trang đăng nhập, bảy màn hình nạp theo tài khoản, menu kiểm kho thấy được ở bốn vai trò phụ trách |
| DEMO-01 | `scripts/check_demo_flows.py` trên `pentabug_bpmn_rehearsal_copy` | Bán phòng, mua và kho chạy được với cấu hình VND | Đạt 3/3. Bán phòng tổng 400.000 VND, còn 100.000 VND sau đối soát cọc. Mua hàng tăng tồn 2 và tạo hóa đơn nháp. Nhánh xuất một phần và chờ mua bù lưu đúng. Script rollback dữ liệu thử |

- **Lỗi ở các lần chạy trung gian đã sửa.** Chatter của phiếu và Backorder trên người dùng thiếu email, dữ liệu thử phòng thiếu mã và script diễn tập gắn cứng mã công ty. Các ca tương ứng chạy lại thành công.
- **Chưa chạy.** Thao tác thủ công hết năm quy trình trên trình duyệt, kịch bản lô/sê-ri và gói hàng, trả NCC cho hàng đã vào kho, các bước dùng kết nối ngân hàng. Các bước cần làm khi demo nằm ở phần G.
- **Bị chặn.** Không có ca bắt buộc trong suite Odoo bị chặn. Trình diễn giao dịch thật cần hạ tầng của nhóm.

## F. Chạy trên máy cục bộ

Các lệnh dưới đây chạy PowerShell tại gốc repo. `docker-compose.yml` hiện cấu hình DB ngoài `neondb`. Các lệnh demo dùng PostgreSQL riêng, không truyền `.env` dùng chung. Tên cùng tiền tố được dùng xuyên suốt.

```powershell
docker network create pentabug-bpmn-local-net
docker run -d --name pentabug-bpmn-local-pg --network pentabug-bpmn-local-net --tmpfs /var/lib/postgresql/data -e POSTGRES_USER=odoo -e POSTGRES_HOST_AUTH_METHOD=trust postgres:16
$addonsMount = "type=bind,source=$((Get-Location).Path)/addons,target=/mnt/extra-addons,readonly"
docker run --rm --network pentabug-bpmn-local-net --mount $addonsMount --entrypoint odoo odoo:18.0 --db_host pentabug-bpmn-local-pg --db_user odoo -d pentabug_bpmn_dev -i homestay_inventory_ops,homestay_account,homestay_website_booking --without-demo=all --no-http --stop-after-init --max-cron-threads=0
```

Để đặt mật khẩu cho các vai trò demo, nhập mật khẩu vào lời nhắc PowerShell. Tham số `-e` chỉ truyền tên biến, mật khẩu không nằm trong câu lệnh. Có thể bỏ hai dòng đặt biến và cấu hình mật khẩu riêng qua người dùng trong Odoo. Chạy lại seed giữ nguyên tồn và các tài khoản.

```powershell
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$demoSecret = Read-Host 'Mật khẩu cục bộ cho các tài khoản BPMN' -AsSecureString
$env:PENTABUG_BPMN_DEMO_PASSWORD = [pscredential]::new('demo', $demoSecret).GetNetworkCredential().Password
Get-Content -Raw -Encoding UTF8 scripts/seed_pentabug_bpmn.py | docker run --rm -i --network pentabug-bpmn-local-net --mount $addonsMount -e PENTABUG_BPMN_DEMO_PASSWORD --entrypoint odoo odoo:18.0 shell --db_host pentabug-bpmn-local-pg --db_user odoo -d pentabug_bpmn_dev --no-http --max-cron-threads=0
Remove-Item Env:PENTABUG_BPMN_DEMO_PASSWORD
docker run -d --name pentabug-bpmn-demo-web-local --network pentabug-bpmn-local-net -p 127.0.0.1::8069 --mount $addonsMount --entrypoint odoo odoo:18.0 --db_host pentabug-bpmn-local-pg --db_user odoo -d pentabug_bpmn_dev --db-filter '^pentabug_bpmn_dev$' --no-database-list --max-cron-threads=0
docker port pentabug-bpmn-demo-web-local 8069/tcp
```

Môi trường đã chuẩn bị đang mở tại [Odoo demo BPMN](http://127.0.0.1:54362/web/login). Cổng có thể đổi khi khởi động lại container. Khi đó dùng địa chỉ localhost do `docker port` in ra và thêm `/web/login`. PostgreSQL demo dùng bộ nhớ tạm Docker. Khi tạo lại container PostgreSQL, có thể dùng script seed để lập lại dữ liệu.

Để chạy test trên một DB mới riêng:

```powershell
docker run --rm --network pentabug-bpmn-local-net --mount $addonsMount --entrypoint odoo odoo:18.0 --db_host pentabug-bpmn-local-pg --db_user odoo -d pentabug_bpmn_final -i homestay_inventory_ops,homestay_account,homestay_website_booking --without-demo=all --test-enable --test-tags /homestay_inventory_ops,/homestay_booking,/homestay_account,/homestay_website_booking --no-http --stop-after-init --max-cron-threads=0
```

Để nâng cấp bản sao đã chuẩn bị từ bản Odoo cũ:

```powershell
docker exec pentabug-bpmn-local-pg createdb -U odoo -T pentabug_bpmn_v11 pentabug_bpmn_upgrade
docker run --rm --network pentabug-bpmn-local-net --mount $addonsMount --entrypoint odoo odoo:18.0 --db_host pentabug-bpmn-local-pg --db_user odoo -d pentabug_bpmn_upgrade -u homestay_inventory_ops --no-http --stop-after-init --max-cron-threads=0
```

Lệnh chạy ba ca diễn tập VND sau khi nâng cấp bản sao dữ liệu diễn tập sẵn có:

```powershell
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Get-Content -Raw -Encoding UTF8 scripts/check_demo_flows.py | docker run --rm -i --network pentabug-bpmn-local-net --mount $addonsMount --entrypoint odoo odoo:18.0 shell --db_host pentabug-bpmn-local-pg --db_user odoo -d pentabug_bpmn_rehearsal_copy --no-http --max-cron-threads=0
```

## G. Kịch bản demo

| Vai trò | Tài khoản |
| --- | --- |
| Nhân viên lập yêu cầu mua | `bpmn.nhanvien` |
| Lễ tân | `bpmn.letan` |
| Thủ kho | `bpmn.thukho` |
| Quản lý | `bpmn.quanly` |
| Kế toán | `bpmn.ketoan` |
| Người đếm độc lập | `bpmn.dem1` và `bpmn.dem2` |

1. **Mua hàng và duyệt chi.** Nhân viên mở **Nhà nghỉ > Đề xuất Kho & Mua hàng > Yêu cầu mua hàng**, lập PR mua 10 chai `BPMN-NUOC` từ NCC Vật tư An Bình, nhập lý do và ngày cần. Thủ kho có thể trả sửa một lần để thấy phiếu giữ mã. Quản lý duyệt, tạo RFQ, xác nhận PO rồi ghi liên hệ NCC trên tab **Hồ sơ mua nhà nghỉ**. Sau nhập, kế toán mở **Kế toán > Nhà cung cấp > Hóa đơn**, lấy hóa đơn từ PO và nhập số hóa đơn, ngày hóa đơn. Đổi giá rồi nhấn **Đối chiếu ba chứng từ** để thấy sai lệch. Ghi phản hồi, sửa đúng giá, vào sổ và lập đề nghị chi. Quản lý duyệt, kế toán dùng nút thanh toán Odoo. Mở **Xem phiếu nhập và kiểm hàng** và thanh toán liên quan để đối chiếu mã.
2. **Nhập kho.** Trên PO 10 chai, thủ kho mở Receipt trong **Kho > Hoạt động > Nhập hàng**. Nhập số và ngày phiếu giao. Ở lần đầu thử giao 2 chai nhưng 0 đạt và ghi lý do, lưu biên bản rồi thử Validate để thấy tồn chưa tăng. Ở lần sau nhập 4 đạt, ghi cách xử lý phần thiếu, lưu biên bản, Validate và chọn tạo Backorder. Mở Backorder cùng PO để nhận 6 còn lại. Khi chạy song song demo mua, hoàn tất cả hai đợt nhận rồi mới lập hóa đơn 10 chai.
3. **Xuất kho đủ.** Lễ tân mở **Nhà nghỉ > Đề xuất Kho & Mua hàng > Yêu cầu xuất kho**, tạo phiếu Minibar 2 chai `BPMN-NUOC` từ WH/Stock đến **Minibar BPMN**. Thủ kho kiểm định mức và tồn, tạo WH/INT. Trên phiếu kho, xem số đã giữ và bấm **Xác nhận hàng đã soạn**. Lễ tân mở lại yêu cầu và **Xác nhận hàng thực nhận**. Thủ kho Validate và đọc số thực xuất trên yêu cầu và tồn Minibar.
4. **Ba nhánh thiếu hàng.** Dùng ba yêu cầu cho ba mặt hàng độc lập. A yêu cầu 5 xà phòng `BPMN-XAPHONG` khi còn 3, chọn **Xuất một phần**, tiếp tục bàn giao 3. B yêu cầu 6 khăn giấy `BPMN-KHAN` khi tồn 0, chọn **Chờ nhập hàng**. Thủ kho lập mua bù, duyệt theo quy trình mua và nhận 6. Receipt xác thực sẽ cho phiếu quay lại **Đủ hàng – Chờ xuất**. C yêu cầu 2 bộ bàn chải `BPMN-BO` khi tồn 0, ghi lý do và hủy. Mở từng yêu cầu kiểm tra số thực xuất, lựa chọn và hồ sơ liên quan.
5. **Kiểm kho.** Quản lý mở **Kiểm kho nhà nghỉ**, lập phiên ở WH/Stock cho `BPMN-KIEM` đang có 10 chai, chọn hai người và gửi kế hoạch. Thủ kho chốt tồn. Hai tài khoản mở **Nhập bảng đếm của tôi**, lưu 8 và 9, đánh dấu **Đã nhập số đếm** và nộp riêng. Lượt hai cả hai nhập 8. Thủ kho ghi giải trình và gửi báo cáo. Quản lý duyệt. Nếu muốn kiểm tra biến động, dùng một Receipt hợp lệ nhập 5 chai `BPMN-KIEM` trước Apply. Lần Apply đầu trả về đối chiếu. Sau khi lập báo cáo và duyệt lại, tồn kết thúc là 13. Kiểm tra từng lượt đếm, lịch sử nhập kho sau giờ chốt và Stock Move giảm 2 có mã phiên.

Video mua hàng cũ chỉ phù hợp với quy trình trước bản nâng cấp. Kịch bản cũ bỏ qua trả sửa PR, biên bản, xử lý nhập thiếu và duyệt chi. Nhóm cần quay lại phần mua và phần bán còn thiếu khi chốt demo. Video mới chưa nằm trong đợt này.

## H. Phạm vi và điểm cần xác nhận

- Định mức mua nhập ở từng dòng khi thủ kho thẩm tra. Quy trình xuất dùng định mức có sẵn trên yêu cầu. Sơ đồ và báo cáo không có bảng định mức toàn nhà nghỉ để tự điền.
- Một đề nghị chi duyệt toàn bộ số dư của một Vendor Bill cùng tiền tệ. Trả nhiều lần, gộp nhiều hóa đơn, tạm ứng NCC, phí ngoài PO và tiền tệ khác PO cần quy tắc riêng nếu nhóm đưa vào phạm vi. Kênh gửi PO được ghi thủ công. Giao dịch ngân hàng thật thuộc bên ngoài môi trường demo.
- Nhận hàng và tiêu hao dùng các tuyến kho đang chạy của đề tài. Số hàng giao vượt lượng PO cần quản lý xử lý trên chứng từ mua trước khi nhập. Hàng đã nhập rồi mới phát hiện sai sử dụng Return Odoo.
- Kiểm kho dùng vị trí cụ thể và phân biệt mặt hàng, lô, số sê-ri, kiện, chủ hàng khi được cấu hình. Hai người đếm cần được phân vai đúng. Các ca động phục vụ chấm đồ án dùng một vị trí, một công ty và mặt hàng thường. Người phụ trách có thể thêm nguồn chứng minh bằng Chatter.
- Giữ chế độ cũ cho chứng từ mua/xuất có trước nâng cấp. Các PO tạo trực tiếp không gắn PR không tự chuyển vào quy trình này. Cần chốt riêng nếu nhóm muốn bắt buộc quy trình cho cả hồ sơ đang mở trước khi nâng cấp.

## I. Trạng thái Git

Thay đổi nằm trong working tree của nhánh `feat/pentabug-is336-upgrade`, mốc trước thay đổi là `b416a74`. Quy trình kiểm thử dùng database mới và bản sao của database giả lập. Không có commit, push, merge, reset hoặc cập nhật database dùng chung cho bản nâng cấp này.
