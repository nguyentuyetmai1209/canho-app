# UML – CNPM-PSE.G202

Các sơ đồ viết bằng Mermaid (GitHub hiển thị trực tiếp). Trạng thái và luồng lấy **từ mã nguồn**: `app/services/cho_thue.py`,
`repair.py`, `finance.py`, `hoa_don_thang.py`. Sơ đồ ERD sinh tự động: [ERD.md](ERD.md).

## 1. Sơ đồ ca sử dụng

```mermaid
flowchart LR
    KV([Khách vãng lai])
    KT([Khách thuê])
    NV([Nhân viên])
    QL([Quản lý tòa])
    QT([Quản trị])
    HT([Hệ thống / cron])

    subgraph CNPM-PSE.G202
      UC1((Xem phòng trống))
      UC2((Đặt lịch xem))
      UC3((Điền hồ sơ Bên B, xem PDF))
      UC4((Xác nhận lịch, ghi kết quả xem))
      UC5((Xác nhận ký, thu cọc))
      UC6((Gia hạn / kết thúc hợp đồng))
      UC7((Ghi điện nước))
      UC8((Lập & phát hành hóa đơn))
      UC9((Thanh toán QR, báo chuyển khoản))
      UC10((Đối soát thanh toán))
      UC11((Báo sửa chữa))
      UC12((Xử lý sửa chữa – Kanban))
      UC13((Xem tổng quan, báo cáo))
      UC14((Quản lý tài khoản))
      UC15((Xem nhật ký thao tác))
      UC16((Nhắc hợp đồng sắp hết hạn))
      UC17((Gửi thông báo email))
    end

    KV --- UC1 & UC2 & UC3
    KT --- UC9 & UC11
    NV --- UC7 & UC8 & UC10
    QL --- UC4 & UC5 & UC6 & UC7 & UC8 & UC10 & UC12 & UC13
    QT --- UC13 & UC14 & UC15
    HT --- UC16 & UC17
    UC4 -. include .-> UC17
    UC8 -. include .-> UC17
    UC16 -. include .-> UC17
```

Quản trị kế thừa mọi quyền của Quản lý tòa trên tất cả các tòa.

## 2. Sơ đồ hoạt động – Thanh toán hóa đơn

```mermaid
flowchart TD
    A[Quản lý/Nhân viên phát hành hóa đơn] --> B[Tạo thông báo + xếp email]
    B --> C{Khách mở hóa đơn}
    C -->|Tiền mặt| D[Quản lý ghi nhận thanh toán]
    C -->|Chuyển khoản| E[Quét mã QR VietQR]
    E --> F[Khách bấm 'Đã chuyển khoản' + mã GD]
    F --> G[Báo chuyển khoản: Chờ xác nhận]
    G --> H{Quản lý đối soát sao kê}
    H -->|Khớp| I[Ghi thanh_toan + khóa mã GD]
    H -->|Không khớp| J[Từ chối + lý do]
    I --> K{Mã GD đã ghi trước đó?}
    K -->|Có| L[Trigger chặn – không ghi trùng]
    K -->|Không| M{Đủ số tiền?}
    D --> M
    M -->|Đủ| N[DaThanhToan]
    M -->|Thiếu| O[MotPhan – còn công nợ]
```

## 3. Sơ đồ tuần tự – Xác nhận lịch xem và gửi email

```mermaid
sequenceDiagram
    actor QL as Quản lý tòa
    participant R as routes/quan_ly.hen_lich
    participant P as phan_quyen
    participant S as services/cho_thue
    participant TB as services/thong_bao
    participant DB as SQLite
    participant AR as after_request
    participant SMTP as Máy chủ SMTP

    QL->>R: POST /quan-ly/yeu-cau-thue/{id}/hen-lich (+ csrf_token)
    R->>P: kiểm tra vai trò + phạm vi tòa
    P-->>R: hợp lệ (ngoài tòa → 403)
    R->>S: hen_lich(yc, thời gian)
    S->>DB: UPDATE yeu_cau_thue SET trang_thai='DaHenLich'
    S->>TB: tao(thông báo có link Google Maps)
    TB->>DB: INSERT thong_bao (trang_thai_gui='LuuTrongUngDung')
    TB-->>TB: g.email_cho_gui.append(tb_id)
    R->>DB: COMMIT
    R-->>QL: 302 + flash
    AR->>DB: INSERT nhat_ky_thao_tac (Hẹn lịch xem, ThanhCong)
    AR->>SMTP: gui_hang_cho() – chỉ thông báo còn trong CSDL
    SMTP-->>AR: OK / lỗi
    AR->>DB: UPDATE thong_bao SET trang_thai_gui='DaGuiEmail' | 'GuiEmailLoi', loi_gui
```

## 4. Sơ đồ lớp (tầng nghiệp vụ)

```mermaid
classDiagram
    class TaiKhoan {
      +id
      +ten_dang_nhap
      +vai_tro: QuanLy|KhachThue
      +chuc_vu: QuanTri|QuanLyToa|NhanVien
      +pham_vi: "A,B,C"
      +trang_thai
    }
    class ToaNha { +ma_toa +dia_chi }
    class CanHo { +ma_can_ho +tang +dien_tich +gia_thue +trang_thai }
    class KhachThue { +ma_khach +ho_ten +so_dien_thoai +email }
    class YeuCauThue { +ma_tra_cuu +thoi_gian_xem +trang_thai }
    class HopDong { +ma_hop_dong +ngay_bat_dau +ngay_ket_thuc +tien_coc +trang_thai }
    class HoaDon { +ma_hoa_don +ky +tong_tien +han_thanh_toan +trang_thai }
    class ChiTietHoaDon { +loai +so_luong +don_gia +thanh_tien }
    class ThanhToan { +so_tien +phuong_thuc +ma_giao_dich +ngay_thanh_toan }
    class YeuCauSuaChua { +tieu_de +uu_tien +trang_thai +chi_phi }
    class ThongBao { +tieu_de +kenh +trang_thai_gui +loi_gui }
    class NhatKyThaoTac { +hanh_dong +doi_tuong +ket_qua +dia_chi_ip +thoi_diem }

    ToaNha "1" --> "*" CanHo
    CanHo "1" --> "*" YeuCauThue
    CanHo "1" --> "*" HopDong
    KhachThue "1" --> "*" HopDong
    KhachThue "1" --> "0..1" TaiKhoan
    HopDong "1" --> "*" HoaDon
    HoaDon "1" *-- "*" ChiTietHoaDon
    HoaDon "1" --> "*" ThanhToan
    CanHo "1" --> "*" YeuCauSuaChua
    KhachThue "1" --> "*" ThongBao
    TaiKhoan "1" --> "*" NhatKyThaoTac

    class phan_quyen {
      <<service>>
      +la_quan_ly(tk)
      +la_quan_tri(tk)
      +la_nhan_vien(tk)
      +sql_toa(tk)
    }
    class finance { <<service>> +danh_sach_hoa_don() +ghi_nhan_thanh_toan() +bao_chuyen_khoan() +xu_ly_chuyen_khoan() }
    class repair { <<service>> +tao_yeu_cau() +chuyen_trang_thai() +COT_KANBAN }
    class nhac_han { <<service>> +nhac_het_han(conn, hom_nay, dk_toa) }
    class email_gui { <<service>> +gui_hang_cho() +gui_thong_bao() }
    class nhat_ky { <<service>> +ghi() +ghi_theo_request() +danh_sach() }
```

## 5. Sơ đồ trạng thái

### 5.1 Hợp đồng

```mermaid
stateDiagram-v2
    [*] --> Nhap: quản lý chốt căn
    Nhap --> ChoKy: khách điền Bên B
    ChoKy --> HieuLuc: quản lý xác nhận đã ký
    Nhap --> DaHuy
    ChoKy --> DaHuy
    HieuLuc --> HieuLuc: gia hạn (ghi gia_han_hop_dong)
    HieuLuc --> DaKetThuc: kết thúc + thanh lý cọc
    DaKetThuc --> [*]
    DaHuy --> [*]
```

### 5.2 Hóa đơn

```mermaid
stateDiagram-v2
    [*] --> Nhap: lưu nháp
    Nhap --> [*]: xóa (chỉ khi nháp)
    Nhap --> ChuaThanhToan: phát hành
    ChuaThanhToan --> MotPhan: thu một phần
    ChuaThanhToan --> DaThanhToan: thu đủ
    MotPhan --> DaThanhToan: thu đủ
    ChuaThanhToan --> QuaHan: quá hạn (hiển thị)
    QuaHan --> DaThanhToan
```

Hóa đơn đã phát hành không xóa được (trigger CSDL). “Quá hạn” là trạng thái hiển thị, tính từ `han_thanh_toan`.

### 5.3 Yêu cầu sửa chữa

```mermaid
stateDiagram-v2
    [*] --> ChoTiepNhan: khách gửi
    ChoTiepNhan --> DaTiepNhan: quản lý
    ChoTiepNhan --> TuChoi: quản lý (bắt buộc lý do)
    ChoTiepNhan --> DaHuy: quản lý (bắt buộc lý do)
    DaTiepNhan --> DangXuLy: quản lý
    DaTiepNhan --> DaHuy: quản lý (lý do)
    DangXuLy --> ChoXacNhan: quản lý (bắt buộc kết quả)
    DangXuLy --> DaHuy: quản lý (lý do)
    ChoXacNhan --> HoanThanh: khách xác nhận
    ChoXacNhan --> DangXuLy: khách phản hồi chưa đạt
    HoanThanh --> [*]
    TuChoi --> [*]
    DaHuy --> [*]
```

Cột Kanban: **Mới** (ChoTiepNhan) · **Đang xử lý** (DaTiepNhan, DangXuLy) · **Chờ khách xác nhận** · **Đã đóng**.

## 6. Sơ đồ thành phần (kiến trúc phân tầng)

```mermaid
flowchart TB
    subgraph Trinh_bay[Tầng trình bày]
      T[Jinja2 templates + style.css]
    end
    subgraph Dieu_khien[Tầng điều khiển – app/routes]
      R1[auth] --- R2[cong_khai] --- R3[khach] --- R4[quan_ly] --- R5[finance] --- R6[repair] --- R7[quan_tri]
    end
    subgraph Nghiep_vu[Tầng nghiệp vụ – app/services]
      S1[cho_thue] --- S2[finance / hoa_don_thang] --- S3[repair] --- S4[thong_bao / email_gui]
      S5[phan_quyen] --- S6[nhat_ky] --- S7[nhac_han] --- S8[bao_cao]
    end
    subgraph Du_lieu[Tầng dữ liệu]
      D1[(SQLite + migration + trigger)]
      D2[instance/uploads – ảnh sửa chữa]
      D3[instance/hop_dong_pdf]
    end
    T --> Dieu_khien --> Nghiep_vu --> D1
    S3 --> D2
    S1 --> D3
    S4 --> SMTP[[Máy chủ SMTP]]
```

Quy ước: route chỉ đọc form, gọi service và render; quy tắc nghiệp vụ và kiểm tra quyền dữ liệu nằm trong service; ràng
buộc toàn vẹn cuối cùng nằm ở CSDL (CHECK/FK/trigger).

## 7. Sơ đồ triển khai

```mermaid
flowchart LR
    B[Trình duyệt<br/>desktop / điện thoại] -- HTTP(S) --> G
    subgraph Docker container
      G[flask run<br/>cổng 5000] --> A[Ứng dụng Flask]
      A --> V[(Volume /app/instance<br/>canho.sqlite3, PDF, ảnh, config.py)]
    end
    A -- SMTP 587/465 --> M[Máy chủ email]
    C[Cron: flask nhac-han] --> A
    GH[GitHub Actions CI] -. pytest + coverage .-> R[(Repository)]
```
