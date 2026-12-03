# ERD – Cơ sở dữ liệu CNPM-PSE.G202

> Sinh tự động bởi `scripts/tao_erd.py` từ lược đồ thật ở **phiên bản migration 8**. Không sửa tay – chạy lại script sau mỗi migration.

Tổng cộng **29 bảng**.

## Sơ đồ quan hệ

```mermaid
erDiagram
    anh_dinh_kem {
        INTEGER id PK
        INTEGER yeu_cau_id FK
        TEXT ten_tep
        TEXT loai
    }
    bao_chuyen_khoan {
        INTEGER id PK
        INTEGER hoa_don_id FK
        INTEGER so_tien
        TEXT ngay_chuyen
        TEXT noi_dung
        TEXT trang_thai
        TEXT ly_do
        INTEGER thanh_toan_id FK
        INTEGER nguoi_bao FK
        TEXT thoi_diem_bao
    }
    can_ho {
        INTEGER id PK
        TEXT ma_can_ho UK
        TEXT so_can_ho
        TEXT toa_nha FK
        INTEGER tang
        REAL dien_tich
        INTEGER gia_niem_yet
        TEXT trang_thai
        TEXT loai
        TEXT tien_nghi
        TEXT mo_ta
        TEXT anh
        TEXT ma_loai FK
        INTEGER so_thang_coc
    }
    cau_hinh_phi_ky {
        INTEGER id PK
        INTEGER hop_dong_id FK
        TEXT ky
        INTEGER don_gia_dien
        INTEGER don_gia_nuoc
        INTEGER phi_dich_vu
        TEXT nguon
        INTEGER nguoi_xac_nhan FK
        TEXT thoi_diem
    }
    chi_so_dien_nuoc {
        INTEGER id PK
        INTEGER can_ho_id FK
        TEXT ky
        REAL dien_cu
        REAL dien_moi
        REAL nuoc_cu
        REAL nuoc_moi
        TEXT ngay_ghi
        INTEGER nguoi_ghi FK
        TEXT ghi_chu
    }
    chi_tiet_hoa_don {
        INTEGER id PK
        INTEGER hoa_don_id FK
        TEXT khoan_muc
        REAL so_luong
        INTEGER don_gia
        INTEGER thanh_tien
        TEXT mo_ta
    }
    gia_han_hop_dong {
        INTEGER id PK
        INTEGER hop_dong_id FK
        TEXT ngay_gia_han
        TEXT tu_ngay
        TEXT den_ngay
        INTEGER gia_thue
        TEXT ghi_chu
    }
    hang_muc_kiem_tra {
        INTEGER id PK
        INTEGER hop_dong_id FK
        TEXT hang_muc
        TEXT tinh_trang
        INTEGER chi_phi
        TEXT ghi_chu
    }
    ho_so_thue {
        INTEGER id PK
        TEXT ma_ho_so UK
        INTEGER yeu_cau_thue_id FK,UK
        INTEGER khach_thue_id FK
        INTEGER can_ho_id FK
        TEXT ma_truy_cap UK
        TEXT ho_ten
        TEXT ngay_sinh
        TEXT so_giay_to
        TEXT ngay_cap
        TEXT noi_cap
        TEXT dia_chi
        TEXT so_dien_thoai
        TEXT email
        INTEGER so_nguoi_o
        TEXT ngay_bat_dau
        INTEGER thoi_han_thang
        TEXT dieu_khoan_phien_ban
        TEXT thoi_diem_dong_y
        TEXT trang_thai
        INTEGER hop_dong_id FK,UK
        INTEGER nguoi_cho_phep FK
        TEXT ngay_tao
        TEXT het_han_truy_cap
        TEXT thu_hoi_luc
        INTEGER nguoi_thu_hoi FK
    }
    hoa_don {
        INTEGER id PK
        TEXT ma_hoa_don UK
        INTEGER hop_dong_id FK
        TEXT ky
        TEXT ngay_lap
        TEXT han_thanh_toan
        INTEGER tong_tien
        TEXT trang_thai
        TEXT trang_thai_phat_hanh
        TEXT ngay_phat_hanh
        INTEGER nguoi_phat_hanh FK
        REAL chi_so_dien_dau
        REAL chi_so_dien_cuoi
        INTEGER don_gia_dien
        INTEGER gia_thue_ap_dung
        TEXT noi_dung_ck UK
        REAL chi_so_nuoc_dau
        REAL chi_so_nuoc_cuoi
    }
    hop_dong {
        INTEGER id PK
        TEXT ma_hop_dong UK
        INTEGER can_ho_id FK,UK
        INTEGER khach_thue_id FK
        TEXT ngay_lap
        TEXT ngay_bat_dau
        TEXT ngay_ket_thuc
        INTEGER gia_thue
        INTEGER tien_coc
        INTEGER han_thanh_toan
        TEXT trang_thai
        TEXT ngay_ky
        TEXT ben_a_ten
        TEXT ben_a_so_giay_to
        TEXT ben_a_dia_chi
        TEXT ben_a_dien_thoai
        TEXT dia_chi_can_ho
        TEXT ben_b_ho_ten
        TEXT ben_b_so_giay_to
        TEXT ben_b_ngay_cap
        TEXT ben_b_noi_cap
        TEXT ben_b_dia_chi
        TEXT ben_b_dien_thoai
        INTEGER yeu_cau_thue_id
        INTEGER ho_so_thue_id FK,UK
        INTEGER so_thang_coc
        TEXT trang_thai_coc
        TEXT ngay_thu_coc
        INTEGER nguoi_ghi_coc FK
        TEXT dieu_khoan_phien_ban
        TEXT thoi_diem_dong_y
        TEXT ten_pdf
        TEXT sha256_pdf
        TEXT thoi_diem_tao_pdf
        INTEGER nguoi_xac_nhan_ky FK
        TEXT thoi_diem_xac_nhan_ky
        INTEGER so_nguoi_o
        TEXT ben_b_ngay_sinh
        TEXT ben_b_email
    }
    ket_thuc_hop_dong {
        INTEGER hop_dong_id PK,FK
        TEXT ngay_thuc_te
        TEXT ly_do
        INTEGER can_sua_chua
        INTEGER tien_coc_hoan
        INTEGER nguoi_xac_nhan FK
        TEXT thoi_diem
    }
    khach_thue {
        INTEGER id PK
        TEXT ma_khach UK
        TEXT ho_ten
        TEXT ngay_sinh
        TEXT so_giay_to UK
        TEXT ngay_cap
        TEXT noi_cap
        TEXT so_dien_thoai
        TEXT email
        TEXT dia_chi
        TEXT trang_thai
    }
    khoa_ghi_nhan_thanh_toan {
        TEXT ma_yeu_cau PK,UK
        INTEGER thanh_toan_id FK,UK
        INTEGER hoa_don_id FK
        INTEGER nguoi_ghi FK
        TEXT thoi_diem
    }
    lich_su_du_lieu {
        INTEGER id PK
        TEXT bang
        INTEGER ban_ghi_id
        TEXT thao_tac
        TEXT du_lieu_truoc
        TEXT du_lieu_sau
        INTEGER tai_khoan_id FK
        TEXT ma_yeu_cau
        TEXT thoi_diem
    }
    lich_su_hop_dong {
        INTEGER id PK
        INTEGER hop_dong_id FK
        TEXT su_kien
        TEXT ngay_ket_thuc_cu
        TEXT ngay_ket_thuc_moi
        TEXT trang_thai_cu
        TEXT trang_thai_moi
        TEXT ly_do
        INTEGER nguoi_thuc_hien FK
        TEXT thoi_diem
    }
    lich_su_xu_ly {
        INTEGER id PK
        INTEGER yeu_cau_id FK
        TEXT thoi_diem
        TEXT trang_thai_cu
        TEXT trang_thai_moi
        TEXT noi_dung
        INTEGER nguoi_thuc_hien FK
    }
    loai_phong {
        TEXT ma PK,UK
        TEXT toa_nha FK
        TEXT ten
        REAL dien_tich
        INTEGER gia_thue
        INTEGER so_thang_coc
        INTEGER tu_so
        INTEGER den_so
    }
    nguon_lap_hoa_don {
        INTEGER hoa_don_id PK,FK
        INTEGER chi_so_id FK
        INTEGER cau_hinh_phi_id FK
        TEXT tu_ngay
        TEXT den_ngay
        INTEGER so_ngay_thue
        INTEGER so_ngay_thang
        TEXT thoi_diem
    }
    nhat_ky_thao_tac {
        INTEGER id PK
        INTEGER tai_khoan_id FK
        TEXT ten_dang_nhap
        TEXT vai_tro
        TEXT hanh_dong
        TEXT doi_tuong
        TEXT doi_tuong_id
        TEXT chi_tiet
        TEXT ket_qua
        TEXT dia_chi_ip
        TEXT thoi_diem
        TEXT ma_yeu_cau
    }
    phi_hop_dong {
        INTEGER id PK
        INTEGER hop_dong_id FK
        TEXT loai
        TEXT ten
        INTEGER don_gia
        TEXT don_vi
    }
    phien_ban_csdl {
        INTEGER phien_ban
        TEXT thoi_diem
    }
    quyet_toan_tra_phong {
        INTEGER hop_dong_id PK,FK
        TEXT ngay_tra_phong
        REAL chi_so_dien_chot
        REAL chi_so_nuoc_chot
        INTEGER so_ngay_chua_tinh
        INTEGER tien_phong_cuoi
        INTEGER tien_dien_nuoc_cuoi
        INTEGER cong_no_hoa_don
        INTEGER khau_tru_hu_hong
        INTEGER tien_coc
        INTEGER tien_hoan
        INTEGER khach_tra_them
        TEXT ghi_chu
        INTEGER nguoi_lap FK
        TEXT thoi_diem
    }
    tai_khoan {
        INTEGER id PK
        TEXT ten_dang_nhap UK
        TEXT mat_khau_ma_hoa
        TEXT vai_tro
        INTEGER trang_thai
        INTEGER khach_thue_id FK,UK
        TEXT pham_vi
        INTEGER phai_doi_mat_khau
        TEXT ho_ten
        TEXT email
        TEXT ma_nhan_vien
        TEXT chuc_vu
    }
    thanh_toan {
        INTEGER id PK
        INTEGER hoa_don_id FK
        TEXT ngay_thanh_toan
        INTEGER so_tien
        TEXT phuong_thuc
        TEXT ghi_chu
        INTEGER nguoi_ghi_nhan FK
        TEXT thoi_diem_ghi
        TEXT ma_giao_dich UK
        TEXT nguon_xac_nhan
    }
    thong_bao {
        INTEGER id PK
        TEXT loai
        INTEGER yeu_cau_thue_id FK
        INTEGER khach_thue_id FK
        INTEGER hoa_don_id FK
        TEXT nguoi_nhan
        TEXT dia_chi_nhan
        TEXT tieu_de
        TEXT noi_dung
        TEXT lien_ket
        TEXT kenh
        TEXT trang_thai_gui
        INTEGER nguoi_tao FK
        TEXT thoi_diem
        TEXT thoi_diem_gui
        TEXT loi_gui
    }
    toa_nha {
        TEXT ma PK,UK
        TEXT ten
        TEXT dia_chi
        INTEGER so_tang
        INTEGER phong_moi_tang
        TEXT ma_quan_ly
    }
    yeu_cau_sua_chua {
        INTEGER id PK
        TEXT ma_yeu_cau UK
        INTEGER can_ho_id FK
        INTEGER khach_thue_id FK
        TEXT tieu_de
        TEXT noi_dung
        TEXT muc_uu_tien
        TEXT thoi_gian_co_mat
        TEXT nguon_tiep_nhan
        TEXT trang_thai
        INTEGER nguoi_tao FK
        TEXT nguoi_thuc_hien_sua
        TEXT ket_qua_xu_ly
        INTEGER chi_phi
        TEXT ben_chiu_chi_phi
        TEXT ngay_gui
        INTEGER phien_ban
    }
    yeu_cau_thue {
        INTEGER id PK
        TEXT ma_tra_cuu UK
        TEXT ma_lich UK
        INTEGER can_ho_id FK
        INTEGER khach_thue_id FK
        TEXT ho_ten
        TEXT so_dien_thoai
        TEXT email
        TEXT thoi_gian_muon
        TEXT lich_hen
        TEXT ghi_chu
        TEXT trang_thai
        TEXT ly_do_huy
        INTEGER nguoi_xac_nhan_lich FK
        TEXT thoi_diem_ket_qua
        INTEGER nguoi_ghi_ket_qua FK
        INTEGER hop_dong_id FK
        TEXT ngay_tao
        TEXT thoi_diem_da_xem
        INTEGER khach_tu_tra_loi
        TEXT thoi_diem_dong_y_dieu_kien
        INTEGER tien_coc_dat
        TEXT noi_dung_ck_coc
        TEXT trang_thai_coc
        TEXT thoi_diem_bao_coc
        TEXT thoi_diem_nhan_coc
        INTEGER nguoi_nhan_coc FK
        TEXT ma_gd_coc
    }
    can_ho ||--|{ chi_so_dien_nuoc : "can_ho_id"
    can_ho ||--|{ ho_so_thue : "can_ho_id"
    can_ho ||--|{ hop_dong : "can_ho_id"
    can_ho ||--|{ yeu_cau_sua_chua : "can_ho_id"
    can_ho ||--|{ yeu_cau_thue : "can_ho_id"
    cau_hinh_phi_ky ||--|{ nguon_lap_hoa_don : "cau_hinh_phi_id"
    chi_so_dien_nuoc ||--|{ nguon_lap_hoa_don : "chi_so_id"
    ho_so_thue ||--o{ hop_dong : "ho_so_thue_id"
    hoa_don ||--o{ nguon_lap_hoa_don : "hoa_don_id"
    hoa_don ||--o{ thong_bao : "hoa_don_id"
    hoa_don ||--|{ bao_chuyen_khoan : "hoa_don_id"
    hoa_don ||--|{ chi_tiet_hoa_don : "hoa_don_id"
    hoa_don ||--|{ khoa_ghi_nhan_thanh_toan : "hoa_don_id"
    hoa_don ||--|{ thanh_toan : "hoa_don_id"
    hop_dong ||--o{ ho_so_thue : "hop_dong_id"
    hop_dong ||--o{ ket_thuc_hop_dong : "hop_dong_id"
    hop_dong ||--o{ quyet_toan_tra_phong : "hop_dong_id"
    hop_dong ||--o{ yeu_cau_thue : "hop_dong_id"
    hop_dong ||--|{ cau_hinh_phi_ky : "hop_dong_id"
    hop_dong ||--|{ gia_han_hop_dong : "hop_dong_id"
    hop_dong ||--|{ hoa_don : "hop_dong_id"
    hop_dong ||--|{ lich_su_hop_dong : "hop_dong_id"
    hop_dong ||--|{ phi_hop_dong : "hop_dong_id"
    khach_thue ||--o{ hop_dong : "khach_thue_id"
    khach_thue ||--o{ tai_khoan : "khach_thue_id"
    khach_thue ||--o{ thong_bao : "khach_thue_id"
    khach_thue ||--o{ yeu_cau_thue : "khach_thue_id"
    khach_thue ||--|{ ho_so_thue : "khach_thue_id"
    khach_thue ||--|{ yeu_cau_sua_chua : "khach_thue_id"
    loai_phong ||--o{ can_ho : "ma_loai"
    quyet_toan_tra_phong ||--|{ hang_muc_kiem_tra : "hop_dong_id"
    tai_khoan ||--o{ ho_so_thue : "nguoi_cho_phep"
    tai_khoan ||--o{ ho_so_thue : "nguoi_thu_hoi"
    tai_khoan ||--o{ hoa_don : "nguoi_phat_hanh"
    tai_khoan ||--o{ hop_dong : "nguoi_ghi_coc"
    tai_khoan ||--o{ hop_dong : "nguoi_xac_nhan_ky"
    tai_khoan ||--o{ lich_su_du_lieu : "tai_khoan_id"
    tai_khoan ||--o{ lich_su_hop_dong : "nguoi_thuc_hien"
    tai_khoan ||--o{ nhat_ky_thao_tac : "tai_khoan_id"
    tai_khoan ||--o{ thong_bao : "nguoi_tao"
    tai_khoan ||--o{ yeu_cau_thue : "nguoi_ghi_ket_qua"
    tai_khoan ||--o{ yeu_cau_thue : "nguoi_nhan_coc"
    tai_khoan ||--o{ yeu_cau_thue : "nguoi_xac_nhan_lich"
    tai_khoan ||--|{ bao_chuyen_khoan : "nguoi_bao"
    tai_khoan ||--|{ cau_hinh_phi_ky : "nguoi_xac_nhan"
    tai_khoan ||--|{ chi_so_dien_nuoc : "nguoi_ghi"
    tai_khoan ||--|{ ket_thuc_hop_dong : "nguoi_xac_nhan"
    tai_khoan ||--|{ khoa_ghi_nhan_thanh_toan : "nguoi_ghi"
    tai_khoan ||--|{ lich_su_xu_ly : "nguoi_thuc_hien"
    tai_khoan ||--|{ quyet_toan_tra_phong : "nguoi_lap"
    tai_khoan ||--|{ thanh_toan : "nguoi_ghi_nhan"
    tai_khoan ||--|{ yeu_cau_sua_chua : "nguoi_tao"
    thanh_toan ||--o{ bao_chuyen_khoan : "thanh_toan_id"
    thanh_toan ||--|{ khoa_ghi_nhan_thanh_toan : "thanh_toan_id"
    toa_nha ||--|{ can_ho : "toa_nha"
    toa_nha ||--|{ loai_phong : "toa_nha"
    yeu_cau_sua_chua ||--|{ anh_dinh_kem : "yeu_cau_id"
    yeu_cau_sua_chua ||--|{ lich_su_xu_ly : "yeu_cau_id"
    yeu_cau_thue ||--o{ thong_bao : "yeu_cau_thue_id"
    yeu_cau_thue ||--|{ ho_so_thue : "yeu_cau_thue_id"
```

Ký hiệu: `PK` khóa chính, `FK` khóa ngoại, `UK` duy nhất. `||--|{` khóa ngoại bắt buộc (NOT NULL), `||--o{` khóa ngoại tùy chọn.

## Ràng buộc theo bảng

| Bảng | Số cột | FK | CHECK | UNIQUE |
|---|---|---|---|---|
| `anh_dinh_kem` | 4 | 1 | 1 | 0 |
| `bao_chuyen_khoan` | 10 | 3 | 2 | 0 |
| `can_ho` | 14 | 2 | 4 | 1 |
| `cau_hinh_phi_ky` | 9 | 2 | 5 | 1 |
| `chi_so_dien_nuoc` | 10 | 2 | 5 | 1 |
| `chi_tiet_hoa_don` | 7 | 1 | 4 | 0 |
| `gia_han_hop_dong` | 7 | 1 | 2 | 0 |
| `hang_muc_kiem_tra` | 6 | 1 | 4 | 0 |
| `ho_so_thue` | 26 | 6 | 5 | 4 |
| `hoa_don` | 18 | 2 | 9 | 3 |
| `hop_dong` | 39 | 5 | 8 | 3 |
| `ket_thuc_hop_dong` | 7 | 2 | 3 | 0 |
| `khach_thue` | 11 | 0 | 1 | 2 |
| `khoa_ghi_nhan_thanh_toan` | 5 | 3 | 1 | 2 |
| `lich_su_du_lieu` | 9 | 1 | 3 | 0 |
| `lich_su_hop_dong` | 10 | 2 | 3 | 0 |
| `lich_su_xu_ly` | 7 | 2 | 0 | 0 |
| `loai_phong` | 8 | 1 | 4 | 1 |
| `nguon_lap_hoa_don` | 8 | 3 | 3 | 0 |
| `nhat_ky_thao_tac` | 12 | 1 | 1 | 0 |
| `phi_hop_dong` | 6 | 1 | 2 | 0 |
| `phien_ban_csdl` | 2 | 0 | 0 | 0 |
| `quyet_toan_tra_phong` | 15 | 2 | 12 | 0 |
| `tai_khoan` | 12 | 1 | 3 | 2 |
| `thanh_toan` | 10 | 2 | 3 | 1 |
| `thong_bao` | 16 | 4 | 4 | 0 |
| `toa_nha` | 6 | 0 | 0 | 1 |
| `yeu_cau_sua_chua` | 17 | 3 | 6 | 1 |
| `yeu_cau_thue` | 28 | 6 | 4 | 2 |

## Chỉ mục (22)

| Chỉ mục | Bảng |
|---|---|
| `ix_can_ho_loc` | `can_ho` |
| `ix_hang_muc_hop_dong` | `hang_muc_kiem_tra` |
| `ux_hoa_don_noi_dung_ck` | `hoa_don` |
| `ix_hop_dong_can_ho` | `hop_dong` |
| `ux_hop_dong_dang_giu` | `hop_dong` |
| `ux_hop_dong_hieu_luc` | `hop_dong` |
| `ux_hop_dong_ho_so` | `hop_dong` |
| `ix_lich_su_du_lieu_ban_ghi` | `lich_su_du_lieu` |
| `ix_lich_su_du_lieu_yeu_cau` | `lich_su_du_lieu` |
| `ix_lich_su_hop_dong` | `lich_su_hop_dong` |
| `ix_lich_su_yeu_cau` | `lich_su_xu_ly` |
| `ix_nguon_cau_hinh` | `nguon_lap_hoa_don` |
| `ix_nguon_chi_so` | `nguon_lap_hoa_don` |
| `ix_nhat_ky_tai_khoan` | `nhat_ky_thao_tac` |
| `ix_nhat_ky_thoi_diem` | `nhat_ky_thao_tac` |
| `ix_nhat_ky_yeu_cau` | `nhat_ky_thao_tac` |
| `ix_thanh_toan_hoa_don` | `thanh_toan` |
| `ux_thanh_toan_ma_gd` | `thanh_toan` |
| `ix_thong_bao_khach` | `thong_bao` |
| `ix_thong_bao_yc` | `thong_bao` |
| `ix_yeu_cau_can_ho` | `yeu_cau_sua_chua` |
| `ix_yeu_cau_thue_can_ho` | `yeu_cau_thue` |

## Trigger bảo vệ dữ liệu (60)

Dữ liệu tài chính và nhật ký không được xóa/sửa tùy tiện – được ép ở mức CSDL, không chỉ ở giao diện.

| Trigger | Bảng | Thông điệp chặn |
|---|---|---|
| `trg_can_ho_khong_lech` | `can_ho` | Căn có hợp đồng hiệu lực phải ở trạng thái Đang thuê |
| `trg_hop_le_can_ho_insert` | `can_ho` | Ngày không hợp lệ hoặc số tiền không phải số nguyên |
| `trg_hop_le_can_ho_update` | `can_ho` | Ngày không hợp lệ hoặc số tiền không phải số nguyên |
| `trg_phi_khoa_sua` | `cau_hinh_phi_ky` | Cấu hình phí đã dùng để lập hóa đơn |
| `trg_phi_khoa_xoa` | `cau_hinh_phi_ky` | Cấu hình phí đã dùng để lập hóa đơn |
| `trg_chi_so_khoa_sua` | `chi_so_dien_nuoc` | Chỉ số đã dùng để lập hóa đơn |
| `trg_chi_so_khoa_xoa` | `chi_so_dien_nuoc` | Chỉ số đã dùng để lập hóa đơn |
| `trg_hop_le_chi_so_dien_nuoc_insert` | `chi_so_dien_nuoc` | Ngày không hợp lệ hoặc số tiền không phải số nguyên |
| `trg_hop_le_chi_so_dien_nuoc_update` | `chi_so_dien_nuoc` | Ngày không hợp lệ hoặc số tiền không phải số nguyên |
| `trg_chi_tiet_khoa_delete` | `chi_tiet_hoa_don` | Chi tiết hóa đơn đã phát hành không được sửa |
| `trg_chi_tiet_khoa_insert` | `chi_tiet_hoa_don` | Chi tiết hóa đơn đã phát hành không được sửa |
| `trg_chi_tiet_khoa_update` | `chi_tiet_hoa_don` | Chi tiết hóa đơn đã phát hành không được sửa |
| `trg_chi_tiet_phat_hanh_delete` | `chi_tiet_hoa_don` | Chi tiết hóa đơn đã phát hành không được sửa |
| `trg_chi_tiet_phat_hanh_insert` | `chi_tiet_hoa_don` | Chi tiết hóa đơn đã phát hành không được sửa |
| `trg_chi_tiet_phat_hanh_update` | `chi_tiet_hoa_don` | Chi tiết hóa đơn đã phát hành không được sửa |
| `trg_hop_le_chi_tiet_hoa_don_insert` | `chi_tiet_hoa_don` | Ngày không hợp lệ hoặc số tiền không phải số nguyên |
| `trg_hop_le_chi_tiet_hoa_don_update` | `chi_tiet_hoa_don` | Ngày không hợp lệ hoặc số tiền không phải số nguyên |
| `trg_hang_muc_khong_sua` | `hang_muc_kiem_tra` | Biên bản kiểm tra không được sửa |
| `trg_hang_muc_khong_xoa` | `hang_muc_kiem_tra` | Biên bản kiểm tra không được xóa |
| `trg_hoa_don_chi_so` | `hoa_don` | Chỉ số cuối kỳ nhỏ hơn đầu kỳ |
| `trg_hoa_don_chi_so_sua` | `hoa_don` | Chỉ số cuối kỳ nhỏ hơn đầu kỳ |
| `trg_hoa_don_khoa_nguon` | `hoa_don` | Không chuyển hóa đơn đã phát hành |
| `trg_hoa_don_khoa_tong` | `hoa_don` | Số tiền hóa đơn đã phát hành hoặc đã thu không được sửa |
| `trg_hoa_don_khoa_xoa` | `hoa_don` | Hóa đơn đã phát hành hoặc đã thu được giữ lại |
| `trg_hoa_don_khong_ve_nhap` | `hoa_don` | Hóa đơn đã phát hành không trở lại nháp |
| `trg_hoa_don_phat_hanh_khoa` | `hoa_don` | Hóa đơn đã phát hành không được sửa |
| `trg_hoa_don_phat_hanh_xoa` | `hoa_don` | Hóa đơn đã phát hành được giữ lại |
| `trg_hop_le_hoa_don_insert` | `hoa_don` | Ngày không hợp lệ hoặc số tiền không phải số nguyên |
| `trg_hop_le_hoa_don_update` | `hoa_don` | Ngày không hợp lệ hoặc số tiền không phải số nguyên |
| `trg_hop_dong_gia_han` | `hop_dong` | Chỉ gia hạn (lùi ngày kết thúc) hợp đồng đang hiệu lực |
| `trg_hop_dong_khoa_chuyen_can` | `hop_dong` | Không đổi căn hộ hoặc khách của hợp đồng đã ký |
| `trg_hop_dong_khoa_dieu_khoan` | `hop_dong` | Hợp đồng đã lập PDF theo điều khoản khách đồng ý – không sửa nội dung |
| `trg_hop_dong_trang_thai` | `hop_dong` | Chuyển trạng thái hợp đồng không hợp lệ |
| `trg_hop_le_hop_dong_insert` | `hop_dong` | Ngày không hợp lệ hoặc số tiền không phải số nguyên |
| `trg_hop_le_hop_dong_update` | `hop_dong` | Ngày không hợp lệ hoặc số tiền không phải số nguyên |
| `trg_ket_thuc_bat_buoc` | `hop_dong` | Phải lập biên bản kết thúc (ngày thực tế, lý do) trước |
| `trg_audit_ket_thuc_sua` | `ket_thuc_hop_dong` | Nhật ký chỉ ghi thêm |
| `trg_audit_ket_thuc_xoa` | `ket_thuc_hop_dong` | Nhật ký chỉ ghi thêm |
| `trg_hop_le_ket_thuc_hop_dong_insert` | `ket_thuc_hop_dong` | Ngày không hợp lệ hoặc số tiền không phải số nguyên |
| `trg_hop_le_ket_thuc_hop_dong_update` | `ket_thuc_hop_dong` | Ngày không hợp lệ hoặc số tiền không phải số nguyên |
| `trg_ket_thuc_khop` | `ket_thuc_hop_dong` | Biên bản kết thúc phải thuộc hợp đồng hiệu lực và ngày nằm trong thời hạn |
| `trg_audit_khoa_tt_sua` | `khoa_ghi_nhan_thanh_toan` | Nhật ký chỉ ghi thêm |
| `trg_audit_khoa_tt_xoa` | `khoa_ghi_nhan_thanh_toan` | Nhật ký chỉ ghi thêm |
| `trg_khoa_thu_khop` | `khoa_ghi_nhan_thanh_toan` | Mã yêu cầu không khớp giao dịch đã ghi |
| `trg_lich_su_du_lieu_khong_sua` | `lich_su_du_lieu` | Lịch sử dữ liệu không được sửa |
| `trg_lich_su_du_lieu_khong_xoa` | `lich_su_du_lieu` | Lịch sử dữ liệu không được xóa |
| `trg_audit_lich_su_sua` | `lich_su_hop_dong` | Nhật ký chỉ ghi thêm |
| `trg_audit_lich_su_xoa` | `lich_su_hop_dong` | Nhật ký chỉ ghi thêm |
| `trg_nguon_khoa_sua` | `nguon_lap_hoa_don` | Nguồn lập hóa đơn không được sửa |
| `trg_nguon_khoa_xoa` | `nguon_lap_hoa_don` | Nguồn lập hóa đơn được giữ để đối soát |
| `trg_nguon_kiem_tra` | `nguon_lap_hoa_don` | Nguồn lập hóa đơn không khớp căn hộ, hợp đồng hoặc kỳ |
| `trg_nguon_tong_khop` | `nguon_lap_hoa_don` | Tổng hóa đơn phải bằng tổng các dòng chi tiết |
| `trg_nhat_ky_khong_sua` | `nhat_ky_thao_tac` | Nhật ký thao tác không được sửa |
| `trg_nhat_ky_khong_xoa` | `nhat_ky_thao_tac` | Nhật ký thao tác không được xóa |
| `trg_quyet_toan_hop_dong` | `quyet_toan_tra_phong` | Quyết toán phải thuộc hợp đồng hiệu lực, đúng tiền cọc và ngày trong thời hạn |
| `trg_quyet_toan_khong_sua` | `quyet_toan_tra_phong` | Quyết toán trả phòng không được sửa |
| `trg_quyet_toan_khong_xoa` | `quyet_toan_tra_phong` | Quyết toán trả phòng không được xóa |
| `trg_hop_le_thanh_toan_insert` | `thanh_toan` | Ngày không hợp lệ hoặc số tiền không phải số nguyên |
| `trg_hop_le_thanh_toan_update` | `thanh_toan` | Ngày không hợp lệ hoặc số tiền không phải số nguyên |
| `trg_thanh_toan_chi_phat_hanh` | `thanh_toan` | Hóa đơn nháp chưa thu tiền |
