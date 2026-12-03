# Kiểm tra thiết kế CSDL

Migration đề xuất và bộ kiểm tra quy tắc nghiệp vụ, ràng buộc và bảo toàn dữ liệu trên SQLite. Chạy từ thư mục gốc repository.

## Thành phần

| File | Mục đích |
| --- | --- |
| `../../migrations/MIG_001_thiet_ke_chot_v1.sql` | Bổ sung cấu trúc dữ liệu và ràng buộc theo thiết kế |
| `chay_kiem_tra_v1.py` | Chạy toàn bộ 44 ca và lưu kết quả |
| `test_thiet_ke_chot_v1.py` | Kiểm tra quy tắc, trạng thái, migration và bảo toàn dữ liệu |
| `fixtures_database.py` | Tạo dữ liệu mẫu trong DB kiểm thử |
| `quy_tac_tham_chieu_v1.py` | Quy tắc tính phí và vòng đời hợp đồng để đối chiếu |
| `apply_design_copy.py` | Áp dụng migration lên bản sao mới và đối chiếu dữ liệu gốc |
| `pytest_migration_v1.py` | Nạp migration vào DB fixture khi chạy hồi quy ứng dụng |

## Chạy 44 ca kiểm tra

Tại thư mục gốc repository, dùng Python 3.12:

```powershell
python scripts/design_checks/chay_kiem_tra_v1.py
```

Bộ này dùng thư viện chuẩn của Python, schema `app/schema.sql` và migration `migrations/MIG_001_thiet_ke_chot_v1.sql`. Kết quả mong đợi: `Ran 44 tests`, `OK`. Dữ liệu kiểm tra nằm trong bộ nhớ hoặc thư mục tạm. Kết quả chạy được lưu tại `reports/design_checks`; các lần sau tạo thư mục mới.

## Hồi quy ứng dụng có migration

Cài dependencies theo README gốc của ứng dụng, rồi tại gốc repository chạy trong một terminal riêng:

```powershell
$env:PYTHONPATH = (Resolve-Path scripts/design_checks).Path
$env:DESIGN_MIGRATION = (Resolve-Path migrations/MIG_001_thiet_ke_chot_v1.sql).Path
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = "1"
python -m pytest -p pytest_cov -p pytest_migration_v1 -v
```

Plugin chỉ áp dụng migration trên cơ sở dữ liệu tạm do fixture kiểm thử tạo. Đóng terminal sau khi kiểm tra để kết thúc các thiết lập biến môi trường.

## Thử migration trên bản sao dữ liệu

```powershell
python scripts/design_checks/apply_design_copy.py --source "instance/canho.sqlite3" --output "reports/canho_design.sqlite3" --migration "migrations/MIG_001_thiet_ke_chot_v1.sql" --report "reports/doi_chieu_migration.json"
```

Ví dụ trên yêu cầu DB nguồn `instance/canho.sqlite3` đã tồn tại; thay đường dẫn nếu DB nằm ở nơi khác. DB nguồn phải dùng schema gốc, chưa áp dụng migration này. Công cụ mở nguồn chỉ đọc, tạo bản sao mới, kiểm tra khóa ngoại và so sánh dữ liệu gốc. Đích đã tồn tại sẽ bị từ chối; chọn tên mới cho lần chạy tiếp theo. Migration cần được review tương thích với các nhánh triển khai trước khi tích hợp vào ứng dụng.

## Phạm vi

Migration bổ sung dữ liệu điện nước/đơn giá theo kỳ, nguồn hóa đơn, phạm vi khách, lịch sử và kết thúc hợp đồng, phiên bản cập nhật và request key. `quy_tac_tham_chieu_v1.py` là mã quy tắc để đối chiếu thiết kế, chưa được nối vào Flask service. Routes và giao diện mới cần được kiểm thử riêng sau khi tích hợp.
