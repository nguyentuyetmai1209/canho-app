# CHANGELOG

Định dạng theo [Keep a Changelog](https://keepachangelog.com/vi/1.1.0/), đánh số theo [SemVer](https://semver.org/lang/vi/).

## [1.3.0] – 2026-12-03 · chưa phát hành

### Thêm
- **Tự ghi nhận tiền cọc**: webhook `POST /webhook/ngan-hang` (định dạng SePay, khóa API) khớp nội dung + số tiền → ghi nhận đã cọc, giữ phòng, email mời điền hợp đồng không cần quản lý bấm; thiếu tiền/phòng không trống → chuyển quản lý xử lý tay; trang chờ cọc tự chuyển bước (TC-PSE-27..29).
- **Trang tra cứu trên điện thoại**: khi chạy công khai (`URL_CONG_KHAI`), CSS và ảnh tĩnh được nhúng thẳng vào trang – mở từ Gmail qua ngrok không còn bị mất giao diện; thanh 6 bước gọn một hàng, gộp thẻ phòng + lịch xem, thông báo đã gửi thu gọn.
- **Dashboard phân tích kinh doanh**: doanh thu dự kiến – hóa đơn – thực thu 6 tháng (biểu đồ + bảng), so sánh lấp đầy,
  doanh thu, công nợ giữa các tòa, dòng tiền thu (tiền thuê, cọc) – chi (sửa chữa chủ nhà chịu, hoàn cọc).
- **Cảnh báo tự động** trên Tổng quan theo 3 mức (hóa đơn sắp/quá hạn, hợp đồng hết hạn 7/30 ngày, sửa chữa tồn đọng,
  lịch xem sắp tới/chưa xác nhận, chuyển khoản chờ lâu) + **nhắc khách hóa đơn** sắp đến hạn/quá hạn (không trùng, có email).
- **Sơ đồ căn hộ** theo tòa → tầng, màu theo trạng thái, lọc/tìm, khung chi tiết phòng (khách, hợp đồng, công nợ, sửa chữa).
- **Trả phòng & quyết toán cọc**: biên bản kiểm tra từng hạng mục, chốt điện/nước, tiền phòng ngày chưa lập hóa đơn,
  cấn trừ cọc vào hóa đơn còn nợ (`CanTruCoc`), khấu trừ hư hỏng, hoàn/trả thêm, bàn giao; CSDL kiểm tra công thức.
- **Lịch sử dữ liệu trước/sau** (`lich_su_du_lieu`) cho 13 bảng nghiệp vụ bằng TEMP trigger theo request; nhật ký thao tác
  liên kết qua mã request; trang xem khác biệt cho quản trị. Không lưu mật khẩu, mã truy cập hồ sơ, mã tra cứu.
- **Tư vấn chọn phòng** (dựa trên luật, giải thích được) + **câu hỏi thường gặp** có tìm nhanh trên trang công khai.
- **Khách tự trả lời sau buổi xem**: quản lý bấm “Khách đã xem phòng” → khách nhận thông báo + email “Bạn có đồng ý thuê không?”; khách bấm Đồng ý thuê / Không thuê ngay trên trang tra cứu; đồng ý → hệ thống tự mở hồ sơ và gửi link điền hồ sơ qua email. Quản lý vẫn có thể ghi thay khi khách trả lời trực tiếp.
- Migration 6; migration 7 (trạng thái `DaXem`, cột `thoi_diem_da_xem`, `khach_tu_tra_loi`).
- Gửi email qua Gmail SMTP với chứng chỉ `certifi`; có tên đăng nhập SMTP mà chưa có mật khẩu thì coi như chưa cấu hình.
- **Đặt cọc trước hồ sơ & email tài khoản**: email sau buổi xem kèm điều kiện thuê (tối thiểu 3 tháng, cọc 1 tháng, cuối tháng thu tiền thuê + điện + nước); trang xác nhận có hình phòng; đồng ý → mã QR VietQR số tiền cọc; quản lý xác nhận đã nhận cọc → giữ phòng, email mời điền hồ sơ; ký xong → email tên đăng nhập + mật khẩu tạm (không lưu CSDL). Migration 8 (`ChoCoc`, các cột đặt cọc; mọi phòng cọc 1 tháng – hợp đồng cũ giữ nguyên). Điều khoản hợp đồng v1.1.
- **Mở trên điện thoại, khác mạng**: cấu hình `URL_CONG_KHAI` (vd. đường hầm ngrok) – mọi link gửi khách dùng địa chỉ công khai; chạy sau proxy lấy đúng https/host (ProxyFix).
- Email không còn bị Gmail chặn (550 5.7.30 DKIM): thư có sẵn `Date`, `Message-ID`; tên người gửi ASCII ngắn để dòng `From` không bị gấp.
- Sửa dứt điểm lỗi DKIM: thân thư mã hóa base64, mọi dòng ≤ 76 ký tự (RFC 2045) – trước đây quoted-printable gói 78 ký tự nên Gmail gói lại sau khi ký và chặn thư; header không gấp để tiêu đề tiếng Việt giữ đúng dấu cách.

### Sửa
- BUG-01: hai luồng lập hóa đơn dùng chung lõi `tinh_phi_ky` (tiền phòng/dịch vụ theo ngày thuê, phí nước theo hợp đồng).
- BUG-02: kỳ hóa đơn phải nằm trong thời hạn hợp đồng (tính cả ngày kết thúc thực tế).
- BUG-03: tạm khóa đăng nhập sau 5 lần sai/15 phút theo tài khoản, 20 lần theo IP (HTTP 429).
- BUG-04: link hồ sơ có hạn (14 ngày, 7 ngày sau khi ký), thu hồi và cấp lại; link hết hiệu lực trả 410.
- BUG-05: khách đã kết thúc hợp đồng không còn thao tác trên yêu cầu sửa chữa cũ; quản lý đóng thay có lý do.
- BUG-06: gửi lại cùng mã giao dịch nhưng khác số tiền/ngày bị từ chối.
- BUG-07: chỉ số NaN/Infinity/chữ số toàn chiều rộng bị từ chối.

## [1.2.0] – 2026-12-03 · chưa phát hành (nhánh `tich-hop/hoan-thien`)

### Thêm
- **Phân quyền 4 vai trò**: Quản trị hệ thống, Quản lý tòa, Nhân viên, Khách thuê (cột `tai_khoan.chuc_vu`, migration 5).
  Nhân viên chỉ dùng được điện nước, hóa đơn, xử lý chuyển khoản, thông báo trong tòa được giao.
- **Trang quản trị** `/quan-tri`: tạo tài khoản nhân viên (mật khẩu tạm, bắt buộc đổi), khóa/mở, đặt lại mật khẩu.
- **Nhật ký thao tác** (`nhat_ky_thao_tac`): tự ghi mọi thao tác POST và đăng nhập thành công/thất bại kèm kết quả, IP;
  lọc, phân trang, xuất CSV; trigger chặn sửa/xóa.
- **Tổng quan quản lý** dạng dashboard: thẻ số liệu, biểu đồ thu theo tháng (năm nay/năm trước), lịch hẹn & hạn thanh toán,
  thông báo gần đây.
- **Cổng khách thuê**: số ngày còn hợp đồng, hạn thanh toán kế tiếp, số ngày quá hạn, lần thanh toán gần nhất, tiền cọc.
- **Bảng Kanban sửa chữa** (Mới / Đang xử lý / Chờ khách xác nhận / Đã đóng) + tìm kiếm.
- **Tài chính**: thẻ tổng hợp, lọc kỳ từ–đến, nhóm theo năm, xuất CSV (UTF-8 BOM), in.
- **Nhắc hợp đồng sắp hết hạn** mốc 60/30/7 ngày, không tạo trùng; lệnh `flask --app app nhac-han`.
- **Gửi email SMTP** cho thông báo sau khi giao dịch COMMIT; lưu trạng thái gửi thật và lỗi; nút gửi lại (migration 4).
- Tài liệu: `docs/SRS.md`, `docs/UML.md`, `docs/ERD.md` (sinh tự động bằng `scripts/tao_erd.py`), `docs/QUY_TRINH_PHAT_TRIEN.md`.
- CI GitHub Actions (pytest + độ phủ ≥ 80%), `Dockerfile`, `.dockerignore`.

### Sửa
- PDF hợp đồng nhúng iframe bị chặn bởi `X-Frame-Options: DENY` → dùng `SAMEORIGIN` riêng cho PDF.
- Liên kết dài trong thông báo tràn khung trên trang khách.
- Kiểm thử không còn chứa số tài khoản ngân hàng thật.

## [1.1.0] – 2026-12-03 · tích hợp đề tài CNPM-PSE.G202

### Thêm
- Bộ dữ liệu 3 tòa / 592 phòng nạp từ Excel; luồng xem phòng → đặt lịch → hồ sơ Bên B → PDF → ký.
- Hợp đồng PDF tiếng Việt, thu cọc riêng, gia hạn, kết thúc + thanh lý cọc.
- Hóa đơn tháng (nháp → phát hành), thanh toán QR VietQR, báo chuyển khoản và đối soát chống ghi trùng.
- CRUD căn hộ/khách, ảnh sửa chữa kiểm tra chữ ký tệp.

## [1.0.0] – 2026-12-02 · bản nền

### Thêm
- Đăng nhập, CSRF, phiên an toàn, chuyển hướng `next` an toàn (nhánh `feature/thanh-auth-security`).
- Điện nước và lập hóa đơn (nhánh `feature/finance`).
- Yêu cầu sửa chữa theo bảng chuyển trạng thái.
