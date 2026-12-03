# Ghi chép tích hợp – nhánh `tich-hop/hoan-thien`

Ngày tích hợp: 03/12/2026. Nền: `main` cục bộ (commit a3c7947 – luồng thuê căn, giao diện ba vai trò, migration 1).

## Nguồn đã gộp

| Nhánh trên GitHub | Tác giả | Nội dung | Cách gộp |
|---|---|---|---|
| `feature/thanh-auth-security` (f9c9776) | Vũ Thị Thanh | CSRF toàn cục, phiên 30 phút, cookie an toàn, chống chuyển hướng mở, `Cache-Control: no-store`, chặn khách hết hợp đồng tạo yêu cầu sửa chữa, kiểm thử bổ sung | `git merge`; giữ nguyên logic. Giao diện chung dùng bản mới (thanh bên, tab dưới), bổ sung `csrf_token` vào **mọi** biểu mẫu POST, thêm trang lỗi 403/404 tiếng Việt |
| `feature/finance` (41645f8) | Bùi Phương Minh | Lõi tính phí `tinh_phi.py`, service ghi chỉ số – cấu hình phí – lập hóa đơn, MIG-001 (thiết kế chốt của Đức), chống ghi nhận thanh toán trùng (QD-09), kiểm thử | `git merge`; xem mục dưới |

Lịch sử commit của từng thành viên được giữ nguyên (merge commit, không squash).

## Quyết định khi gộp phần tài chính

1. **MIG-001 → migration 2** (`app/migrate.py::m002_tai_chinh`). Script SQL gốc tạo lại bảng `chi_so_dien_nuoc` (đã có từ migration 1) và chỉ cho hợp đồng `Nhap → HieuLuc → DaKetThuc`, xung đột với luồng thuê căn mới (`Nhap → ChoKy → HieuLuc`, `DaHuy`). Migration 2 giữ toàn bộ bảng, cột và trigger toàn vẹn của MIG-001, với các điều chỉnh:
   - `chi_so_dien_nuoc` được dựng lại theo quy trình 12 bước (giữ dữ liệu), thêm `ghi_chu`, ràng buộc số mới ≥ số cũ, `ky_so` thành cột sinh tự động.
   - Trigger vòng đời hợp đồng theo 5 trạng thái mới; `lich_su_hop_dong` thêm sự kiện `BenB`, `Huy` và cho phép người thực hiện rỗng (khách chưa có tài khoản điền Bên B qua mã tra cứu).
   - `ket_thuc_hop_dong` thêm `tien_coc_hoan`; `cau_hinh_phi_ky` thêm `nguon` (`NhapTay` / `TheoHopDong`).
   - Không đưa vào: trigger khóa điều khoản hợp đồng (chặn gia hạn có đổi giá đã có), `pham_vi_khach_thue` và cột `so_phong_ngu`, `mo_ta_noi_that` (trùng với `loai`, `tien_nghi`, `mo_ta` đã có), `hop_dong.phien_ban`.
   - Bản SQL gốc lưu ở `docs/thiet-ke/MIG_001_thiet_ke_chot_v1.sql` để đối chiếu. Không chạy script này trên CSDL hiện tại.
2. **Một lõi nghiệp vụ duy nhất**: `services/dien_nuoc_hoa_don.py` (của Minh) thay cho hàm ghi chỉ số và lập hóa đơn cũ trong `services/dien_nuoc.py`. Đã bổ sung: phạm vi nhiều tòa, trạng thái hợp đồng mới, sửa chỉ số khi kỳ chưa lập hóa đơn, ngày kết thúc thực tế khi tính số ngày thuê, và lấy đơn giá đã ký trong hợp đồng khi kỳ chưa có cấu hình phí riêng (ghi lại với nguồn `TheoHopDong`, không dùng giá mẫu).
3. **Một giao diện**: trang “Điện nước & dịch vụ” của người quản lý dùng service trên; trang “Đơn giá theo kỳ” thay cho `cau_hinh_phi_nhap.html`. Đường dẫn cũ `/dien-nuoc`, `/cau-hinh-phi`, `/hoa-don/lap` chuyển hướng sang trang mới. CSRF riêng của nhánh tài chính bỏ đi vì đã có CSRF toàn cục.
4. **Kiểm thử của Minh** chạy trên CSDL demo đã migrate thay vì tự áp script SQL. Tệp gốc bị lỗi mã hóa tiếng Việt (UTF-8 bị đọc thành cp1252) nên các chuỗi `match=` không khớp; đã sửa mã hóa, giữ nguyên ý nghĩa từng ca.
5. **Thay đổi hành vi so với bản trước** (đã cập nhật kiểm thử tương ứng):
   - Hóa đơn tính tiền thuê và phí dịch vụ theo số ngày thuê trong kỳ (QD-05).
   - Ngày chốt chỉ số là ngày cuối kỳ. Phải xác nhận đọc trên cùng công tơ, và kỳ đầu phải ghi căn cứ.
   - Hóa đơn được lập từ ngày 01 tháng sau kỳ, không lập cho kỳ hợp đồng chưa bắt đầu.

## Bổ sung để đủ yêu cầu bảng phân công

| Hạng mục (bảng phân công) | Bổ sung |
|---|---|
| Hải Long – CRUD căn hộ/khách thuê, lập/gia hạn/**kết thúc** hợp đồng | Thêm/sửa/xóa căn (`services/ho_so.py`); sửa hồ sơ khách; kết thúc hợp đồng có biên bản (ngày thực tế, lý do, cọc hoàn, cần sửa chữa → căn Bảo trì); nhật ký hợp đồng ở mọi bước |
| Thanh – kiểm tra quyền cho routes mới | Mọi route mới dùng `chi_quan_ly` + kiểm tra phạm vi ở service; kiểm thử TC-TH-12..14 |
| Mai – sửa chữa: ảnh an toàn, khách hết hợp đồng, phạm vi | Kiểm tra chữ ký tệp JPG/PNG, xóa tệp khi yêu cầu không tạo được, xem ảnh qua route có phân quyền; xem `docs/SUA_CHUA_checklist_demo.md` |
| Hoàng Long / Trung – kiểm thử tài chính, auth | TC-TH-06..11, TC-MG-04 |
| Ước – Test Plan, RTM, báo cáo kiểm thử | `docs/KE_HOACH_KIEM_THU_RTM.md`, `reports/ket-qua-kiem-thu-v5.txt` |

## Bổ sung CNPM-PSE.G202 (bộ dữ liệu `Bo_du_lieu_quan_ly_can_ho.xlsx`)

| Hạng mục | Thực hiện |
|---|---|
| Dữ liệu | Migration 3: loại phòng, số tầng/phòng mỗi tầng, quản lý tòa; seed 592 phòng, giữ mã KH/LX/HS/HD/QL; chạy lại không trùng (`app/seed_pse.py`) |
| Khách chưa thuê | Lọc phòng theo tòa/loại/giá, hiện cọc; đặt lịch có email; thông báo lịch xem có link Google Maps lưu trong ứng dụng |
| Hồ sơ – hợp đồng | Kết quả xem (đã xem → khách tự trả lời đồng ý/không thuê; quản lý ghi thay; hủy); hồ sơ qua mã truy cập; điều khoản v1.0; PDF tiếng Việt lưu `instance/hop_dong_pdf/` kèm SHA-256; quản lý xác nhận đã ký; cọc theo dõi riêng |
| Hóa đơn – thanh toán | Hóa đơn tháng tiền phòng + điện (nháp → phát hành); QR demo hoặc VietQR từ cấu hình; đối soát theo mã giao dịch, không ghi trùng |
| Email | Gửi thông báo qua SMTP (cấu hình `MAIL_*` trong `instance/config.py`), ghi kết quả thật, gửi lại ở “Thông báo đã tạo” (migration 4) |
| Kiểm thử | `tests/test_pse.py` TC-PSE-01..20; tổng 187/187 đạt (gồm `tests/test_quan_tri.py` TC_QT_01..10) |

## Việc chưa làm

- Chưa đẩy lên GitHub và chưa tạo Pull Request.
- Chưa kiểm thử thủ công trên Windows, Safari iOS và Chrome Android. Phần responsive mới kiểm tra trên trình duyệt máy Mac.
- Chưa có: gửi SMS (email gửi được khi cấu hình SMTP), đối soát tự động cho hóa đơn tháng (tiền cọc đã tự ghi nhận qua webhook SePay; hóa đơn vẫn đối soát tay), giới hạn số lần tra cứu mã, kiểm thử tải đồng thời thật.
