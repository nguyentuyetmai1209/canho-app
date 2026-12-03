# Quy trình phát triển

## 1. Nhánh Git

| Nhánh | Mục đích | Ai được đẩy |
|---|---|---|
| `main` | Bản ổn định, luôn chạy được và qua CI | Chỉ qua Pull Request đã duyệt |
| `tich-hop/*` | Gom và kiểm thử chung nhiều tính năng trước khi vào `main` | Trưởng nhóm |
| `feature/<ten-ngan>` | Một tính năng/phân hệ, ví dụ `feature/finance`, `feature/kanban-sua-chua` | Người phụ trách |
| `fix/<ten-ngan>` | Sửa lỗi | Người phụ trách |
| `docs/<ten-ngan>` | Chỉ sửa tài liệu | Bất kỳ ai |

Tạo nhánh từ `main` mới nhất: `git switch main && git pull && git switch -c feature/ten-tinh-nang`.

## 2. Commit

Theo Conventional Commits, mô tả tiếng Việt:

```
feat(sua-chua): thêm bảng Kanban
fix(hoa-don): không cho xóa hóa đơn đã phát hành
docs: cập nhật ERD sau migration 5
test(quan-tri): kiểm thử khóa tài khoản
```

Mỗi commit một thay đổi có nghĩa; không commit `instance/`, `.venv/`, tệp cấu hình chứa mật khẩu/số tài khoản.

## 3. Pull Request

1. Đẩy nhánh, mở PR vào `main` (hoặc nhánh `tich-hop/*`).
2. Mô tả: vấn đề, cách giải quyết, ảnh chụp giao diện nếu có, mã yêu cầu (FR-xx) và ca kiểm thử liên quan.
3. Điều kiện gộp:
   - CI xanh (toàn bộ pytest, độ phủ ≥ 80%).
   - Ít nhất 1 thành viên khác duyệt.
   - Có migration mới → đã chạy `scripts/tao_erd.py` và cập nhật `CHANGELOG.md`.
4. Gộp kiểu *Squash and merge* cho nhánh tính năng; xóa nhánh sau khi gộp.

## 4. Issue

Nhãn: `bug`, `feature`, `docs`, `test`, `security`, `uu-tien-cao`. Mỗi issue có tiêu chí hoàn thành rõ ràng; PR đóng issue
bằng `Closes #<số>`.

## 5. Phiên bản và phát hành

- SemVer: tăng MINOR khi thêm tính năng, PATCH khi sửa lỗi, MAJOR khi đổi CSDL không tương thích.
- Trước khi phát hành: cập nhật `CHANGELOG.md`, gắn tag `vX.Y.Z` trên `main`.

## 6. Định nghĩa “Hoàn thành”

- [ ] Mã + kiểm thử đơn vị/tích hợp cho luồng chính và ngoại lệ.
- [ ] Kiểm tra quyền ở backend (vai trò + phạm vi tòa) có ca kiểm thử từ chối.
- [ ] Giao diện có trạng thái rỗng/lỗi, xác nhận trước thao tác phá hủy, hiển thị được trên điện thoại.
- [ ] Tài liệu (README / SRS / RTM / CHANGELOG) được cập nhật.
