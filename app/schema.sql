-- Cơ sở dữ liệu mức vật lý – Hệ thống quản lý cho thuê căn hộ dịch vụ (bản chạy thử)
-- Tiền tệ lưu dạng số nguyên (VNĐ). Ngày lưu dạng chuỗi ISO 8601 (YYYY-MM-DD).
PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS lich_su_xu_ly;
DROP TABLE IF EXISTS anh_dinh_kem;
DROP TABLE IF EXISTS yeu_cau_sua_chua;
DROP TABLE IF EXISTS thanh_toan;
DROP TABLE IF EXISTS chi_tiet_hoa_don;
DROP TABLE IF EXISTS hoa_don;
DROP TABLE IF EXISTS hop_dong;
DROP TABLE IF EXISTS tai_khoan;
DROP TABLE IF EXISTS can_ho;
DROP TABLE IF EXISTS khach_thue;

CREATE TABLE khach_thue (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    ma_khach        TEXT    NOT NULL UNIQUE,
    ho_ten          TEXT    NOT NULL,
    ngay_sinh       TEXT    NOT NULL,
    so_giay_to      TEXT    NOT NULL UNIQUE,                 -- RB03
    so_dien_thoai   TEXT    NOT NULL,
    email           TEXT,
    dia_chi         TEXT    NOT NULL
);

CREATE TABLE can_ho (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    ma_can_ho       TEXT    NOT NULL UNIQUE,                 -- RB04
    so_can_ho       TEXT    NOT NULL,
    toa_nha         TEXT    NOT NULL,
    tang            INTEGER NOT NULL,
    dien_tich       REAL    NOT NULL CHECK (dien_tich > 0),
    so_phong_ngu    INTEGER CHECK (so_phong_ngu IS NULL OR so_phong_ngu >= 0),
    gia_niem_yet    INTEGER NOT NULL CHECK (gia_niem_yet > 0),
    trang_thai      TEXT    NOT NULL DEFAULT 'Trong'
                    CHECK (trang_thai IN ('Trong', 'DangThue', 'DangSuaChua')),
    mo_ta_noi_that  TEXT
);

CREATE TABLE tai_khoan (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    ten_dang_nhap   TEXT    NOT NULL UNIQUE,
    mat_khau_ma_hoa TEXT    NOT NULL,
    vai_tro         TEXT    NOT NULL CHECK (vai_tro IN ('QuanLy', 'KhachThue')),
    trang_thai      INTEGER NOT NULL DEFAULT 1,              -- 1: hoạt động, 0: khóa
    khach_thue_id   INTEGER UNIQUE REFERENCES khach_thue(id), -- 1 – 0..1
    pham_vi         TEXT,                                     -- tòa nhà người quản lý được cấp
    CHECK ((vai_tro = 'KhachThue' AND khach_thue_id IS NOT NULL) OR
           (vai_tro = 'QuanLy' AND pham_vi IS NOT NULL))
);

CREATE TABLE hop_dong (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    ma_hop_dong     TEXT    NOT NULL UNIQUE,
    can_ho_id       INTEGER NOT NULL REFERENCES can_ho(id),
    khach_thue_id   INTEGER NOT NULL REFERENCES khach_thue(id),
    ngay_lap        TEXT    NOT NULL,
    ngay_bat_dau    TEXT    NOT NULL,
    ngay_ket_thuc   TEXT    NOT NULL,
    gia_thue        INTEGER NOT NULL CHECK (gia_thue > 0),    -- QT-HD-02
    tien_coc        INTEGER NOT NULL CHECK (tien_coc >= 0),
    han_thanh_toan  INTEGER NOT NULL CHECK (han_thanh_toan BETWEEN 1 AND 31),
    trang_thai      TEXT    NOT NULL CHECK (trang_thai IN ('Nhap', 'HieuLuc', 'DaKetThuc')),
    dieu_khoan      TEXT,
    ngay_cham_dut   TEXT,
    ly_do_cham_dut  TEXT,
    CHECK (ngay_ket_thuc > ngay_bat_dau)                        -- RB02
);
-- RB01: mỗi căn hộ tối đa một hợp đồng Hiệu lực
CREATE UNIQUE INDEX ux_hop_dong_hieu_luc ON hop_dong(can_ho_id) WHERE trang_thai = 'HieuLuc';

CREATE TABLE hoa_don (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    ma_hoa_don      TEXT    NOT NULL UNIQUE,
    hop_dong_id     INTEGER NOT NULL REFERENCES hop_dong(id),
    ky              TEXT    NOT NULL,                          -- MM/YYYY
    ngay_lap        TEXT    NOT NULL,
    han_thanh_toan  TEXT    NOT NULL,
    tong_tien       INTEGER NOT NULL CHECK (tong_tien > 0),
    trang_thai      TEXT    NOT NULL DEFAULT 'ChuaThanhToan'
                    CHECK (trang_thai IN ('ChuaThanhToan', 'MotPhan', 'DaThanhToan')),
    UNIQUE (hop_dong_id, ky)                                   -- EX-TC-06
);

CREATE TABLE chi_tiet_hoa_don (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    hoa_don_id      INTEGER NOT NULL REFERENCES hoa_don(id) ON DELETE CASCADE,
    khoan_muc       TEXT    NOT NULL CHECK (khoan_muc IN ('TienThue', 'Dien', 'Nuoc', 'DichVuKhac')),
    so_luong        REAL    NOT NULL CHECK (so_luong >= 0),
    don_gia         INTEGER NOT NULL CHECK (don_gia >= 0),
    thanh_tien      INTEGER NOT NULL CHECK (thanh_tien >= 0)
);

CREATE TABLE thanh_toan (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    hoa_don_id      INTEGER NOT NULL REFERENCES hoa_don(id),
    ngay_thanh_toan TEXT    NOT NULL,
    so_tien         INTEGER NOT NULL CHECK (so_tien > 0),      -- RB06
    phuong_thuc     TEXT    NOT NULL CHECK (phuong_thuc IN ('TienMat', 'ChuyenKhoan')),
    ghi_chu         TEXT,
    nguoi_ghi_nhan  INTEGER NOT NULL REFERENCES tai_khoan(id),
    thoi_diem_ghi   TEXT    NOT NULL
);

CREATE TABLE yeu_cau_sua_chua (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    ma_yeu_cau          TEXT    NOT NULL UNIQUE,              -- QT-SC-01
    can_ho_id           INTEGER NOT NULL REFERENCES can_ho(id),
    khach_thue_id       INTEGER NOT NULL REFERENCES khach_thue(id),
    tieu_de             TEXT    NOT NULL,
    noi_dung            TEXT    NOT NULL,
    muc_uu_tien         TEXT    NOT NULL DEFAULT 'Thuong' CHECK (muc_uu_tien IN ('Thuong', 'Gap')),
    thoi_gian_co_mat    TEXT,
    nguon_tiep_nhan     TEXT    NOT NULL CHECK (nguon_tiep_nhan IN ('Web', 'DienThoai', 'TrucTiep', 'TinNhan')),
    trang_thai          TEXT    NOT NULL DEFAULT 'ChoTiepNhan'
                        CHECK (trang_thai IN ('ChoTiepNhan', 'DaTiepNhan', 'DangXuLy', 'ChoXacNhan',
                                              'HoanThanh', 'TuChoi', 'DaHuy')),
    nguoi_tao           INTEGER NOT NULL REFERENCES tai_khoan(id),
    nguoi_thuc_hien_sua TEXT,
    ket_qua_xu_ly       TEXT,
    chi_phi             INTEGER CHECK (chi_phi IS NULL OR chi_phi >= 0),
    ben_chiu_chi_phi    TEXT CHECK (ben_chiu_chi_phi IS NULL OR ben_chiu_chi_phi IN ('ChuNha', 'KhachThue')),
    ngay_gui            TEXT    NOT NULL,
    phien_ban           INTEGER NOT NULL DEFAULT 1,            -- EX-SC-11: kiểm tra cập nhật đồng thời
    CHECK (chi_phi IS NULL OR chi_phi = 0 OR ben_chiu_chi_phi IS NOT NULL)   -- RB07 / QT-SC-08
);

CREATE TABLE anh_dinh_kem (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    yeu_cau_id      INTEGER NOT NULL REFERENCES yeu_cau_sua_chua(id) ON DELETE CASCADE,
    ten_tep         TEXT    NOT NULL,
    loai            TEXT    NOT NULL CHECK (loai IN ('SuCo', 'KetQua'))
);

CREATE TABLE lich_su_xu_ly (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    yeu_cau_id      INTEGER NOT NULL REFERENCES yeu_cau_sua_chua(id) ON DELETE CASCADE,
    thoi_diem       TEXT    NOT NULL,
    trang_thai_cu   TEXT,
    trang_thai_moi  TEXT    NOT NULL,
    noi_dung        TEXT,
    nguoi_thuc_hien INTEGER NOT NULL REFERENCES tai_khoan(id)
);

CREATE INDEX ix_thanh_toan_hoa_don ON thanh_toan(hoa_don_id);
CREATE INDEX ix_yeu_cau_can_ho ON yeu_cau_sua_chua(can_ho_id);
CREATE INDEX ix_lich_su_yeu_cau ON lich_su_xu_ly(yeu_cau_id);
