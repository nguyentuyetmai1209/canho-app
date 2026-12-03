# SRS – Đặc tả yêu cầu phần mềm CNPM-PSE.G202

Hệ thống quản lý cho thuê căn hộ dịch vụ. Tài liệu mô tả **đúng những gì mã nguồn hiện có**; mục 7 liệt kê phần chưa làm.

## 1. Bài toán

Chủ căn hộ dịch vụ quản lý nhiều tòa, hàng trăm phòng bằng sổ tay/Excel gặp các vấn đề: lịch xem phòng trùng, hợp đồng
giấy khó tra cứu, tính tiền điện nước thủ công dễ sai, khó đối soát chuyển khoản, yêu cầu sửa chữa thất lạc, không biết
hợp đồng nào sắp hết hạn, không có dấu vết ai đã sửa gì. Hệ thống số hóa toàn bộ vòng đời: **xem phòng → hồ sơ → hợp đồng
→ hóa đơn hằng tháng → thanh toán → sửa chữa → gia hạn/kết thúc**.

## 2. Các bên liên quan và vai trò

| Vai trò | Cách xác định trong hệ thống | Phạm vi |
|---|---|---|
| Khách vãng lai | Không đăng nhập | Xem phòng trống, đặt lịch, tra cứu, điền hồ sơ, xem PDF hợp đồng qua mã riêng |
| Khách thuê | `vai_tro='KhachThue'` | Chỉ dữ liệu của chính mình (hợp đồng, hóa đơn, sửa chữa, thông báo) |
| Nhân viên | `vai_tro='QuanLy'`, `chuc_vu='NhanVien'` | Trong tòa được giao: điện nước, lập/phát hành hóa đơn, xử lý chuyển khoản, thông báo |
| Quản lý tòa | `vai_tro='QuanLy'`, `chuc_vu='QuanLyToa'` | Toàn bộ nghiệp vụ trong tòa được giao (`pham_vi`) |
| Quản trị hệ thống | `vai_tro='QuanLy'`, `chuc_vu='QuanTri'` | Mọi tòa + quản lý tài khoản + xem nhật ký thao tác |

Phạm vi tòa và chức vụ được kiểm tra **ở backend** cho cả đọc và ghi (không chỉ ẩn nút).

## 3. Yêu cầu chức năng

| Mã | Phân hệ | Yêu cầu | Vai trò |
|---|---|---|---|
| FR-01 | Tài khoản | Đăng nhập/đăng xuất; bắt buộc đổi mật khẩu tạm lần đầu; khóa/mở, đặt lại mật khẩu | Tất cả / Quản trị |
| FR-02 | Tài khoản | Quản trị tạo tài khoản nhân viên với mật khẩu tạm | Quản trị |
| FR-03 | Căn hộ | Thêm/sửa/xóa (khi chưa phát sinh dữ liệu) căn hộ; đổi trạng thái Trống/Chờ ký/Đã thuê/Bảo trì | Quản lý |
| FR-04 | Cho thuê | Khách đặt lịch xem; quản lý xác nhận/đổi lịch; sau buổi xem gửi câu hỏi “có đồng ý thuê không?” kèm điều kiện thuê; khách đồng ý → đặt cọc 1 tháng qua QR; quản lý xác nhận nhận cọc → gửi link hồ sơ; khách điền hồ sơ Bên B (thời hạn ≥ 3 tháng); ký xong gửi email tài khoản khách thuê | Khách, Quản lý |
| FR-05 | Hợp đồng | Sinh hợp đồng PDF (tiếng Việt đầy đủ dấu); xác nhận đã ký → cấp tài khoản khách; thu cọc riêng | Quản lý |
| FR-06 | Hợp đồng | Gia hạn (lưu lịch sử), kết thúc hợp đồng kèm thanh lý cọc | Quản lý |
| FR-07 | Điện nước | Ghi chỉ số hằng tháng, kiểm tra chỉ số cuối ≥ đầu, lưu lịch sử theo kỳ | Quản lý, Nhân viên |
| FR-08 | Hóa đơn | Lập hóa đơn tháng (nháp → phát hành), tổng = tổng dòng chi tiết; xóa chỉ khi còn nháp | Quản lý, Nhân viên |
| FR-09 | Thanh toán | Mã QR chuyển khoản; khách báo đã chuyển; đối soát chống ghi trùng mã giao dịch; thanh toán một phần | Khách, Quản lý |
| FR-10 | Tài chính | Danh sách hóa đơn lọc theo kỳ (từ–đến), trạng thái; thẻ tổng hợp; xuất CSV, in | Quản lý, Nhân viên |
| FR-11 | Sửa chữa | Khách gửi yêu cầu kèm ảnh (≤5 ảnh, ≤5MB, kiểm tra chữ ký tệp); quản lý xử lý theo bảng chuyển trạng thái; bảng Kanban; lịch sử theo căn | Khách, Quản lý |
| FR-12 | Thông báo | Tạo thông báo trong ứng dụng và gửi email SMTP sau khi giao dịch COMMIT; ghi trạng thái gửi thật; gửi lại | Hệ thống, Quản lý |
| FR-13 | Nhắc hạn | Nhắc hợp đồng sắp hết hạn ở mốc 60/30/7 ngày, không tạo trùng; chạy tự động hoặc `flask nhac-han` | Hệ thống |
| FR-14 | Báo cáo | Tổng quan: số căn, tỷ lệ lấp đầy, công nợ, quá hạn, biểu đồ thu theo tháng (năm nay so với năm trước), lịch | Quản lý |
| FR-15 | Nhật ký | Ghi mọi thao tác ghi (POST) và đăng nhập (thành công/thất bại) kèm kết quả, IP; lọc, phân trang, xuất CSV; không sửa/xóa được | Hệ thống, Quản trị |
| FR-16 | Cổng khách | Trang chủ khách: số ngày còn hợp đồng, hạn thanh toán kế tiếp, công nợ, số ngày quá hạn, lần thanh toán gần nhất, tiền cọc | Khách thuê |
| FR-17 | Phân tích | Dashboard: doanh thu dự kiến (giá thuê × ngày hiệu lực) – hóa đơn – thực thu 6 tháng; so sánh lấp đầy, doanh thu, công nợ giữa các tòa; dòng tiền thu (tiền thuê, cọc) – chi (sửa chữa chủ nhà chịu, hoàn cọc) | Quản lý |
| FR-18 | Cảnh báo | Cảnh báo tự động theo mức độ (hóa đơn sắp/quá hạn, hợp đồng sắp hết hạn, sửa chữa tồn đọng, lịch xem sắp tới/chưa xác nhận, chuyển khoản chờ lâu); nhắc khách hóa đơn sắp đến hạn/quá hạn, không trùng | Quản lý, Hệ thống |
| FR-19 | Sơ đồ | Sơ đồ căn hộ theo tòa → tầng, màu theo trạng thái, lọc/tìm; bấm phòng xem khách, hợp đồng, công nợ, sửa chữa | Quản lý, Nhân viên |
| FR-20 | Trả phòng | Biên bản kiểm tra từng hạng mục, chốt chỉ số điện/nước, tiền phòng các ngày chưa lập hóa đơn, cấn trừ công nợ và hư hỏng vào cọc, ra số hoàn/trả thêm, bàn giao; không sửa/xóa được | Quản lý |
| FR-21 | Nhật ký | Lịch sử dữ liệu trước/sau cho các bảng nghiệp vụ, liên kết với nhật ký thao tác qua mã request; không lưu mật khẩu/mã truy cập | Hệ thống, Quản trị |
| FR-22 | Tư vấn | Gợi ý loại phòng và phòng trống cụ thể theo ngân sách, số người, diện tích, khu vực, nhu cầu (chấm điểm có lý do); câu hỏi thường gặp | Khách vãng lai |
| FR-23 | Bảo mật | Tạm khóa đăng nhập sau 5 lần sai/15 phút theo tài khoản, 20 lần theo IP; link hồ sơ có hạn 14 ngày, thu hồi/cấp lại | Hệ thống, Quản lý |

## 4. Yêu cầu phi chức năng

| Mã | Nhóm | Yêu cầu | Cách đáp ứng |
|---|---|---|---|
| NFR-01 | Bảo mật | Mật khẩu băm (Werkzeug PBKDF2/scrypt), không lưu bản rõ | `generate_password_hash` |
| NFR-02 | Bảo mật | Chống CSRF cho mọi form POST | Token phiên, kiểm tra ở `before_request` |
| NFR-03 | Bảo mật | Phân quyền theo vai trò + phạm vi tòa ở backend; truy cập chéo trả 403/404 | `phan_quyen.py`, kiểm thử cách ly |
| NFR-04 | Bảo mật | Header bảo mật (X-Frame-Options, X-Content-Type-Options: nosniff); chuyển hướng `next` an toàn | `after_request`, `dich_an_toan()` |
| NFR-05 | Bảo mật | Bí mật (tài khoản ngân hàng, SMTP) chỉ trong `instance/config.py` hoặc biến môi trường, không vào git | `.gitignore` |
| NFR-06 | Toàn vẹn | Không xóa dữ liệu tài chính; nhật ký chỉ ghi thêm | 60 trigger SQLite + lịch sử dữ liệu trước/sau (xem `docs/ERD.md`) |
| NFR-07 | Toàn vẹn | Ràng buộc PK/FK/UNIQUE/CHECK ở CSDL; nâng cấp có migration đánh số | `app/migrate.py` |
| NFR-08 | Tin cậy | Lỗi gửi email không làm hỏng thao tác chính | `gui_hang_cho()` không ném lỗi |
| NFR-09 | Khả dụng | Giao diện tiếng Việt, responsive (desktop + điện thoại), trạng thái rỗng/lỗi, xác nhận trước thao tác phá hủy | CSS, `confirm()` |
| NFR-10 | Kiểm thử | Bộ kiểm thử tự động, độ phủ ≥ 80% | pytest + pytest-cov, CI GitHub Actions |
| NFR-11 | Triển khai | Chạy được bằng một lệnh qua Docker | `Dockerfile` |

## 5. Ca sử dụng chính

| Mã | Tên | Tác nhân | Luồng chính | Ngoại lệ |
|---|---|---|---|---|
| UC-01 | Đặt lịch xem phòng | Khách vãng lai | Chọn phòng trống → nhập họ tên/SĐT/email/thời gian → nhận mã tra cứu | Thời gian quá khứ, phòng không còn trống → báo lỗi |
| UC-02 | Xác nhận lịch | Quản lý tòa | Mở yêu cầu → hẹn lịch → hệ thống tạo thông báo + email có link Maps | Yêu cầu ngoài tòa → 403 |
| UC-03 | Ký hợp đồng | Khách, Quản lý | Khách điền Bên B → xem PDF → quản lý xác nhận đã ký → cấp tài khoản, căn chuyển “Đã thuê” | Thiếu thông tin Bên B → không cho chốt |
| UC-04 | Lập hóa đơn tháng | Quản lý, Nhân viên | Ghi chỉ số → xem trước → lưu nháp → phát hành → thông báo khách | Trùng kỳ, chỉ số giảm → từ chối |
| UC-05 | Thanh toán | Khách thuê | Mở hóa đơn → quét QR → báo đã chuyển → quản lý đối soát → trạng thái cập nhật | Mã giao dịch trùng → từ chối lần 2 |
| UC-06 | Báo sửa chữa | Khách thuê | Gửi mô tả + ảnh → quản lý tiếp nhận → xử lý → khách xác nhận hoàn thành hoặc mở lại | Ảnh sai định dạng/quá lớn |
| UC-07 | Gia hạn / kết thúc | Quản lý tòa | Gia hạn ngày kết thúc (ghi lịch sử) hoặc kết thúc + thanh lý cọc | Hóa đơn còn nợ → cảnh báo |
| UC-08 | Nhắc hết hạn | Hệ thống | Mỗi lần quản lý mở tổng quan / chạy `flask nhac-han`: tạo nhắc 60/30/7 ngày còn thiếu | Đã nhắc mốc đó → bỏ qua |
| UC-09 | Quản lý tài khoản | Quản trị | Tạo nhân viên, khóa/mở, đặt lại mật khẩu | Tác động lên chính mình/quản trị khác → từ chối |
| UC-10 | Tra nhật ký | Quản trị | Lọc theo người, hành động, ngày, kết quả → xuất CSV → xem dữ liệu trước/sau của request | — |
| UC-11 | Trả phòng & quyết toán cọc | Quản lý tòa | Mở hợp đồng → nhập ngày trả, chỉ số chốt, biên bản kiểm tra → tính quyết toán → xác nhận → hợp đồng kết thúc, căn Trống/Bảo trì, khách nhận thông báo | Hóa đơn nháp chưa xử lý, chưa thu cọc, chỉ số giảm, ngày ngoài thời hạn → từ chối |
| UC-12 | Tư vấn chọn phòng | Khách vãng lai | Nhập ngân sách, số người, khu vực, nhu cầu → xem gợi ý có điểm và lý do → đặt lịch phòng cụ thể | Không có phòng phù hợp → gợi ý nới điều kiện |
| UC-13 | Xử lý cảnh báo | Quản lý tòa | Mở Tổng quan → xem cảnh báo theo mức độ → đi tới hóa đơn/hợp đồng/sửa chữa liên quan | — |

## 6. Truy vết

Bảng truy vết yêu cầu ↔ ca kiểm thử: [docs/KE_HOACH_KIEM_THU_RTM.md](KE_HOACH_KIEM_THU_RTM.md).
Thiết kế: [docs/UML.md](UML.md), [docs/ERD.md](ERD.md).

## 7. Ngoài phạm vi bản hiện tại

- Tách tầng repository riêng (hiện tầng service truy cập SQLite trực tiếp qua SQL có tham số).
- Kiểm thử giao diện tự động (Playwright/Selenium); hiện kiểm tra giao diện thủ công + kiểm thử HTTP.
- Cổng thanh toán trực tuyến thật (hiện là QR VietQR + đối soát thủ công).
- Triển khai lên máy chủ công khai.
