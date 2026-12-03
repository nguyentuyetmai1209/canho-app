# Quản lý cho thuê căn hộ dịch vụ – bản chạy thử

Bản chạy thử phục vụ Chương 5 báo cáo bài tập lớn Công nghệ phần mềm. Phạm vi: đăng nhập và phân quyền,
hóa đơn – ghi nhận nhiều lần thanh toán – công nợ – báo cáo kỳ, yêu cầu sửa chữa.

## Cài đặt và chạy

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/flask --app app init-db      # tạo CSDL với dữ liệu mẫu
.venv/bin/flask --app app run --host 0.0.0.0 --port 5000
```

Mở http://localhost:5000 trên máy tính hoặc http://<IP máy>:5000 trên điện thoại cùng mạng.

Tài khoản thử nghiệm (mật khẩu chung `Matkhau@123`, chỉ dùng trên máy phát triển):

| Tài khoản | Vai trò | Phạm vi |
|---|---|---|
| ql01 | Người quản lý | Tòa A (CH-101 … CH-202) |
| ql02 | Người quản lý | Tòa B (CH-301 … CH-303) |
| kt01 … kt06 | Khách thuê | Căn hộ theo hợp đồng hiệu lực |
| kt07 | Khách thuê | Hợp đồng đã kết thúc (chỉ xem lịch sử) |

## Kiểm thử

```bash
.venv/bin/pytest -v --cov=app --cov-report=term-missing --junitxml=reports/ket-qua-kiem-thu.xml
```

## Migration và kiểm tra CSDL

Chạy bộ 44 ca kiểm tra quy tắc nghiệp vụ, ràng buộc và bảo toàn dữ liệu bằng Python 3.12, tại thư mục gốc repository:

```bash
python scripts/design_checks/chay_kiem_tra_v1.py
```

Lệnh này sử dụng DB kiểm thử tạm. Migration đề xuất nằm trong `migrations/`; chưa tự áp dụng vào DB ứng dụng. Xem [hướng dẫn kiểm tra CSDL](scripts/design_checks/README.md) để chạy hồi quy có migration và thử migration trên bản sao dữ liệu.

## Cấu trúc

```
app/
  __init__.py        tạo ứng dụng, đăng ký blueprint
  db.py, schema.sql  CSDL SQLite và dữ liệu mẫu
  services/          tầng nghiệp vụ (phân quyền, tài chính, sửa chữa)
  routes/            tầng điều khiển (Flask blueprint)
  templates/, static/ tầng giao diện (responsive, có giao diện in)
tests/               kiểm thử tự động (pytest)
migrations/          migration CSDL đề xuất
scripts/design_checks/ bộ kiểm tra thiết kế CSDL và công cụ đối chiếu
```
# canho-app
