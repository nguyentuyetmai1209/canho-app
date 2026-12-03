"""Migration CSDL có đánh số phiên bản, giữ nguyên dữ liệu hiện có.

Phiên bản 0 là lược đồ trong schema.sql (bản chạy thử ban đầu). Mỗi migration chạy trong một giao dịch;
các bảng cần đổi ràng buộc CHECK được dựng lại theo quy trình 12 bước của SQLite (tạo bảng mới, chép dữ liệu,
xóa bảng cũ, đổi tên) với foreign_keys tắt tạm thời và kiểm tra foreign_key_check trước khi xác nhận.
Chạy: flask --app app migrate
"""
import re
import sqlite3

BEN_A_MAC_DINH = ("Công ty TNHH Căn hộ dịch vụ Minh An", "001080000000",
                  "Số 10 Quang Trung, Hà Đông, Hà Nội", "0243000000")


def phien_ban(conn: sqlite3.Connection) -> int:
    conn.execute("CREATE TABLE IF NOT EXISTS phien_ban_csdl (phien_ban INTEGER NOT NULL, thoi_diem TEXT NOT NULL)")
    r = conn.execute("SELECT MAX(phien_ban) FROM phien_ban_csdl").fetchone()
    return r[0] or 0


def _dung_lai(conn, ten, ddl_moi, cot_chep):
    """Dựng lại bảng `ten` theo DDL mới (tên tạm `<ten>__moi`), chép các cột trong `cot_chep`."""
    conn.execute(ddl_moi)
    cols = ", ".join(cot_chep)
    conn.execute(f"INSERT INTO {ten}__moi ({cols}) SELECT {cols} FROM {ten}")
    conn.execute(f"DROP TABLE {ten}")
    conn.execute(f"ALTER TABLE {ten}__moi RENAME TO {ten}")


def _chay_nhieu(conn, sql):
    """Chạy nhiều câu lệnh trong giao dịch hiện tại (executescript tự COMMIT nên không dùng được ở đây)."""
    for cau in sql.split(";\n"):
        if cau.strip():
            conn.execute(cau)


def m001_cho_thue(conn):
    """Luồng thuê căn – hợp đồng – tài khoản khách; điện nước; báo chuyển khoản; tòa nhà."""
    conn.execute("""CREATE TABLE toa_nha (ma TEXT PRIMARY KEY, ten TEXT NOT NULL, dia_chi TEXT NOT NULL)""")
    toa = {r[0] for r in conn.execute("SELECT DISTINCT toa_nha FROM can_ho")}
    for t in sorted(toa | {"A", "B"}):
        conn.execute("INSERT INTO toa_nha(ma, ten, dia_chi) VALUES (?,?,?)",
                     (t, f"Tòa {t}", f"Số {10 if t == 'A' else 12} Quang Trung, Hà Đông, Hà Nội"))

    _dung_lai(conn, "can_ho", """CREATE TABLE can_ho__moi (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        ma_can_ho       TEXT    NOT NULL UNIQUE,
        so_can_ho       TEXT    NOT NULL,
        toa_nha         TEXT    NOT NULL REFERENCES toa_nha(ma),
        tang            INTEGER NOT NULL,
        dien_tich       REAL    NOT NULL CHECK (dien_tich > 0),
        gia_niem_yet    INTEGER NOT NULL CHECK (gia_niem_yet > 0),
        trang_thai      TEXT    NOT NULL DEFAULT 'Trong'
                        CHECK (trang_thai IN ('Trong', 'DangGiu', 'DangThue', 'DangSuaChua')),
        loai            TEXT,
        tien_nghi       TEXT,
        mo_ta           TEXT,
        anh             TEXT)""",
               ["id", "ma_can_ho", "so_can_ho", "toa_nha", "tang", "dien_tich", "gia_niem_yet", "trang_thai"])
    conn.execute("UPDATE can_ho SET loai = CASE WHEN dien_tich >= 35 THEN '1 phòng ngủ' ELSE 'Studio' END,"
                 " tien_nghi = 'Điều hòa; Nóng lạnh; Giường, tủ; Bếp; Wifi', anh = 'can_ho/' || lower(replace(ma_can_ho, '-', '')) || '.svg'")

    _dung_lai(conn, "khach_thue", """CREATE TABLE khach_thue__moi (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        ma_khach        TEXT    NOT NULL UNIQUE,
        ho_ten          TEXT    NOT NULL,
        ngay_sinh       TEXT,
        so_giay_to      TEXT    NOT NULL UNIQUE,
        ngay_cap        TEXT,
        noi_cap         TEXT,
        so_dien_thoai   TEXT    NOT NULL,
        email           TEXT,
        dia_chi         TEXT    NOT NULL)""",
               ["id", "ma_khach", "ho_ten", "ngay_sinh", "so_giay_to", "so_dien_thoai", "email", "dia_chi"])

    _dung_lai(conn, "hop_dong", """CREATE TABLE hop_dong__moi (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        ma_hop_dong     TEXT    NOT NULL UNIQUE,
        can_ho_id       INTEGER NOT NULL REFERENCES can_ho(id),
        khach_thue_id   INTEGER REFERENCES khach_thue(id),
        ngay_lap        TEXT    NOT NULL,
        ngay_bat_dau    TEXT    NOT NULL,
        ngay_ket_thuc   TEXT    NOT NULL,
        gia_thue        INTEGER NOT NULL CHECK (gia_thue > 0),
        tien_coc        INTEGER NOT NULL CHECK (tien_coc >= 0),
        han_thanh_toan  INTEGER NOT NULL CHECK (han_thanh_toan BETWEEN 1 AND 31),
        trang_thai      TEXT    NOT NULL CHECK (trang_thai IN ('Nhap', 'ChoKy', 'HieuLuc', 'DaKetThuc', 'DaHuy')),
        ngay_ky         TEXT,
        ben_a_ten       TEXT, ben_a_so_giay_to TEXT, ben_a_dia_chi TEXT, ben_a_dien_thoai TEXT,
        dia_chi_can_ho  TEXT,
        ben_b_ho_ten    TEXT, ben_b_so_giay_to TEXT, ben_b_ngay_cap TEXT, ben_b_noi_cap TEXT,
        ben_b_dia_chi   TEXT, ben_b_dien_thoai TEXT,
        yeu_cau_thue_id INTEGER,
        CHECK (ngay_ket_thuc > ngay_bat_dau),
        CHECK (trang_thai NOT IN ('HieuLuc', 'DaKetThuc') OR khach_thue_id IS NOT NULL))""",
               ["id", "ma_hop_dong", "can_ho_id", "khach_thue_id", "ngay_lap", "ngay_bat_dau", "ngay_ket_thuc",
                "gia_thue", "tien_coc", "han_thanh_toan", "trang_thai"])
    conn.execute("CREATE UNIQUE INDEX ux_hop_dong_hieu_luc ON hop_dong(can_ho_id) WHERE trang_thai = 'HieuLuc'")
    conn.execute("CREATE INDEX ix_hop_dong_can_ho ON hop_dong(can_ho_id, trang_thai)")
    # Mỗi căn chỉ có tối đa một hợp đồng đang giữ chỗ (chờ Bên B hoặc chờ ký) – chặn hai khách chốt cùng một căn
    conn.execute("CREATE UNIQUE INDEX ux_hop_dong_dang_giu ON hop_dong(can_ho_id) WHERE trang_thai IN ('Nhap', 'ChoKy')")
    # Điền thông tin hợp đồng cho dữ liệu cũ (Bên A mặc định, Bên B lấy từ hồ sơ khách)
    conn.execute("""UPDATE hop_dong SET ben_a_ten=?, ben_a_so_giay_to=?, ben_a_dia_chi=?, ben_a_dien_thoai=?,
                    ngay_ky = CASE WHEN trang_thai IN ('HieuLuc','DaKetThuc') THEN ngay_lap END,
                    dia_chi_can_ho = (SELECT 'Căn ' || c.so_can_ho || ', ' || t.ten || ', ' || t.dia_chi
                                      FROM can_ho c JOIN toa_nha t ON t.ma = c.toa_nha WHERE c.id = hop_dong.can_ho_id),
                    ben_b_ho_ten = (SELECT ho_ten FROM khach_thue k WHERE k.id = khach_thue_id),
                    ben_b_so_giay_to = (SELECT so_giay_to FROM khach_thue k WHERE k.id = khach_thue_id),
                    ben_b_dia_chi = (SELECT dia_chi FROM khach_thue k WHERE k.id = khach_thue_id),
                    ben_b_dien_thoai = (SELECT so_dien_thoai FROM khach_thue k WHERE k.id = khach_thue_id)""", BEN_A_MAC_DINH)

    conn.execute("ALTER TABLE tai_khoan ADD COLUMN phai_doi_mat_khau INTEGER NOT NULL DEFAULT 0")
    conn.execute("ALTER TABLE chi_tiet_hoa_don ADD COLUMN mo_ta TEXT")

    _chay_nhieu(conn, """
    CREATE TABLE yeu_cau_thue (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        ma_tra_cuu      TEXT    NOT NULL UNIQUE,
        can_ho_id       INTEGER NOT NULL REFERENCES can_ho(id),
        ho_ten          TEXT    NOT NULL,
        so_dien_thoai   TEXT    NOT NULL,
        thoi_gian_muon  TEXT    NOT NULL,
        lich_hen        TEXT,
        ghi_chu         TEXT,
        trang_thai      TEXT    NOT NULL DEFAULT 'ChoXacNhan'
                        CHECK (trang_thai IN ('ChoXacNhan', 'DaHenLich', 'DaChot', 'ChoKy', 'DaKy', 'DaHuy')),
        ly_do_huy       TEXT,
        hop_dong_id     INTEGER REFERENCES hop_dong(id),
        ngay_tao        TEXT    NOT NULL
    );
    CREATE INDEX ix_yeu_cau_thue_can_ho ON yeu_cau_thue(can_ho_id, trang_thai);

    CREATE TABLE phi_hop_dong (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        hop_dong_id     INTEGER NOT NULL REFERENCES hop_dong(id) ON DELETE CASCADE,
        loai            TEXT    NOT NULL CHECK (loai IN ('Dien', 'Nuoc', 'CoDinh')),
        ten             TEXT    NOT NULL,
        don_gia         INTEGER NOT NULL CHECK (don_gia >= 0),
        don_vi          TEXT    NOT NULL
    );

    CREATE TABLE gia_han_hop_dong (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        hop_dong_id     INTEGER NOT NULL REFERENCES hop_dong(id) ON DELETE CASCADE,
        ngay_gia_han    TEXT    NOT NULL,
        tu_ngay         TEXT    NOT NULL,
        den_ngay        TEXT    NOT NULL,
        gia_thue        INTEGER NOT NULL CHECK (gia_thue > 0),
        ghi_chu         TEXT,
        CHECK (den_ngay > tu_ngay)
    );

    CREATE TABLE chi_so_dien_nuoc (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        can_ho_id       INTEGER NOT NULL REFERENCES can_ho(id),
        ky              TEXT    NOT NULL,                       -- MM/YYYY
        ky_so           INTEGER NOT NULL,                       -- YYYYMM, dùng để sắp xếp
        dien_cu         INTEGER NOT NULL CHECK (dien_cu >= 0),
        dien_moi        INTEGER NOT NULL CHECK (dien_moi >= 0),
        nuoc_cu         INTEGER NOT NULL CHECK (nuoc_cu >= 0),
        nuoc_moi        INTEGER NOT NULL CHECK (nuoc_moi >= 0),
        ngay_ghi        TEXT    NOT NULL,
        nguoi_ghi       INTEGER NOT NULL REFERENCES tai_khoan(id),
        UNIQUE (can_ho_id, ky)
    );

    CREATE TABLE bao_chuyen_khoan (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        hoa_don_id      INTEGER NOT NULL REFERENCES hoa_don(id),
        so_tien         INTEGER NOT NULL CHECK (so_tien > 0),
        ngay_chuyen     TEXT    NOT NULL,
        noi_dung        TEXT,
        trang_thai      TEXT    NOT NULL DEFAULT 'ChoXacNhan' CHECK (trang_thai IN ('ChoXacNhan', 'DaXacNhan', 'TuChoi')),
        ly_do           TEXT,
        thanh_toan_id   INTEGER REFERENCES thanh_toan(id),
        nguoi_bao       INTEGER NOT NULL REFERENCES tai_khoan(id),
        thoi_diem_bao   TEXT    NOT NULL
    );
    """)
    # Phí theo thỏa thuận cho các hợp đồng cũ: lấy đơn giá từ chi tiết hóa đơn gần nhất nếu có
    for (hd_id,) in conn.execute("SELECT id FROM hop_dong").fetchall():
        def don_gia(km, mac_dinh):
            r = conn.execute("""SELECT c.don_gia FROM chi_tiet_hoa_don c JOIN hoa_don h ON h.id = c.hoa_don_id
                                WHERE h.hop_dong_id=? AND c.khoan_muc=? ORDER BY h.id DESC LIMIT 1""", (hd_id, km)).fetchone()
            return r[0] if r else mac_dinh
        conn.execute("INSERT INTO phi_hop_dong(hop_dong_id, loai, ten, don_gia, don_vi) VALUES (?, 'Dien', 'Tiền điện', ?, 'kWh')", (hd_id, don_gia("Dien", 3800)))
        conn.execute("INSERT INTO phi_hop_dong(hop_dong_id, loai, ten, don_gia, don_vi) VALUES (?, 'Nuoc', 'Tiền nước', ?, 'm³')", (hd_id, don_gia("Nuoc", 25000)))
        conn.execute("INSERT INTO phi_hop_dong(hop_dong_id, loai, ten, don_gia, don_vi) VALUES (?, 'CoDinh', 'Phí dịch vụ (Internet, vệ sinh chung)', ?, 'tháng')", (hd_id, don_gia("DichVuKhac", 150000)))


def _ngay_hop_le(cot):
    """Biểu thức SQL: `cot` là ngày dạng YYYY-MM-DD có thật trên lịch (theo MIG-001)."""
    return (f"(typeof({cot})='text' AND length({cot})=10 AND {cot} GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'"
            f" AND strftime('%Y-%m-%d', julianday({cot}))={cot})")


def _tien_hop_le(cot, toi_thieu=0):
    return f"(typeof({cot})='integer' AND {cot} BETWEEN {toi_thieu} AND 999999999999)"


KY_HOP_LE = """length(ky)=7 AND ky GLOB '[0-9][0-9]/[0-9][0-9][0-9][0-9]'
        AND CAST(substr(ky,1,2) AS INTEGER) BETWEEN 1 AND 12"""


def m002_tai_chinh(conn):
    """Thiết kế chốt v1.0 (MIG-001 của Đức/Minh) đưa vào chuỗi migration có phiên bản:
    chỉ số điện nước có ghi chú và kiểm tra số mới ≥ số cũ, cấu hình phí theo hợp đồng/kỳ, nguồn lập hóa đơn bất biến,
    khóa chống ghi nhận thanh toán trùng (QD-09), lịch sử và biên bản kết thúc hợp đồng, các trigger toàn vẹn."""
    _dung_lai(conn, "chi_so_dien_nuoc", f"""CREATE TABLE chi_so_dien_nuoc__moi (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        can_ho_id   INTEGER NOT NULL REFERENCES can_ho(id),
        ky          TEXT    NOT NULL CHECK ({KY_HOP_LE}),
        ky_so       INTEGER GENERATED ALWAYS AS (CAST(substr(ky,4,4) AS INTEGER)*100 + CAST(substr(ky,1,2) AS INTEGER)) STORED,
        dien_cu     REAL    NOT NULL CHECK (typeof(dien_cu) IN ('integer','real') AND dien_cu >= 0 AND dien_cu < 1e15),
        dien_moi    REAL    NOT NULL CHECK (typeof(dien_moi) IN ('integer','real') AND dien_moi >= dien_cu AND dien_moi < 1e15),
        nuoc_cu     REAL    NOT NULL CHECK (typeof(nuoc_cu) IN ('integer','real') AND nuoc_cu >= 0 AND nuoc_cu < 1e15),
        nuoc_moi    REAL    NOT NULL CHECK (typeof(nuoc_moi) IN ('integer','real') AND nuoc_moi >= nuoc_cu AND nuoc_moi < 1e15),
        ngay_ghi    TEXT    NOT NULL,
        nguoi_ghi   INTEGER NOT NULL REFERENCES tai_khoan(id),
        ghi_chu     TEXT,
        UNIQUE (can_ho_id, ky))""",
               ["id", "can_ho_id", "ky", "dien_cu", "dien_moi", "nuoc_cu", "nuoc_moi", "ngay_ghi", "nguoi_ghi"])

    _chay_nhieu(conn, f"""
    CREATE TABLE cau_hinh_phi_ky (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        hop_dong_id     INTEGER NOT NULL REFERENCES hop_dong(id),
        ky              TEXT    NOT NULL CHECK ({KY_HOP_LE}),
        don_gia_dien    INTEGER NOT NULL CHECK (typeof(don_gia_dien)='integer' AND don_gia_dien >= 0),
        don_gia_nuoc    INTEGER NOT NULL CHECK (typeof(don_gia_nuoc)='integer' AND don_gia_nuoc >= 0),
        phi_dich_vu     INTEGER NOT NULL CHECK (typeof(phi_dich_vu)='integer' AND phi_dich_vu >= 0),
        nguon           TEXT    NOT NULL DEFAULT 'NhapTay' CHECK (nguon IN ('NhapTay', 'TheoHopDong')),
        nguoi_xac_nhan  INTEGER NOT NULL REFERENCES tai_khoan(id),
        thoi_diem       TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
        UNIQUE (hop_dong_id, ky)
    );

    CREATE TABLE nguon_lap_hoa_don (
        hoa_don_id      INTEGER PRIMARY KEY REFERENCES hoa_don(id),
        chi_so_id       INTEGER NOT NULL REFERENCES chi_so_dien_nuoc(id),
        cau_hinh_phi_id INTEGER NOT NULL REFERENCES cau_hinh_phi_ky(id),
        tu_ngay         TEXT    NOT NULL,
        den_ngay        TEXT    NOT NULL,
        so_ngay_thue    INTEGER NOT NULL CHECK (typeof(so_ngay_thue)='integer' AND so_ngay_thue BETWEEN 1 AND 31),
        so_ngay_thang   INTEGER NOT NULL CHECK (typeof(so_ngay_thang)='integer' AND so_ngay_thang BETWEEN 28 AND 31),
        thoi_diem       TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CHECK (den_ngay >= tu_ngay AND so_ngay_thue = julianday(den_ngay) - julianday(tu_ngay) + 1)
    );
    CREATE INDEX ix_nguon_chi_so ON nguon_lap_hoa_don(chi_so_id);
    CREATE INDEX ix_nguon_cau_hinh ON nguon_lap_hoa_don(cau_hinh_phi_id);

    CREATE TABLE khoa_ghi_nhan_thanh_toan (
        ma_yeu_cau      TEXT    PRIMARY KEY CHECK (length(ma_yeu_cau) BETWEEN 16 AND 128),
        thanh_toan_id   INTEGER NOT NULL UNIQUE REFERENCES thanh_toan(id),
        hoa_don_id      INTEGER NOT NULL REFERENCES hoa_don(id),
        nguoi_ghi       INTEGER NOT NULL REFERENCES tai_khoan(id),
        thoi_diem       TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE lich_su_hop_dong (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        hop_dong_id     INTEGER NOT NULL REFERENCES hop_dong(id),
        su_kien         TEXT    NOT NULL CHECK (su_kien IN ('Tao', 'BenB', 'KichHoat', 'GiaHan', 'KetThuc', 'Huy')),
        ngay_ket_thuc_cu  TEXT,
        ngay_ket_thuc_moi TEXT,
        trang_thai_cu   TEXT,
        trang_thai_moi  TEXT    NOT NULL CHECK (trang_thai_moi IN ('Nhap', 'ChoKy', 'HieuLuc', 'DaKetThuc', 'DaHuy')),
        ly_do           TEXT    NOT NULL CHECK (length(trim(ly_do)) > 0),
        nguoi_thuc_hien INTEGER REFERENCES tai_khoan(id),      -- NULL: khách chưa có tài khoản thao tác qua mã tra cứu
        thoi_diem       TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE INDEX ix_lich_su_hop_dong ON lich_su_hop_dong(hop_dong_id, id);

    CREATE TABLE ket_thuc_hop_dong (
        hop_dong_id     INTEGER PRIMARY KEY REFERENCES hop_dong(id),
        ngay_thuc_te    TEXT    NOT NULL,
        ly_do           TEXT    NOT NULL CHECK (length(trim(ly_do)) > 0),
        can_sua_chua    INTEGER NOT NULL CHECK (can_sua_chua IN (0, 1)),
        tien_coc_hoan   INTEGER NOT NULL DEFAULT 0 CHECK (tien_coc_hoan >= 0),
        nguoi_xac_nhan  INTEGER NOT NULL REFERENCES tai_khoan(id),
        thoi_diem       TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
    );

    -- Nguồn lập hóa đơn phải khớp căn hộ, hợp đồng, kỳ; tổng tiền phải bằng tổng các dòng
    CREATE TRIGGER trg_nguon_kiem_tra BEFORE INSERT ON nguon_lap_hoa_don
    WHEN NOT EXISTS (
        SELECT 1 FROM hoa_don hd JOIN hop_dong h ON h.id=hd.hop_dong_id
        JOIN chi_so_dien_nuoc cs ON cs.id=NEW.chi_so_id JOIN cau_hinh_phi_ky cp ON cp.id=NEW.cau_hinh_phi_id
        WHERE hd.id=NEW.hoa_don_id AND cs.can_ho_id=h.can_ho_id AND cs.ky=hd.ky AND cp.ky=hd.ky AND cp.hop_dong_id=h.id
          AND strftime('%m/%Y', NEW.tu_ngay)=hd.ky AND strftime('%m/%Y', NEW.den_ngay)=hd.ky
          AND NEW.tu_ngay>=h.ngay_bat_dau AND NEW.den_ngay<=h.ngay_ket_thuc
          AND NEW.so_ngay_thang=CAST(strftime('%d', date(NEW.tu_ngay,'start of month','+1 month','-1 day')) AS INTEGER))
    BEGIN SELECT RAISE(ABORT, 'Nguồn lập hóa đơn không khớp căn hộ, hợp đồng hoặc kỳ'); END;
    CREATE TRIGGER trg_nguon_tong_khop BEFORE INSERT ON nguon_lap_hoa_don
    WHEN NOT EXISTS (SELECT 1 FROM hoa_don h WHERE h.id=NEW.hoa_don_id
                     AND h.tong_tien=(SELECT SUM(c.thanh_tien) FROM chi_tiet_hoa_don c WHERE c.hoa_don_id=h.id))
    BEGIN SELECT RAISE(ABORT, 'Tổng hóa đơn phải bằng tổng các dòng chi tiết'); END;
    CREATE TRIGGER trg_nguon_khoa_sua BEFORE UPDATE ON nguon_lap_hoa_don
    BEGIN SELECT RAISE(ABORT, 'Nguồn lập hóa đơn không được sửa'); END;
    CREATE TRIGGER trg_nguon_khoa_xoa BEFORE DELETE ON nguon_lap_hoa_don
    BEGIN SELECT RAISE(ABORT, 'Nguồn lập hóa đơn được giữ để đối soát'); END;
    CREATE TRIGGER trg_chi_so_khoa_sua BEFORE UPDATE ON chi_so_dien_nuoc
    WHEN EXISTS (SELECT 1 FROM nguon_lap_hoa_don WHERE chi_so_id=OLD.id)
    BEGIN SELECT RAISE(ABORT, 'Chỉ số đã dùng để lập hóa đơn'); END;
    CREATE TRIGGER trg_chi_so_khoa_xoa BEFORE DELETE ON chi_so_dien_nuoc
    WHEN EXISTS (SELECT 1 FROM nguon_lap_hoa_don WHERE chi_so_id=OLD.id)
    BEGIN SELECT RAISE(ABORT, 'Chỉ số đã dùng để lập hóa đơn'); END;
    CREATE TRIGGER trg_phi_khoa_sua BEFORE UPDATE ON cau_hinh_phi_ky
    WHEN EXISTS (SELECT 1 FROM nguon_lap_hoa_don WHERE cau_hinh_phi_id=OLD.id)
    BEGIN SELECT RAISE(ABORT, 'Cấu hình phí đã dùng để lập hóa đơn'); END;
    CREATE TRIGGER trg_phi_khoa_xoa BEFORE DELETE ON cau_hinh_phi_ky
    WHEN EXISTS (SELECT 1 FROM nguon_lap_hoa_don WHERE cau_hinh_phi_id=OLD.id)
    BEGIN SELECT RAISE(ABORT, 'Cấu hình phí đã dùng để lập hóa đơn'); END;

    -- Hóa đơn đã phát hành hoặc đã có thanh toán: không đổi số tiền, không xóa, không sửa dòng
    CREATE TRIGGER trg_hoa_don_khoa_nguon BEFORE UPDATE OF hop_dong_id, ky ON hoa_don
    WHEN EXISTS (SELECT 1 FROM nguon_lap_hoa_don WHERE hoa_don_id=OLD.id)
         AND (NEW.hop_dong_id != OLD.hop_dong_id OR NEW.ky != OLD.ky)
    BEGIN SELECT RAISE(ABORT, 'Không chuyển hóa đơn đã phát hành'); END;
    CREATE TRIGGER trg_hoa_don_khoa_tong BEFORE UPDATE OF tong_tien ON hoa_don
    WHEN NEW.tong_tien != OLD.tong_tien AND (EXISTS (SELECT 1 FROM nguon_lap_hoa_don n WHERE n.hoa_don_id=OLD.id)
                                             OR EXISTS (SELECT 1 FROM thanh_toan t WHERE t.hoa_don_id=OLD.id))
    BEGIN SELECT RAISE(ABORT, 'Số tiền hóa đơn đã phát hành hoặc đã thu không được sửa'); END;
    CREATE TRIGGER trg_hoa_don_khoa_xoa BEFORE DELETE ON hoa_don
    WHEN EXISTS (SELECT 1 FROM nguon_lap_hoa_don n WHERE n.hoa_don_id=OLD.id)
         OR EXISTS (SELECT 1 FROM thanh_toan t WHERE t.hoa_don_id=OLD.id)
    BEGIN SELECT RAISE(ABORT, 'Hóa đơn đã phát hành hoặc đã thu được giữ lại'); END;
    CREATE TRIGGER trg_chi_tiet_khoa_insert BEFORE INSERT ON chi_tiet_hoa_don
    WHEN EXISTS (SELECT 1 FROM nguon_lap_hoa_don n WHERE n.hoa_don_id=NEW.hoa_don_id)
         OR EXISTS (SELECT 1 FROM thanh_toan t WHERE t.hoa_don_id=NEW.hoa_don_id)
    BEGIN SELECT RAISE(ABORT, 'Chi tiết hóa đơn đã phát hành không được sửa'); END;
    CREATE TRIGGER trg_chi_tiet_khoa_update BEFORE UPDATE OF hoa_don_id, khoan_muc, so_luong, don_gia, thanh_tien ON chi_tiet_hoa_don
    WHEN EXISTS (SELECT 1 FROM nguon_lap_hoa_don n WHERE n.hoa_don_id IN (OLD.hoa_don_id, NEW.hoa_don_id))
         OR EXISTS (SELECT 1 FROM thanh_toan t WHERE t.hoa_don_id IN (OLD.hoa_don_id, NEW.hoa_don_id))
    BEGIN SELECT RAISE(ABORT, 'Chi tiết hóa đơn đã phát hành không được sửa'); END;
    CREATE TRIGGER trg_chi_tiet_khoa_delete BEFORE DELETE ON chi_tiet_hoa_don
    WHEN EXISTS (SELECT 1 FROM nguon_lap_hoa_don n WHERE n.hoa_don_id=OLD.hoa_don_id)
         OR EXISTS (SELECT 1 FROM thanh_toan t WHERE t.hoa_don_id=OLD.hoa_don_id)
    BEGIN SELECT RAISE(ABORT, 'Chi tiết hóa đơn đã phát hành không được sửa'); END;

    -- QD-09: khóa yêu cầu phải trỏ đúng giao dịch của người ghi
    CREATE TRIGGER trg_khoa_thu_khop BEFORE INSERT ON khoa_ghi_nhan_thanh_toan
    WHEN NOT EXISTS (SELECT 1 FROM thanh_toan t WHERE t.id=NEW.thanh_toan_id AND t.hoa_don_id=NEW.hoa_don_id
                     AND t.nguoi_ghi_nhan=NEW.nguoi_ghi)
    BEGIN SELECT RAISE(ABORT, 'Mã yêu cầu không khớp giao dịch đã ghi'); END;

    -- Vòng đời hợp đồng: Nhap → ChoKy → HieuLuc → DaKetThuc; Nhap/ChoKy → DaHuy
    CREATE TRIGGER trg_hop_dong_trang_thai BEFORE UPDATE OF trang_thai ON hop_dong
    WHEN OLD.trang_thai != NEW.trang_thai AND NOT (
         (OLD.trang_thai = 'Nhap' AND NEW.trang_thai IN ('ChoKy', 'DaHuy'))
      OR (OLD.trang_thai = 'ChoKy' AND NEW.trang_thai IN ('HieuLuc', 'DaHuy'))
      OR (OLD.trang_thai = 'HieuLuc' AND NEW.trang_thai = 'DaKetThuc'))
    BEGIN SELECT RAISE(ABORT, 'Chuyển trạng thái hợp đồng không hợp lệ'); END;
    CREATE TRIGGER trg_ket_thuc_khop BEFORE INSERT ON ket_thuc_hop_dong
    WHEN NOT EXISTS (SELECT 1 FROM hop_dong h WHERE h.id=NEW.hop_dong_id AND h.trang_thai='HieuLuc'
                     AND NEW.ngay_thuc_te BETWEEN h.ngay_bat_dau AND h.ngay_ket_thuc)
    BEGIN SELECT RAISE(ABORT, 'Biên bản kết thúc phải thuộc hợp đồng hiệu lực và ngày nằm trong thời hạn'); END;
    CREATE TRIGGER trg_ket_thuc_bat_buoc BEFORE UPDATE OF trang_thai ON hop_dong
    WHEN OLD.trang_thai='HieuLuc' AND NEW.trang_thai='DaKetThuc'
         AND NOT EXISTS (SELECT 1 FROM ket_thuc_hop_dong k WHERE k.hop_dong_id=OLD.id)
    BEGIN SELECT RAISE(ABORT, 'Phải lập biên bản kết thúc (ngày thực tế, lý do) trước'); END;
    CREATE TRIGGER trg_hop_dong_khoa_chuyen_can BEFORE UPDATE OF can_ho_id, khach_thue_id ON hop_dong
    WHEN OLD.trang_thai IN ('HieuLuc', 'DaKetThuc')
         AND (NEW.can_ho_id != OLD.can_ho_id OR NEW.khach_thue_id IS NOT OLD.khach_thue_id)
    BEGIN SELECT RAISE(ABORT, 'Không đổi căn hộ hoặc khách của hợp đồng đã ký'); END;
    CREATE TRIGGER trg_hop_dong_gia_han BEFORE UPDATE OF ngay_ket_thuc ON hop_dong
    WHEN NEW.ngay_ket_thuc != OLD.ngay_ket_thuc
         AND (OLD.trang_thai = 'DaKetThuc' OR (OLD.trang_thai = 'HieuLuc' AND NEW.ngay_ket_thuc <= OLD.ngay_ket_thuc))
    BEGIN SELECT RAISE(ABORT, 'Chỉ gia hạn (lùi ngày kết thúc) hợp đồng đang hiệu lực'); END;
    CREATE TRIGGER trg_can_ho_khong_lech BEFORE UPDATE OF trang_thai ON can_ho
    WHEN NEW.trang_thai != 'DangThue' AND EXISTS (SELECT 1 FROM hop_dong h WHERE h.can_ho_id=NEW.id AND h.trang_thai='HieuLuc')
    BEGIN SELECT RAISE(ABORT, 'Căn có hợp đồng hiệu lực phải ở trạng thái Đang thuê'); END;

    -- Nhật ký chỉ ghi thêm
    CREATE TRIGGER trg_audit_lich_su_sua BEFORE UPDATE ON lich_su_hop_dong BEGIN SELECT RAISE(ABORT, 'Nhật ký chỉ ghi thêm'); END;
    CREATE TRIGGER trg_audit_lich_su_xoa BEFORE DELETE ON lich_su_hop_dong BEGIN SELECT RAISE(ABORT, 'Nhật ký chỉ ghi thêm'); END;
    CREATE TRIGGER trg_audit_ket_thuc_sua BEFORE UPDATE ON ket_thuc_hop_dong BEGIN SELECT RAISE(ABORT, 'Nhật ký chỉ ghi thêm'); END;
    CREATE TRIGGER trg_audit_ket_thuc_xoa BEFORE DELETE ON ket_thuc_hop_dong BEGIN SELECT RAISE(ABORT, 'Nhật ký chỉ ghi thêm'); END;
    CREATE TRIGGER trg_audit_khoa_tt_sua BEFORE UPDATE ON khoa_ghi_nhan_thanh_toan BEGIN SELECT RAISE(ABORT, 'Nhật ký chỉ ghi thêm'); END;
    CREATE TRIGGER trg_audit_khoa_tt_xoa BEFORE DELETE ON khoa_ghi_nhan_thanh_toan BEGIN SELECT RAISE(ABORT, 'Nhật ký chỉ ghi thêm'); END
    """)
    # Kiểm tra ngày có thật và số tiền nguyên dương ở tầng CSDL (MIG-001)
    kiem_tra = {
        "hop_dong": " AND ".join([_ngay_hop_le("NEW.ngay_lap"), _ngay_hop_le("NEW.ngay_bat_dau"), _ngay_hop_le("NEW.ngay_ket_thuc"),
                                  _tien_hop_le("NEW.gia_thue", 1), _tien_hop_le("NEW.tien_coc"), "typeof(NEW.han_thanh_toan)='integer'"]),
        "can_ho": _tien_hop_le("NEW.gia_niem_yet", 1),
        "hoa_don": " AND ".join([_ngay_hop_le("NEW.ngay_lap"), _ngay_hop_le("NEW.han_thanh_toan"), _tien_hop_le("NEW.tong_tien", 1)]),
        "thanh_toan": " AND ".join([_ngay_hop_le("NEW.ngay_thanh_toan"), _tien_hop_le("NEW.so_tien", 1)]),
        "chi_tiet_hoa_don": " AND ".join([_tien_hop_le("NEW.don_gia"), _tien_hop_le("NEW.thanh_tien")]),
        "chi_so_dien_nuoc": _ngay_hop_le("NEW.ngay_ghi"),
        "ket_thuc_hop_dong": _ngay_hop_le("NEW.ngay_thuc_te"),
    }
    for bang, dk in kiem_tra.items():
        for su_kien in ("INSERT", "UPDATE"):
            conn.execute(f"""CREATE TRIGGER trg_hop_le_{bang}_{su_kien.lower()} BEFORE {su_kien} ON {bang}
                             WHEN NOT ({dk}) BEGIN SELECT RAISE(ABORT, 'Ngày không hợp lệ hoặc số tiền không phải số nguyên'); END""")


TRANG_THAI_YC_M3 = "('ChoXacNhan', 'DaHenLich', 'DongYThue', 'KhongThue', 'DaChot', 'ChoKy', 'DaKy', 'DaHuy')"


def m003_ho_so_pdf_qr(conn):
    """Bộ dữ liệu CNPM-PSE.G202: loại phòng – cọc theo tháng, khách chưa thuê, hồ sơ thuê qua mã truy cập,
    điều khoản – PDF hợp đồng, xác nhận ký, trạng thái thu cọc, thông báo trong ứng dụng, hóa đơn nháp – phát hành,
    thanh toán QR có mã giao dịch chống ghi trùng."""
    for cot in ("so_tang INTEGER", "phong_moi_tang INTEGER", "ma_quan_ly TEXT"):
        conn.execute(f"ALTER TABLE toa_nha ADD COLUMN {cot}")
    _chay_nhieu(conn, """
    CREATE TABLE loai_phong (
        ma              TEXT    PRIMARY KEY,
        toa_nha         TEXT    NOT NULL REFERENCES toa_nha(ma),
        ten             TEXT    NOT NULL,
        dien_tich       REAL    NOT NULL CHECK (dien_tich > 0),
        gia_thue        INTEGER NOT NULL CHECK (typeof(gia_thue)='integer' AND gia_thue > 0),
        so_thang_coc    INTEGER NOT NULL CHECK (so_thang_coc BETWEEN 1 AND 12),
        tu_so           INTEGER NOT NULL,
        den_so          INTEGER NOT NULL,
        CHECK (den_so >= tu_so)
    )""")
    conn.execute("ALTER TABLE can_ho ADD COLUMN ma_loai TEXT REFERENCES loai_phong(ma)")
    conn.execute("ALTER TABLE can_ho ADD COLUMN so_thang_coc INTEGER CHECK (so_thang_coc IS NULL OR so_thang_coc BETWEEN 1 AND 12)")
    conn.execute("CREATE INDEX ix_can_ho_loc ON can_ho(trang_thai, toa_nha, gia_niem_yet)")

    # Khách hàng: người đặt lịch xem đã có mã khách (trạng thái Chưa thuê), giấy tờ điền sau ở hồ sơ thuê
    _dung_lai(conn, "khach_thue", """CREATE TABLE khach_thue__moi (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        ma_khach        TEXT    NOT NULL UNIQUE,
        ho_ten          TEXT    NOT NULL,
        ngay_sinh       TEXT,
        so_giay_to      TEXT    UNIQUE,
        ngay_cap        TEXT,
        noi_cap         TEXT,
        so_dien_thoai   TEXT    NOT NULL,
        email           TEXT,
        dia_chi         TEXT,
        trang_thai      TEXT    NOT NULL DEFAULT 'ChuaThue' CHECK (trang_thai IN ('ChuaThue', 'DangThue', 'DaThue')))""",
              ["id", "ma_khach", "ho_ten", "ngay_sinh", "so_giay_to", "ngay_cap", "noi_cap", "so_dien_thoai", "email", "dia_chi"])
    conn.execute("""UPDATE khach_thue SET trang_thai = CASE
                      WHEN EXISTS (SELECT 1 FROM hop_dong h WHERE h.khach_thue_id=khach_thue.id AND h.trang_thai='HieuLuc') THEN 'DangThue'
                      WHEN EXISTS (SELECT 1 FROM hop_dong h WHERE h.khach_thue_id=khach_thue.id AND h.trang_thai='DaKetThuc') THEN 'DaThue'
                      ELSE 'ChuaThue' END""")

    _dung_lai(conn, "yeu_cau_thue", f"""CREATE TABLE yeu_cau_thue__moi (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        ma_tra_cuu      TEXT    NOT NULL UNIQUE,
        ma_lich         TEXT    UNIQUE,
        can_ho_id       INTEGER NOT NULL REFERENCES can_ho(id),
        khach_thue_id   INTEGER REFERENCES khach_thue(id),
        ho_ten          TEXT    NOT NULL,
        so_dien_thoai   TEXT    NOT NULL,
        email           TEXT,
        thoi_gian_muon  TEXT    NOT NULL,
        lich_hen        TEXT,
        ghi_chu         TEXT,
        trang_thai      TEXT    NOT NULL DEFAULT 'ChoXacNhan' CHECK (trang_thai IN {TRANG_THAI_YC_M3}),
        ly_do_huy       TEXT,
        nguoi_xac_nhan_lich INTEGER REFERENCES tai_khoan(id),
        thoi_diem_ket_qua TEXT,
        nguoi_ghi_ket_qua INTEGER REFERENCES tai_khoan(id),
        hop_dong_id     INTEGER REFERENCES hop_dong(id),
        ngay_tao        TEXT    NOT NULL)""",
              ["id", "ma_tra_cuu", "can_ho_id", "ho_ten", "so_dien_thoai", "thoi_gian_muon", "lich_hen", "ghi_chu", "trang_thai",
               "ly_do_huy", "hop_dong_id", "ngay_tao"])
    conn.execute("CREATE INDEX ix_yeu_cau_thue_can_ho ON yeu_cau_thue(can_ho_id, trang_thai)")
    conn.execute("UPDATE yeu_cau_thue SET ma_lich = 'LX' || printf('%02d', id)")

    _chay_nhieu(conn, """
    CREATE TABLE ho_so_thue (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        ma_ho_so        TEXT    NOT NULL UNIQUE,
        yeu_cau_thue_id INTEGER NOT NULL UNIQUE REFERENCES yeu_cau_thue(id),
        khach_thue_id   INTEGER NOT NULL REFERENCES khach_thue(id),
        can_ho_id       INTEGER NOT NULL REFERENCES can_ho(id),
        ma_truy_cap     TEXT    NOT NULL UNIQUE CHECK (length(ma_truy_cap) >= 24),
        ho_ten          TEXT,
        ngay_sinh       TEXT,
        so_giay_to      TEXT,
        ngay_cap        TEXT,
        noi_cap         TEXT,
        dia_chi         TEXT,
        so_dien_thoai   TEXT,
        email           TEXT,
        so_nguoi_o      INTEGER CHECK (so_nguoi_o IS NULL OR so_nguoi_o BETWEEN 1 AND 10),
        ngay_bat_dau    TEXT,
        thoi_han_thang  INTEGER CHECK (thoi_han_thang IS NULL OR thoi_han_thang BETWEEN 1 AND 60),
        dieu_khoan_phien_ban TEXT,
        thoi_diem_dong_y TEXT,
        trang_thai      TEXT    NOT NULL DEFAULT 'ChoDien'
                        CHECK (trang_thai IN ('ChoDien', 'DaDien', 'DaDongY', 'DaXacNhanKy', 'DaHuy')),
        hop_dong_id     INTEGER UNIQUE REFERENCES hop_dong(id),
        nguoi_cho_phep  INTEGER REFERENCES tai_khoan(id),
        ngay_tao        TEXT    NOT NULL,
        CHECK (trang_thai NOT IN ('DaDongY', 'DaXacNhanKy') OR (dieu_khoan_phien_ban IS NOT NULL AND thoi_diem_dong_y IS NOT NULL))
    );

    CREATE TABLE thong_bao (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        loai            TEXT    NOT NULL CHECK (loai IN ('LichXem', 'HoSo', 'HopDong', 'HoaDon', 'ThanhToan')),
        yeu_cau_thue_id INTEGER REFERENCES yeu_cau_thue(id),
        khach_thue_id   INTEGER REFERENCES khach_thue(id),
        hoa_don_id      INTEGER REFERENCES hoa_don(id),
        nguoi_nhan      TEXT    NOT NULL,
        dia_chi_nhan    TEXT,
        tieu_de         TEXT    NOT NULL,
        noi_dung        TEXT    NOT NULL,
        lien_ket        TEXT,
        kenh            TEXT    NOT NULL DEFAULT 'UngDung' CHECK (kenh IN ('UngDung', 'Email')),
        trang_thai_gui  TEXT    NOT NULL DEFAULT 'LuuTrongUngDung'
                        CHECK (trang_thai_gui IN ('LuuTrongUngDung', 'DaGuiEmail', 'GuiEmailLoi')),
        nguoi_tao       INTEGER REFERENCES tai_khoan(id),
        thoi_diem       TEXT    NOT NULL,
        CHECK (yeu_cau_thue_id IS NOT NULL OR khach_thue_id IS NOT NULL)
    );
    CREATE INDEX ix_thong_bao_yc ON thong_bao(yeu_cau_thue_id);
    CREATE INDEX ix_thong_bao_khach ON thong_bao(khach_thue_id)
    """)

    for cot in ("ho_so_thue_id INTEGER REFERENCES ho_so_thue(id)",
                "so_thang_coc INTEGER CHECK (so_thang_coc IS NULL OR so_thang_coc BETWEEN 1 AND 12)",
                "trang_thai_coc TEXT CHECK (trang_thai_coc IS NULL OR trang_thai_coc IN ('ChuaThu', 'DaThu'))",
                "ngay_thu_coc TEXT", "nguoi_ghi_coc INTEGER REFERENCES tai_khoan(id)",
                "dieu_khoan_phien_ban TEXT", "thoi_diem_dong_y TEXT",
                "ten_pdf TEXT", "sha256_pdf TEXT", "thoi_diem_tao_pdf TEXT",
                "nguoi_xac_nhan_ky INTEGER REFERENCES tai_khoan(id)", "thoi_diem_xac_nhan_ky TEXT",
                "so_nguoi_o INTEGER", "ben_b_ngay_sinh TEXT", "ben_b_email TEXT"):
        conn.execute(f"ALTER TABLE hop_dong ADD COLUMN {cot}")
    conn.execute("CREATE UNIQUE INDEX ux_hop_dong_ho_so ON hop_dong(ho_so_thue_id) WHERE ho_so_thue_id IS NOT NULL")
    # Hợp đồng đã đồng ý điều khoản: giá, cọc, thời hạn, Bên B và điều khoản không đổi (PDF tải lại phải giữ nguyên)
    conn.execute("""CREATE TRIGGER trg_hop_dong_khoa_dieu_khoan BEFORE UPDATE OF gia_thue, tien_coc, so_thang_coc, ngay_bat_dau,
                    dieu_khoan_phien_ban, thoi_diem_dong_y, ben_b_ho_ten, ben_b_so_giay_to, ben_b_dia_chi, ten_pdf, sha256_pdf ON hop_dong
                    WHEN OLD.thoi_diem_dong_y IS NOT NULL AND OLD.sha256_pdf IS NOT NULL
                         AND (NEW.gia_thue != OLD.gia_thue AND OLD.trang_thai != 'HieuLuc'
                              OR NEW.tien_coc != OLD.tien_coc OR NEW.so_thang_coc IS NOT OLD.so_thang_coc
                              OR NEW.ngay_bat_dau != OLD.ngay_bat_dau OR NEW.dieu_khoan_phien_ban IS NOT OLD.dieu_khoan_phien_ban
                              OR NEW.thoi_diem_dong_y IS NOT OLD.thoi_diem_dong_y OR NEW.ben_b_ho_ten IS NOT OLD.ben_b_ho_ten
                              OR NEW.ben_b_so_giay_to IS NOT OLD.ben_b_so_giay_to OR NEW.ben_b_dia_chi IS NOT OLD.ben_b_dia_chi
                              OR NEW.ten_pdf IS NOT OLD.ten_pdf OR NEW.sha256_pdf IS NOT OLD.sha256_pdf)
                    BEGIN SELECT RAISE(ABORT, 'Hợp đồng đã lập PDF theo điều khoản khách đồng ý – không sửa nội dung'); END""")

    for cot in ("ho_ten TEXT", "email TEXT", "ma_nhan_vien TEXT"):
        conn.execute(f"ALTER TABLE tai_khoan ADD COLUMN {cot}")

    for cot in ("trang_thai_phat_hanh TEXT NOT NULL DEFAULT 'DaPhatHanh' CHECK (trang_thai_phat_hanh IN ('Nhap', 'DaPhatHanh'))",
                "ngay_phat_hanh TEXT", "nguoi_phat_hanh INTEGER REFERENCES tai_khoan(id)",
                "chi_so_dien_dau REAL CHECK (chi_so_dien_dau IS NULL OR chi_so_dien_dau >= 0)",
                "chi_so_dien_cuoi REAL CHECK (chi_so_dien_cuoi IS NULL OR chi_so_dien_cuoi >= 0)",
                "don_gia_dien INTEGER CHECK (don_gia_dien IS NULL OR don_gia_dien >= 0)",
                "gia_thue_ap_dung INTEGER CHECK (gia_thue_ap_dung IS NULL OR gia_thue_ap_dung > 0)",
                "noi_dung_ck TEXT"):
        conn.execute(f"ALTER TABLE hoa_don ADD COLUMN {cot}")
    conn.execute("CREATE UNIQUE INDEX ux_hoa_don_noi_dung_ck ON hoa_don(noi_dung_ck) WHERE noi_dung_ck IS NOT NULL")
    _chay_nhieu(conn, """
    CREATE TRIGGER trg_hoa_don_chi_so BEFORE INSERT ON hoa_don
    WHEN NEW.chi_so_dien_cuoi < NEW.chi_so_dien_dau
    BEGIN SELECT RAISE(ABORT, 'Chỉ số cuối kỳ nhỏ hơn đầu kỳ'); END;
    CREATE TRIGGER trg_hoa_don_chi_so_sua BEFORE UPDATE OF chi_so_dien_dau, chi_so_dien_cuoi ON hoa_don
    WHEN NEW.chi_so_dien_cuoi < NEW.chi_so_dien_dau
    BEGIN SELECT RAISE(ABORT, 'Chỉ số cuối kỳ nhỏ hơn đầu kỳ'); END;
    CREATE TRIGGER trg_hoa_don_khong_ve_nhap BEFORE UPDATE OF trang_thai_phat_hanh ON hoa_don
    WHEN OLD.trang_thai_phat_hanh='DaPhatHanh' AND NEW.trang_thai_phat_hanh != 'DaPhatHanh'
    BEGIN SELECT RAISE(ABORT, 'Hóa đơn đã phát hành không trở lại nháp'); END;
    CREATE TRIGGER trg_hoa_don_phat_hanh_khoa BEFORE UPDATE OF tong_tien, chi_so_dien_dau, chi_so_dien_cuoi, don_gia_dien,
        gia_thue_ap_dung, han_thanh_toan, noi_dung_ck ON hoa_don
    WHEN OLD.ngay_phat_hanh IS NOT NULL
         AND (NEW.tong_tien != OLD.tong_tien OR NEW.chi_so_dien_dau IS NOT OLD.chi_so_dien_dau
              OR NEW.chi_so_dien_cuoi IS NOT OLD.chi_so_dien_cuoi OR NEW.don_gia_dien IS NOT OLD.don_gia_dien
              OR NEW.gia_thue_ap_dung IS NOT OLD.gia_thue_ap_dung OR NEW.han_thanh_toan != OLD.han_thanh_toan
              OR NEW.noi_dung_ck IS NOT OLD.noi_dung_ck)
    BEGIN SELECT RAISE(ABORT, 'Hóa đơn đã phát hành không được sửa'); END;
    CREATE TRIGGER trg_hoa_don_phat_hanh_xoa BEFORE DELETE ON hoa_don
    WHEN OLD.ngay_phat_hanh IS NOT NULL
    BEGIN SELECT RAISE(ABORT, 'Hóa đơn đã phát hành được giữ lại'); END;
    CREATE TRIGGER trg_chi_tiet_phat_hanh_insert BEFORE INSERT ON chi_tiet_hoa_don
    WHEN EXISTS (SELECT 1 FROM hoa_don h WHERE h.id=NEW.hoa_don_id AND h.ngay_phat_hanh IS NOT NULL)
    BEGIN SELECT RAISE(ABORT, 'Chi tiết hóa đơn đã phát hành không được sửa'); END;
    CREATE TRIGGER trg_chi_tiet_phat_hanh_update BEFORE UPDATE ON chi_tiet_hoa_don
    WHEN EXISTS (SELECT 1 FROM hoa_don h WHERE h.id IN (OLD.hoa_don_id, NEW.hoa_don_id) AND h.ngay_phat_hanh IS NOT NULL)
    BEGIN SELECT RAISE(ABORT, 'Chi tiết hóa đơn đã phát hành không được sửa'); END;
    CREATE TRIGGER trg_chi_tiet_phat_hanh_delete BEFORE DELETE ON chi_tiet_hoa_don
    WHEN EXISTS (SELECT 1 FROM hoa_don h WHERE h.id=OLD.hoa_don_id AND h.ngay_phat_hanh IS NOT NULL)
    BEGIN SELECT RAISE(ABORT, 'Chi tiết hóa đơn đã phát hành không được sửa'); END;
    CREATE TRIGGER trg_thanh_toan_chi_phat_hanh BEFORE INSERT ON thanh_toan
    WHEN EXISTS (SELECT 1 FROM hoa_don h WHERE h.id=NEW.hoa_don_id AND h.trang_thai_phat_hanh='Nhap')
    BEGIN SELECT RAISE(ABORT, 'Hóa đơn nháp chưa thu tiền'); END
    """)
    for cot in ("ma_giao_dich TEXT", "nguon_xac_nhan TEXT CHECK (nguon_xac_nhan IS NULL OR nguon_xac_nhan IN "
                "('QuanLyGhiNhan', 'QuanLyDoiSoat', 'NhaCungCap', 'MoPhongDemo'))"):
        conn.execute(f"ALTER TABLE thanh_toan ADD COLUMN {cot}")
    conn.execute("CREATE UNIQUE INDEX ux_thanh_toan_ma_gd ON thanh_toan(ma_giao_dich) WHERE ma_giao_dich IS NOT NULL")


def m004_gui_email(conn):
    """Gửi thông báo qua email (SMTP): lưu thời điểm gửi và lý do lỗi để người quản lý gửi lại."""
    cot = {r[1] for r in conn.execute("PRAGMA table_info(thong_bao)")}
    if "thoi_diem_gui" not in cot:
        conn.execute("ALTER TABLE thong_bao ADD COLUMN thoi_diem_gui TEXT")
    if "loi_gui" not in cot:
        conn.execute("ALTER TABLE thong_bao ADD COLUMN loi_gui TEXT")


def m005_vai_tro_nhat_ky(conn):
    """RBAC ba cấp cho tài khoản nội bộ (Quản trị – Quản lý tòa – Nhân viên) và nhật ký thao tác không sửa/xóa được."""
    cot = {r[1] for r in conn.execute("PRAGMA table_info(tai_khoan)")}
    if "chuc_vu" not in cot:
        conn.execute("""ALTER TABLE tai_khoan ADD COLUMN chuc_vu TEXT
                        CHECK (chuc_vu IS NULL OR chuc_vu IN ('QuanTri', 'QuanLyToa', 'NhanVien'))""")
    conn.execute("UPDATE tai_khoan SET chuc_vu='QuanLyToa' WHERE vai_tro='QuanLy' AND chuc_vu IS NULL")
    _chay_nhieu(conn, """
    CREATE TABLE IF NOT EXISTS nhat_ky_thao_tac (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        tai_khoan_id  INTEGER REFERENCES tai_khoan(id),
        ten_dang_nhap TEXT,
        vai_tro       TEXT,
        hanh_dong     TEXT    NOT NULL,
        doi_tuong     TEXT,
        doi_tuong_id  TEXT,
        chi_tiet      TEXT,
        ket_qua       TEXT    NOT NULL DEFAULT 'ThanhCong' CHECK (ket_qua IN ('ThanhCong', 'TuChoi', 'Loi')),
        dia_chi_ip    TEXT,
        thoi_diem     TEXT    NOT NULL
    );
    CREATE INDEX IF NOT EXISTS ix_nhat_ky_thoi_diem ON nhat_ky_thao_tac(thoi_diem);
    CREATE INDEX IF NOT EXISTS ix_nhat_ky_tai_khoan ON nhat_ky_thao_tac(tai_khoan_id, thoi_diem);
    CREATE TRIGGER IF NOT EXISTS trg_nhat_ky_khong_sua BEFORE UPDATE ON nhat_ky_thao_tac
    BEGIN SELECT RAISE(ABORT, 'Nhật ký thao tác không được sửa'); END;
    CREATE TRIGGER IF NOT EXISTS trg_nhat_ky_khong_xoa BEFORE DELETE ON nhat_ky_thao_tac
    BEGIN SELECT RAISE(ABORT, 'Nhật ký thao tác không được xóa'); END
    """)


def _dung_lai_giu_rang_buoc(conn, ten, ddl_moi, cot_chep):
    """Như _dung_lai nhưng giữ lại mọi trigger và chỉ mục đang gắn với bảng (DROP TABLE xóa chúng)."""
    giu = [r[0] for r in conn.execute("SELECT sql FROM sqlite_master WHERE tbl_name=? AND type IN ('trigger','index') "
                                      "AND sql IS NOT NULL ORDER BY type DESC", (ten,))]
    # Trigger của bảng khác (vd. trg_hoa_don_khoa_tong) nhắc tới `ten`: đổi tên kiểu cũ để SQLite không kiểm tra lại
    # chúng trong khoảng giữa DROP và RENAME (quy trình 12 bước của SQLite cho thay đổi lược đồ).
    conn.execute("PRAGMA legacy_alter_table = ON")
    try:
        _dung_lai(conn, ten, ddl_moi, cot_chep)
    finally:
        conn.execute("PRAGMA legacy_alter_table = OFF")
    for sql in giu:
        conn.execute(sql)


def m006_tra_phong_lich_su(conn):
    """v6 – sửa lỗi + mở rộng:
    - BUG-01/07: hóa đơn tháng lưu chỉ số nước (dùng chung lõi tính phí với luồng điện nước).
    - BUG-04: link hồ sơ có hạn dùng, thu hồi được (người thu hồi, thời điểm).
    - Trả phòng: biên bản kiểm tra hiện trạng + quyết toán tiền cọc (chỉ ghi thêm, ràng buộc công thức ở CSDL);
      thanh toán thêm phương thức 'CanTruCoc' để cấn trừ công nợ vào tiền cọc.
    - Audit log trước/sau: bảng lich_su_du_lieu (chỉ ghi thêm) + mã request liên kết với nhat_ky_thao_tac.
    """
    for cot in ("chi_so_nuoc_dau REAL CHECK (chi_so_nuoc_dau IS NULL OR chi_so_nuoc_dau >= 0)",
                "chi_so_nuoc_cuoi REAL CHECK (chi_so_nuoc_cuoi IS NULL OR chi_so_nuoc_cuoi >= 0)"):
        conn.execute(f"ALTER TABLE hoa_don ADD COLUMN {cot}")
    for cot in ("het_han_truy_cap TEXT", "thu_hoi_luc TEXT", "nguoi_thu_hoi INTEGER REFERENCES tai_khoan(id)"):
        conn.execute(f"ALTER TABLE ho_so_thue ADD COLUMN {cot}")

    _dung_lai_giu_rang_buoc(conn, "thanh_toan", """CREATE TABLE thanh_toan__moi (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        hoa_don_id      INTEGER NOT NULL REFERENCES hoa_don(id),
        ngay_thanh_toan TEXT    NOT NULL,
        so_tien         INTEGER NOT NULL CHECK (so_tien > 0),
        phuong_thuc     TEXT    NOT NULL CHECK (phuong_thuc IN ('TienMat', 'ChuyenKhoan', 'CanTruCoc')),
        ghi_chu         TEXT,
        nguoi_ghi_nhan  INTEGER NOT NULL REFERENCES tai_khoan(id),
        thoi_diem_ghi   TEXT    NOT NULL,
        ma_giao_dich    TEXT,
        nguon_xac_nhan  TEXT CHECK (nguon_xac_nhan IS NULL OR nguon_xac_nhan IN ('QuanLyGhiNhan', 'QuanLyDoiSoat', 'NhaCungCap',
                                                                                  'MoPhongDemo', 'QuyetToanCoc')))""",
                            ["id", "hoa_don_id", "ngay_thanh_toan", "so_tien", "phuong_thuc", "ghi_chu", "nguoi_ghi_nhan",
                             "thoi_diem_ghi", "ma_giao_dich", "nguon_xac_nhan"])

    _chay_nhieu(conn, """
    CREATE TABLE quyet_toan_tra_phong (
        hop_dong_id         INTEGER PRIMARY KEY REFERENCES hop_dong(id),
        ngay_tra_phong      TEXT    NOT NULL,
        chi_so_dien_chot    REAL    NOT NULL CHECK (chi_so_dien_chot >= 0),
        chi_so_nuoc_chot    REAL    CHECK (chi_so_nuoc_chot IS NULL OR chi_so_nuoc_chot >= 0),
        so_ngay_chua_tinh   INTEGER NOT NULL DEFAULT 0 CHECK (so_ngay_chua_tinh >= 0),
        tien_phong_cuoi     INTEGER NOT NULL CHECK (tien_phong_cuoi >= 0),
        tien_dien_nuoc_cuoi INTEGER NOT NULL CHECK (tien_dien_nuoc_cuoi >= 0),
        cong_no_hoa_don     INTEGER NOT NULL CHECK (cong_no_hoa_don >= 0),
        khau_tru_hu_hong    INTEGER NOT NULL CHECK (khau_tru_hu_hong >= 0),
        tien_coc            INTEGER NOT NULL CHECK (tien_coc >= 0),
        tien_hoan           INTEGER NOT NULL CHECK (tien_hoan >= 0),
        khach_tra_them      INTEGER NOT NULL CHECK (khach_tra_them >= 0),
        ghi_chu             TEXT,
        nguoi_lap           INTEGER NOT NULL REFERENCES tai_khoan(id),
        thoi_diem           TEXT    NOT NULL,
        CHECK (tien_hoan = 0 OR khach_tra_them = 0),
        CHECK (tien_hoan - khach_tra_them
               = tien_coc - cong_no_hoa_don - tien_phong_cuoi - tien_dien_nuoc_cuoi - khau_tru_hu_hong)
    );
    CREATE TABLE hang_muc_kiem_tra (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        hop_dong_id     INTEGER NOT NULL REFERENCES quyet_toan_tra_phong(hop_dong_id),
        hang_muc        TEXT    NOT NULL CHECK (length(trim(hang_muc)) > 0),
        tinh_trang      TEXT    NOT NULL CHECK (tinh_trang IN ('Tot', 'HuHong', 'Thieu')),
        chi_phi         INTEGER NOT NULL DEFAULT 0 CHECK (chi_phi >= 0),
        ghi_chu         TEXT,
        CHECK (tinh_trang != 'Tot' OR chi_phi = 0)
    );
    CREATE INDEX ix_hang_muc_hop_dong ON hang_muc_kiem_tra(hop_dong_id);
    CREATE TRIGGER trg_quyet_toan_khong_sua BEFORE UPDATE ON quyet_toan_tra_phong BEGIN SELECT RAISE(ABORT, 'Quyết toán trả phòng không được sửa'); END;
    CREATE TRIGGER trg_quyet_toan_khong_xoa BEFORE DELETE ON quyet_toan_tra_phong BEGIN SELECT RAISE(ABORT, 'Quyết toán trả phòng không được xóa'); END;
    CREATE TRIGGER trg_hang_muc_khong_sua BEFORE UPDATE ON hang_muc_kiem_tra BEGIN SELECT RAISE(ABORT, 'Biên bản kiểm tra không được sửa'); END;
    CREATE TRIGGER trg_hang_muc_khong_xoa BEFORE DELETE ON hang_muc_kiem_tra BEGIN SELECT RAISE(ABORT, 'Biên bản kiểm tra không được xóa'); END;
    CREATE TRIGGER trg_quyet_toan_hop_dong BEFORE INSERT ON quyet_toan_tra_phong
        WHEN NOT EXISTS (SELECT 1 FROM hop_dong h WHERE h.id=NEW.hop_dong_id AND h.trang_thai='HieuLuc'
                         AND NEW.ngay_tra_phong BETWEEN h.ngay_bat_dau AND h.ngay_ket_thuc AND NEW.tien_coc=h.tien_coc)
        BEGIN SELECT RAISE(ABORT, 'Quyết toán phải thuộc hợp đồng hiệu lực, đúng tiền cọc và ngày trong thời hạn'); END;

    CREATE TABLE lich_su_du_lieu (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        bang            TEXT    NOT NULL,
        ban_ghi_id      INTEGER,
        thao_tac        TEXT    NOT NULL CHECK (thao_tac IN ('Them', 'Sua', 'Xoa')),
        du_lieu_truoc   TEXT    CHECK (du_lieu_truoc IS NULL OR json_valid(du_lieu_truoc)),
        du_lieu_sau     TEXT    CHECK (du_lieu_sau IS NULL OR json_valid(du_lieu_sau)),
        tai_khoan_id    INTEGER REFERENCES tai_khoan(id),
        ma_yeu_cau      TEXT,
        thoi_diem       TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now', 'localtime'))
    );
    CREATE INDEX ix_lich_su_du_lieu_ban_ghi ON lich_su_du_lieu(bang, ban_ghi_id);
    CREATE INDEX ix_lich_su_du_lieu_yeu_cau ON lich_su_du_lieu(ma_yeu_cau);
    CREATE TRIGGER trg_lich_su_du_lieu_khong_sua BEFORE UPDATE ON lich_su_du_lieu BEGIN SELECT RAISE(ABORT, 'Lịch sử dữ liệu không được sửa'); END;
    CREATE TRIGGER trg_lich_su_du_lieu_khong_xoa BEFORE DELETE ON lich_su_du_lieu BEGIN SELECT RAISE(ABORT, 'Lịch sử dữ liệu không được xóa'); END;
    ALTER TABLE nhat_ky_thao_tac ADD COLUMN ma_yeu_cau TEXT;
    CREATE INDEX ix_nhat_ky_yeu_cau ON nhat_ky_thao_tac(ma_yeu_cau)""")


def m007_khach_tra_loi_sau_xem(conn):
    """v7 – sau buổi xem, quản lý đánh dấu “Đã xem” → khách tự trả lời đồng ý thuê / không thuê.

    Thêm trạng thái 'DaXem' cho yeu_cau_thue, thời điểm đã xem và cờ kết quả do khách tự chọn.
    """
    cu = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='yeu_cau_thue'").fetchone()[0]
    moi = cu.replace("'DaHenLich', 'DongYThue'", "'DaHenLich', 'DaXem', 'DongYThue'", 1)
    assert moi != cu, "Không tìm thấy danh sách trạng thái yeu_cau_thue"
    moi = re.sub(r'^CREATE TABLE (IF NOT EXISTS )?"?yeu_cau_thue"?', "CREATE TABLE yeu_cau_thue__moi", moi)
    moi = moi.rstrip().rstrip(")") + """,
        thoi_diem_da_xem TEXT,
        khach_tu_tra_loi INTEGER NOT NULL DEFAULT 0 CHECK (khach_tu_tra_loi IN (0, 1)))"""
    cot = [r[1] for r in conn.execute("PRAGMA table_info(yeu_cau_thue)")]
    _dung_lai_giu_rang_buoc(conn, "yeu_cau_thue", moi, cot)


def m008_dat_coc_truoc_ho_so(conn):
    """Khách đồng ý điều kiện thuê → chờ đặt cọc (QR) → quản lý xác nhận đã nhận cọc → mới gửi link hồ sơ.
    Chính sách mới: cọc 1 tháng cho mọi phòng (hợp đồng đã lập giữ nguyên)."""
    cu = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='yeu_cau_thue'").fetchone()[0]
    moi = cu.replace("'DaXem', 'DongYThue'", "'DaXem', 'ChoCoc', 'DongYThue'", 1)
    assert moi != cu
    moi = re.sub(r'^CREATE TABLE (IF NOT EXISTS )?"?yeu_cau_thue"?', "CREATE TABLE yeu_cau_thue__moi", moi)
    moi = moi.rstrip()[:-1] + """,
        thoi_diem_dong_y_dieu_kien TEXT,
        tien_coc_dat    INTEGER CHECK (tien_coc_dat IS NULL OR tien_coc_dat > 0),
        noi_dung_ck_coc TEXT,
        trang_thai_coc  TEXT CHECK (trang_thai_coc IS NULL OR trang_thai_coc IN ('ChoChuyen', 'DaBaoChuyen', 'DaNhan')),
        thoi_diem_bao_coc TEXT,
        thoi_diem_nhan_coc TEXT,
        nguoi_nhan_coc  INTEGER REFERENCES tai_khoan(id),
        ma_gd_coc       TEXT)"""
    cot = [r[1] for r in conn.execute("PRAGMA table_info(yeu_cau_thue)")]
    _dung_lai_giu_rang_buoc(conn, "yeu_cau_thue", moi, cot)
    conn.execute("UPDATE loai_phong SET so_thang_coc=1")
    conn.execute("UPDATE can_ho SET so_thang_coc=1")


MIGRATIONS = [(1, m001_cho_thue), (2, m002_tai_chinh), (3, m003_ho_so_pdf_qr), (4, m004_gui_email),
              (5, m005_vai_tro_nhat_ky), (6, m006_tra_phong_lich_su), (7, m007_khach_tra_loi_sau_xem),
              (8, m008_dat_coc_truoc_ho_so)]


def migrate(conn: sqlite3.Connection) -> list:
    """Áp dụng các migration còn thiếu; trả về danh sách phiên bản đã áp dụng."""
    da_ap_dung = []
    hien_tai = phien_ban(conn)
    for so, ham in MIGRATIONS:
        if so <= hien_tai:
            continue
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute("BEGIN IMMEDIATE")
        try:
            ham(conn)
            loi = conn.execute("PRAGMA foreign_key_check").fetchall()
            if loi:
                raise RuntimeError(f"Migration {so} làm hỏng khóa ngoại: {loi[:3]}")
            conn.execute("INSERT INTO phien_ban_csdl(phien_ban, thoi_diem) VALUES (?, datetime('now','localtime'))", (so,))
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        finally:
            conn.execute("PRAGMA foreign_keys = ON")
        da_ap_dung.append(so)
    return da_ap_dung
