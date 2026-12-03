-- MIG-001 / THIET KE CHOT 1.0
-- Chot pham vi trien khai noi bo, khong phai xac nhan khao sat.
-- Chi ap dung vao BAN SAO da kiem tra; khong sua DB demo dang chay.
-- Caller phai rollback khi loi; khong dung script nay de nang cap ban du thao cu.
-- Cac guard chi bao ve thao tac moi; can kiem tra du lieu ton tai truoc khi ap dung.
PRAGMA foreign_keys = ON;
BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS lich_su_migration (
    ma TEXT PRIMARY KEY,
    mo_ta TEXT NOT NULL,
    thoi_diem TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
-- Re-application deliberately fails; caller rolls back and verifies the version.
INSERT INTO lich_su_migration(ma, mo_ta)
VALUES ('MIG-001', 'Design v1.0: utility, rental history, scope and immutable invoice sources');

CREATE TABLE chi_so_dien_nuoc (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    can_ho_id INTEGER NOT NULL REFERENCES can_ho(id),
    ky TEXT NOT NULL CHECK (
        length(ky)=7 AND ky GLOB '[0-9][0-9]/[0-9][0-9][0-9][0-9]'
        AND CAST(substr(ky,1,2) AS INTEGER) BETWEEN 1 AND 12
        AND CAST(substr(ky,4,4) AS INTEGER) BETWEEN 1 AND 9999),
    dien_cu REAL NOT NULL CHECK(typeof(dien_cu) IN ('integer','real') AND dien_cu >= 0 AND dien_cu < 1e15),
    dien_moi REAL NOT NULL CHECK(typeof(dien_moi) IN ('integer','real') AND dien_moi >= dien_cu AND dien_moi < 1e15),
    nuoc_cu REAL NOT NULL CHECK(typeof(nuoc_cu) IN ('integer','real') AND nuoc_cu >= 0 AND nuoc_cu < 1e15),
    nuoc_moi REAL NOT NULL CHECK(typeof(nuoc_moi) IN ('integer','real') AND nuoc_moi >= nuoc_cu AND nuoc_moi < 1e15),
    ngay_ghi TEXT NOT NULL,
    nguoi_ghi INTEGER NOT NULL REFERENCES tai_khoan(id),
    ghi_chu TEXT,
    UNIQUE(can_ho_id, ky)
);

CREATE TABLE cau_hinh_phi_ky (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hop_dong_id INTEGER NOT NULL REFERENCES hop_dong(id),
    ky TEXT NOT NULL CHECK (
        length(ky)=7 AND ky GLOB '[0-9][0-9]/[0-9][0-9][0-9][0-9]'
        AND CAST(substr(ky,1,2) AS INTEGER) BETWEEN 1 AND 12
        AND CAST(substr(ky,4,4) AS INTEGER) BETWEEN 1 AND 9999),
    don_gia_dien INTEGER NOT NULL CHECK(typeof(don_gia_dien)='integer' AND don_gia_dien >= 0),
    don_gia_nuoc INTEGER NOT NULL CHECK(typeof(don_gia_nuoc)='integer' AND don_gia_nuoc >= 0),
    phi_dich_vu INTEGER NOT NULL CHECK(typeof(phi_dich_vu)='integer' AND phi_dich_vu >= 0),
    nguoi_xac_nhan INTEGER NOT NULL REFERENCES tai_khoan(id),
    thoi_diem TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(hop_dong_id, ky)
);

-- Existing invoices stay valid without this optional provenance record.
-- Amounts remain snapshotted in chi_tiet_hoa_don, not recalculated from current prices.
CREATE TABLE nguon_lap_hoa_don (
    hoa_don_id INTEGER PRIMARY KEY REFERENCES hoa_don(id),
    chi_so_id INTEGER NOT NULL REFERENCES chi_so_dien_nuoc(id),
    cau_hinh_phi_id INTEGER NOT NULL REFERENCES cau_hinh_phi_ky(id),
    tu_ngay TEXT NOT NULL,
    den_ngay TEXT NOT NULL,
    so_ngay_thue INTEGER NOT NULL CHECK(typeof(so_ngay_thue)='integer' AND so_ngay_thue BETWEEN 1 AND 31),
    so_ngay_thang INTEGER NOT NULL CHECK(typeof(so_ngay_thang)='integer' AND so_ngay_thang BETWEEN 28 AND 31),
    thoi_diem TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK(den_ngay>=tu_ngay AND so_ngay_thue=julianday(den_ngay)-julianday(tu_ngay)+1)
);
CREATE INDEX ix_nguon_chi_so ON nguon_lap_hoa_don(chi_so_id);
CREATE INDEX ix_nguon_cau_hinh ON nguon_lap_hoa_don(cau_hinh_phi_id);

CREATE TRIGGER trg_nguon_kiem_tra BEFORE INSERT ON nguon_lap_hoa_don
WHEN NOT EXISTS (
    SELECT 1 FROM hoa_don hd
    JOIN hop_dong h ON h.id=hd.hop_dong_id
    JOIN chi_so_dien_nuoc cs ON cs.id=NEW.chi_so_id
    JOIN cau_hinh_phi_ky cp ON cp.id=NEW.cau_hinh_phi_id
    WHERE hd.id=NEW.hoa_don_id AND cs.can_ho_id=h.can_ho_id
      AND cs.ky=hd.ky AND cp.ky=hd.ky AND cp.hop_dong_id=h.id
      AND strftime('%m/%Y',julianday(NEW.tu_ngay))=hd.ky
      AND strftime('%m/%Y',julianday(NEW.den_ngay))=hd.ky
      AND NEW.tu_ngay>=h.ngay_bat_dau AND NEW.den_ngay<=h.ngay_ket_thuc
      AND NEW.so_ngay_thang=CAST(strftime('%d',date(NEW.tu_ngay,'start of month','+1 month','-1 day')) AS INTEGER)
)
BEGIN SELECT RAISE(ABORT, 'Invoice source does not match apartment, contract or period'); END;
CREATE TRIGGER trg_nguon_khoa_sua BEFORE UPDATE ON nguon_lap_hoa_don
BEGIN SELECT RAISE(ABORT, 'Invoice provenance is immutable; correction workflow required'); END;
CREATE TRIGGER trg_nguon_khoa_xoa BEFORE DELETE ON nguon_lap_hoa_don
BEGIN SELECT RAISE(ABORT, 'Invoice provenance is retained for audit'); END;
CREATE TRIGGER trg_chi_so_khoa_sua BEFORE UPDATE ON chi_so_dien_nuoc
WHEN EXISTS(SELECT 1 FROM nguon_lap_hoa_don WHERE chi_so_id=OLD.id)
BEGIN SELECT RAISE(ABORT, 'Meter reading already used by invoice'); END;
CREATE TRIGGER trg_chi_so_khoa_xoa BEFORE DELETE ON chi_so_dien_nuoc
WHEN EXISTS(SELECT 1 FROM nguon_lap_hoa_don WHERE chi_so_id=OLD.id)
BEGIN SELECT RAISE(ABORT, 'Meter reading already used by invoice'); END;
CREATE TRIGGER trg_phi_khoa_sua BEFORE UPDATE ON cau_hinh_phi_ky
WHEN EXISTS(SELECT 1 FROM nguon_lap_hoa_don WHERE cau_hinh_phi_id=OLD.id)
BEGIN SELECT RAISE(ABORT, 'Fee configuration already used by invoice'); END;
CREATE TRIGGER trg_phi_khoa_xoa BEFORE DELETE ON cau_hinh_phi_ky
WHEN EXISTS(SELECT 1 FROM nguon_lap_hoa_don WHERE cau_hinh_phi_id=OLD.id)
BEGIN SELECT RAISE(ABORT, 'Fee configuration already used by invoice'); END;
-- Block changing baseline identities after the optional provenance has been attached.
CREATE TRIGGER trg_hoa_don_khoa_nguon BEFORE UPDATE OF hop_dong_id, ky ON hoa_don
WHEN EXISTS(SELECT 1 FROM nguon_lap_hoa_don WHERE hoa_don_id=OLD.id)
AND (NEW.hop_dong_id != OLD.hop_dong_id OR NEW.ky != OLD.ky)
BEGIN SELECT RAISE(ABORT, 'Cannot move invoice after provenance is attached'); END;
CREATE TRIGGER trg_hop_dong_khoa_can_ho BEFORE UPDATE OF can_ho_id ON hop_dong
WHEN NEW.can_ho_id != OLD.can_ho_id AND EXISTS(
    SELECT 1 FROM hoa_don hd JOIN nguon_lap_hoa_don n ON n.hoa_don_id=hd.id WHERE hd.hop_dong_id=OLD.id)
BEGIN SELECT RAISE(ABORT, 'Cannot move contract after invoicing'); END;


ALTER TABLE can_ho ADD COLUMN so_phong_ngu INTEGER CHECK(so_phong_ngu IS NULL OR (typeof(so_phong_ngu)='integer' AND so_phong_ngu>=0));
ALTER TABLE can_ho ADD COLUMN mo_ta_noi_that TEXT;
ALTER TABLE hop_dong ADD COLUMN phien_ban INTEGER NOT NULL DEFAULT 1 CHECK(typeof(phien_ban)='integer' AND phien_ban>0);

CREATE TABLE pham_vi_khach_thue (
    khach_thue_id INTEGER NOT NULL REFERENCES khach_thue(id),
    toa_nha TEXT NOT NULL CHECK(length(trim(toa_nha))>0),
    nguoi_gan INTEGER REFERENCES tai_khoan(id),
    nguon TEXT NOT NULL CHECK(nguon IN ('MigrationHopDong','CapMoi')),
    thoi_diem TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(khach_thue_id,toa_nha)
);
-- Historic grants derived only from existing rental relationships, no invented approver.
INSERT INTO pham_vi_khach_thue(khach_thue_id,toa_nha,nguon)
SELECT DISTINCT h.khach_thue_id,c.toa_nha,'MigrationHopDong'
FROM hop_dong h JOIN can_ho c ON c.id=h.can_ho_id;

CREATE TABLE lich_su_hop_dong (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hop_dong_id INTEGER NOT NULL REFERENCES hop_dong(id),
    su_kien TEXT NOT NULL CHECK(su_kien IN ('Tao','KichHoat','GiaHan','KetThuc')),
    ngay_ket_thuc_cu TEXT,
    ngay_ket_thuc_moi TEXT,
    trang_thai_cu TEXT,
    trang_thai_moi TEXT NOT NULL CHECK(trang_thai_moi IN ('Nhap','HieuLuc','DaKetThuc')),
    ly_do TEXT NOT NULL CHECK(length(trim(ly_do))>0),
    nguoi_thuc_hien INTEGER NOT NULL REFERENCES tai_khoan(id),
    thoi_diem TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX ix_lich_su_hop_dong ON lich_su_hop_dong(hop_dong_id,id);

CREATE TABLE ket_thuc_hop_dong (
    hop_dong_id INTEGER PRIMARY KEY REFERENCES hop_dong(id),
    ngay_thuc_te TEXT NOT NULL,
    ly_do TEXT NOT NULL CHECK(length(trim(ly_do))>0),
    can_sua_chua INTEGER NOT NULL CHECK(can_sua_chua IN (0,1)),
    nguoi_xac_nhan INTEGER NOT NULL REFERENCES tai_khoan(id),
    thoi_diem TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE khoa_ghi_nhan_thanh_toan (
    ma_yeu_cau TEXT PRIMARY KEY CHECK(length(ma_yeu_cau) BETWEEN 16 AND 128),
    thanh_toan_id INTEGER NOT NULL UNIQUE REFERENCES thanh_toan(id),
    hoa_don_id INTEGER NOT NULL REFERENCES hoa_don(id),
    nguoi_ghi INTEGER NOT NULL REFERENCES tai_khoan(id),
    thoi_diem TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TRIGGER trg_khoa_thu_khop BEFORE INSERT ON khoa_ghi_nhan_thanh_toan
WHEN NOT EXISTS(SELECT 1 FROM thanh_toan t WHERE t.id=NEW.thanh_toan_id AND t.hoa_don_id=NEW.hoa_don_id AND t.nguoi_ghi_nhan=NEW.nguoi_ghi)
BEGIN SELECT RAISE(ABORT,'Payment request does not match recorded transaction'); END;

CREATE TRIGGER trg_validate_hop_dong_insert BEFORE INSERT ON hop_dong
WHEN NOT (((typeof(NEW.ngay_lap)='text' AND length(NEW.ngay_lap)=10 AND NEW.ngay_lap GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]' AND strftime('%Y-%m-%d', julianday(NEW.ngay_lap)) IS NOT NULL AND strftime('%Y-%m-%d', julianday(NEW.ngay_lap))=NEW.ngay_lap)) AND ((typeof(NEW.ngay_bat_dau)='text' AND length(NEW.ngay_bat_dau)=10 AND NEW.ngay_bat_dau GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]' AND strftime('%Y-%m-%d', julianday(NEW.ngay_bat_dau)) IS NOT NULL AND strftime('%Y-%m-%d', julianday(NEW.ngay_bat_dau))=NEW.ngay_bat_dau)) AND ((typeof(NEW.ngay_ket_thuc)='text' AND length(NEW.ngay_ket_thuc)=10 AND NEW.ngay_ket_thuc GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]' AND strftime('%Y-%m-%d', julianday(NEW.ngay_ket_thuc)) IS NOT NULL AND strftime('%Y-%m-%d', julianday(NEW.ngay_ket_thuc))=NEW.ngay_ket_thuc)) AND (typeof(NEW.gia_thue)='integer' AND NEW.gia_thue BETWEEN 1 AND 999999999999) AND (typeof(NEW.tien_coc)='integer' AND NEW.tien_coc BETWEEN 0 AND 999999999999) AND (typeof(NEW.han_thanh_toan)='integer'))
BEGIN SELECT RAISE(ABORT,'Invalid calendar date or integer amount'); END;

CREATE TRIGGER trg_validate_hop_dong_update BEFORE UPDATE ON hop_dong
WHEN NOT (((typeof(NEW.ngay_lap)='text' AND length(NEW.ngay_lap)=10 AND NEW.ngay_lap GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]' AND strftime('%Y-%m-%d', julianday(NEW.ngay_lap)) IS NOT NULL AND strftime('%Y-%m-%d', julianday(NEW.ngay_lap))=NEW.ngay_lap)) AND ((typeof(NEW.ngay_bat_dau)='text' AND length(NEW.ngay_bat_dau)=10 AND NEW.ngay_bat_dau GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]' AND strftime('%Y-%m-%d', julianday(NEW.ngay_bat_dau)) IS NOT NULL AND strftime('%Y-%m-%d', julianday(NEW.ngay_bat_dau))=NEW.ngay_bat_dau)) AND ((typeof(NEW.ngay_ket_thuc)='text' AND length(NEW.ngay_ket_thuc)=10 AND NEW.ngay_ket_thuc GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]' AND strftime('%Y-%m-%d', julianday(NEW.ngay_ket_thuc)) IS NOT NULL AND strftime('%Y-%m-%d', julianday(NEW.ngay_ket_thuc))=NEW.ngay_ket_thuc)) AND (typeof(NEW.gia_thue)='integer' AND NEW.gia_thue BETWEEN 1 AND 999999999999) AND (typeof(NEW.tien_coc)='integer' AND NEW.tien_coc BETWEEN 0 AND 999999999999) AND (typeof(NEW.han_thanh_toan)='integer'))
BEGIN SELECT RAISE(ABORT,'Invalid calendar date or integer amount'); END;

CREATE TRIGGER trg_validate_can_ho_insert BEFORE INSERT ON can_ho
WHEN NOT ((typeof(NEW.gia_niem_yet)='integer' AND NEW.gia_niem_yet BETWEEN 1 AND 999999999999))
BEGIN SELECT RAISE(ABORT,'Invalid calendar date or integer amount'); END;

CREATE TRIGGER trg_validate_can_ho_update BEFORE UPDATE ON can_ho
WHEN NOT ((typeof(NEW.gia_niem_yet)='integer' AND NEW.gia_niem_yet BETWEEN 1 AND 999999999999))
BEGIN SELECT RAISE(ABORT,'Invalid calendar date or integer amount'); END;

CREATE TRIGGER trg_validate_hoa_don_insert BEFORE INSERT ON hoa_don
WHEN NOT (((typeof(NEW.ngay_lap)='text' AND length(NEW.ngay_lap)=10 AND NEW.ngay_lap GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]' AND strftime('%Y-%m-%d', julianday(NEW.ngay_lap)) IS NOT NULL AND strftime('%Y-%m-%d', julianday(NEW.ngay_lap))=NEW.ngay_lap)) AND ((typeof(NEW.han_thanh_toan)='text' AND length(NEW.han_thanh_toan)=10 AND NEW.han_thanh_toan GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]' AND strftime('%Y-%m-%d', julianday(NEW.han_thanh_toan)) IS NOT NULL AND strftime('%Y-%m-%d', julianday(NEW.han_thanh_toan))=NEW.han_thanh_toan)) AND (typeof(NEW.tong_tien)='integer' AND NEW.tong_tien BETWEEN 1 AND 999999999999))
BEGIN SELECT RAISE(ABORT,'Invalid calendar date or integer amount'); END;

CREATE TRIGGER trg_validate_hoa_don_update BEFORE UPDATE ON hoa_don
WHEN NOT (((typeof(NEW.ngay_lap)='text' AND length(NEW.ngay_lap)=10 AND NEW.ngay_lap GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]' AND strftime('%Y-%m-%d', julianday(NEW.ngay_lap)) IS NOT NULL AND strftime('%Y-%m-%d', julianday(NEW.ngay_lap))=NEW.ngay_lap)) AND ((typeof(NEW.han_thanh_toan)='text' AND length(NEW.han_thanh_toan)=10 AND NEW.han_thanh_toan GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]' AND strftime('%Y-%m-%d', julianday(NEW.han_thanh_toan)) IS NOT NULL AND strftime('%Y-%m-%d', julianday(NEW.han_thanh_toan))=NEW.han_thanh_toan)) AND (typeof(NEW.tong_tien)='integer' AND NEW.tong_tien BETWEEN 1 AND 999999999999))
BEGIN SELECT RAISE(ABORT,'Invalid calendar date or integer amount'); END;

CREATE TRIGGER trg_validate_thanh_toan_insert BEFORE INSERT ON thanh_toan
WHEN NOT (((typeof(NEW.ngay_thanh_toan)='text' AND length(NEW.ngay_thanh_toan)=10 AND NEW.ngay_thanh_toan GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]' AND strftime('%Y-%m-%d', julianday(NEW.ngay_thanh_toan)) IS NOT NULL AND strftime('%Y-%m-%d', julianday(NEW.ngay_thanh_toan))=NEW.ngay_thanh_toan)) AND (typeof(NEW.so_tien)='integer' AND NEW.so_tien BETWEEN 1 AND 999999999999))
BEGIN SELECT RAISE(ABORT,'Invalid calendar date or integer amount'); END;

CREATE TRIGGER trg_validate_thanh_toan_update BEFORE UPDATE ON thanh_toan
WHEN NOT (((typeof(NEW.ngay_thanh_toan)='text' AND length(NEW.ngay_thanh_toan)=10 AND NEW.ngay_thanh_toan GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]' AND strftime('%Y-%m-%d', julianday(NEW.ngay_thanh_toan)) IS NOT NULL AND strftime('%Y-%m-%d', julianday(NEW.ngay_thanh_toan))=NEW.ngay_thanh_toan)) AND (typeof(NEW.so_tien)='integer' AND NEW.so_tien BETWEEN 1 AND 999999999999))
BEGIN SELECT RAISE(ABORT,'Invalid calendar date or integer amount'); END;

CREATE TRIGGER trg_validate_chi_tiet_hoa_don_insert BEFORE INSERT ON chi_tiet_hoa_don
WHEN NOT ((typeof(NEW.don_gia)='integer' AND NEW.don_gia BETWEEN 0 AND 999999999999) AND (typeof(NEW.thanh_tien)='integer' AND NEW.thanh_tien BETWEEN 0 AND 999999999999))
BEGIN SELECT RAISE(ABORT,'Invalid calendar date or integer amount'); END;

CREATE TRIGGER trg_validate_chi_tiet_hoa_don_update BEFORE UPDATE ON chi_tiet_hoa_don
WHEN NOT ((typeof(NEW.don_gia)='integer' AND NEW.don_gia BETWEEN 0 AND 999999999999) AND (typeof(NEW.thanh_tien)='integer' AND NEW.thanh_tien BETWEEN 0 AND 999999999999))
BEGIN SELECT RAISE(ABORT,'Invalid calendar date or integer amount'); END;

CREATE TRIGGER trg_validate_chi_so_dien_nuoc_insert BEFORE INSERT ON chi_so_dien_nuoc
WHEN NOT (((typeof(NEW.ngay_ghi)='text' AND length(NEW.ngay_ghi)=10 AND NEW.ngay_ghi GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]' AND strftime('%Y-%m-%d', julianday(NEW.ngay_ghi)) IS NOT NULL AND strftime('%Y-%m-%d', julianday(NEW.ngay_ghi))=NEW.ngay_ghi)))
BEGIN SELECT RAISE(ABORT,'Invalid calendar date or integer amount'); END;

CREATE TRIGGER trg_validate_chi_so_dien_nuoc_update BEFORE UPDATE ON chi_so_dien_nuoc
WHEN NOT (((typeof(NEW.ngay_ghi)='text' AND length(NEW.ngay_ghi)=10 AND NEW.ngay_ghi GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]' AND strftime('%Y-%m-%d', julianday(NEW.ngay_ghi)) IS NOT NULL AND strftime('%Y-%m-%d', julianday(NEW.ngay_ghi))=NEW.ngay_ghi)))
BEGIN SELECT RAISE(ABORT,'Invalid calendar date or integer amount'); END;

CREATE TRIGGER trg_validate_ket_thuc_hop_dong_insert BEFORE INSERT ON ket_thuc_hop_dong
WHEN NOT (((typeof(NEW.ngay_thuc_te)='text' AND length(NEW.ngay_thuc_te)=10 AND NEW.ngay_thuc_te GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]' AND strftime('%Y-%m-%d', julianday(NEW.ngay_thuc_te)) IS NOT NULL AND strftime('%Y-%m-%d', julianday(NEW.ngay_thuc_te))=NEW.ngay_thuc_te)))
BEGIN SELECT RAISE(ABORT,'Invalid calendar date or integer amount'); END;

CREATE TRIGGER trg_validate_ket_thuc_hop_dong_update BEFORE UPDATE ON ket_thuc_hop_dong
WHEN NOT (((typeof(NEW.ngay_thuc_te)='text' AND length(NEW.ngay_thuc_te)=10 AND NEW.ngay_thuc_te GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]' AND strftime('%Y-%m-%d', julianday(NEW.ngay_thuc_te)) IS NOT NULL AND strftime('%Y-%m-%d', julianday(NEW.ngay_thuc_te))=NEW.ngay_thuc_te)))
BEGIN SELECT RAISE(ABORT,'Invalid calendar date or integer amount'); END;

CREATE TRIGGER trg_validate_nguon_lap_hoa_don_insert BEFORE INSERT ON nguon_lap_hoa_don
WHEN NOT (((typeof(NEW.tu_ngay)='text' AND length(NEW.tu_ngay)=10 AND NEW.tu_ngay GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]' AND strftime('%Y-%m-%d', julianday(NEW.tu_ngay)) IS NOT NULL AND strftime('%Y-%m-%d', julianday(NEW.tu_ngay))=NEW.tu_ngay)) AND ((typeof(NEW.den_ngay)='text' AND length(NEW.den_ngay)=10 AND NEW.den_ngay GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]' AND strftime('%Y-%m-%d', julianday(NEW.den_ngay)) IS NOT NULL AND strftime('%Y-%m-%d', julianday(NEW.den_ngay))=NEW.den_ngay)))
BEGIN SELECT RAISE(ABORT,'Invalid calendar date or integer amount'); END;

CREATE TRIGGER trg_validate_nguon_lap_hoa_don_update BEFORE UPDATE ON nguon_lap_hoa_don
WHEN NOT (((typeof(NEW.tu_ngay)='text' AND length(NEW.tu_ngay)=10 AND NEW.tu_ngay GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]' AND strftime('%Y-%m-%d', julianday(NEW.tu_ngay)) IS NOT NULL AND strftime('%Y-%m-%d', julianday(NEW.tu_ngay))=NEW.tu_ngay)) AND ((typeof(NEW.den_ngay)='text' AND length(NEW.den_ngay)=10 AND NEW.den_ngay GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]' AND strftime('%Y-%m-%d', julianday(NEW.den_ngay)) IS NOT NULL AND strftime('%Y-%m-%d', julianday(NEW.den_ngay))=NEW.den_ngay)))
BEGIN SELECT RAISE(ABORT,'Invalid calendar date or integer amount'); END;


CREATE TRIGGER trg_nguon_tong_khop BEFORE INSERT ON nguon_lap_hoa_don
WHEN NOT EXISTS(SELECT 1 FROM hoa_don h WHERE h.id=NEW.hoa_don_id
 AND h.tong_tien=(SELECT SUM(c.thanh_tien) FROM chi_tiet_hoa_don c WHERE c.hoa_don_id=h.id))
BEGIN SELECT RAISE(ABORT,'Invoice total must equal sum of details before finalization'); END;

CREATE TRIGGER trg_hoa_don_khoa_tong BEFORE UPDATE OF tong_tien ON hoa_don
WHEN NEW.tong_tien!=OLD.tong_tien AND (
 EXISTS(SELECT 1 FROM nguon_lap_hoa_don n WHERE n.hoa_don_id=OLD.id)
 OR EXISTS(SELECT 1 FROM thanh_toan t WHERE t.hoa_don_id=OLD.id))
BEGIN SELECT RAISE(ABORT,'Issued or paid invoice amount is immutable'); END;

CREATE TRIGGER trg_hoa_don_khoa_xoa BEFORE DELETE ON hoa_don
WHEN EXISTS(SELECT 1 FROM nguon_lap_hoa_don n WHERE n.hoa_don_id=OLD.id)
 OR EXISTS(SELECT 1 FROM thanh_toan t WHERE t.hoa_don_id=OLD.id)
BEGIN SELECT RAISE(ABORT,'Issued or paid invoice is retained'); END;

CREATE TRIGGER trg_chi_tiet_khoa_insert BEFORE INSERT ON chi_tiet_hoa_don
WHEN EXISTS(SELECT 1 FROM nguon_lap_hoa_don n WHERE n.hoa_don_id=NEW.hoa_don_id) OR EXISTS(SELECT 1 FROM thanh_toan t WHERE t.hoa_don_id=NEW.hoa_don_id)
BEGIN SELECT RAISE(ABORT,'Details of issued or paid invoice are immutable'); END;

CREATE TRIGGER trg_chi_tiet_khoa_update BEFORE UPDATE ON chi_tiet_hoa_don
WHEN EXISTS(SELECT 1 FROM nguon_lap_hoa_don n WHERE n.hoa_don_id=OLD.hoa_don_id) OR EXISTS(SELECT 1 FROM thanh_toan t WHERE t.hoa_don_id=OLD.hoa_don_id) OR EXISTS(SELECT 1 FROM nguon_lap_hoa_don n WHERE n.hoa_don_id=NEW.hoa_don_id) OR EXISTS(SELECT 1 FROM thanh_toan t WHERE t.hoa_don_id=NEW.hoa_don_id)
BEGIN SELECT RAISE(ABORT,'Details of issued or paid invoice are immutable'); END;

CREATE TRIGGER trg_chi_tiet_khoa_delete BEFORE DELETE ON chi_tiet_hoa_don
WHEN EXISTS(SELECT 1 FROM nguon_lap_hoa_don n WHERE n.hoa_don_id=OLD.hoa_don_id) OR EXISTS(SELECT 1 FROM thanh_toan t WHERE t.hoa_don_id=OLD.hoa_don_id)
BEGIN SELECT RAISE(ABORT,'Details of issued or paid invoice are immutable'); END;


CREATE TRIGGER trg_ket_thuc_khop BEFORE INSERT ON ket_thuc_hop_dong
WHEN NOT EXISTS(SELECT 1 FROM hop_dong h WHERE h.id=NEW.hop_dong_id AND h.trang_thai='HieuLuc'
AND NEW.ngay_thuc_te BETWEEN h.ngay_bat_dau AND h.ngay_ket_thuc)
BEGIN SELECT RAISE(ABORT,'Close-out must refer to an active contract and a date within its term'); END;
CREATE TRIGGER trg_ket_thuc_bat_buoc BEFORE UPDATE OF trang_thai ON hop_dong
WHEN OLD.trang_thai='HieuLuc' AND NEW.trang_thai='DaKetThuc'
AND NOT EXISTS(SELECT 1 FROM ket_thuc_hop_dong k WHERE k.hop_dong_id=OLD.id)
BEGIN SELECT RAISE(ABORT,'Record actual close-out date and reason first'); END;
CREATE TRIGGER trg_hop_dong_trang_thai BEFORE UPDATE OF trang_thai ON hop_dong
WHEN OLD.trang_thai!=NEW.trang_thai AND NOT(
 (OLD.trang_thai='Nhap' AND NEW.trang_thai='HieuLuc')
 OR (OLD.trang_thai='HieuLuc' AND NEW.trang_thai='DaKetThuc'))
BEGIN SELECT RAISE(ABORT,'Invalid rental state transition'); END;
CREATE TRIGGER trg_hop_dong_kich_hoat_insert BEFORE INSERT ON hop_dong
WHEN NEW.trang_thai='HieuLuc' AND NOT EXISTS(SELECT 1 FROM can_ho c WHERE c.id=NEW.can_ho_id AND c.trang_thai='Trong')
BEGIN SELECT RAISE(ABORT,'Apartment must be available before activation'); END;
CREATE TRIGGER trg_hop_dong_kich_hoat_update BEFORE UPDATE OF trang_thai ON hop_dong
WHEN OLD.trang_thai!='HieuLuc' AND NEW.trang_thai='HieuLuc'
AND NOT EXISTS(SELECT 1 FROM can_ho c WHERE c.id=NEW.can_ho_id AND c.trang_thai='Trong')
BEGIN SELECT RAISE(ABORT,'Apartment must be available before activation'); END;
CREATE TRIGGER trg_hop_dong_dong_bo_insert AFTER INSERT ON hop_dong
WHEN NEW.trang_thai='HieuLuc'
BEGIN UPDATE can_ho SET trang_thai='DangThue' WHERE id=NEW.can_ho_id; END;
CREATE TRIGGER trg_hop_dong_dong_bo_update AFTER UPDATE OF trang_thai ON hop_dong
WHEN OLD.trang_thai!=NEW.trang_thai
BEGIN
 UPDATE can_ho SET trang_thai=CASE
  WHEN NEW.trang_thai='HieuLuc' THEN 'DangThue'
  WHEN NEW.trang_thai='DaKetThuc' AND EXISTS(SELECT 1 FROM ket_thuc_hop_dong k WHERE k.hop_dong_id=NEW.id AND k.can_sua_chua=1) THEN 'DangSuaChua'
  ELSE 'Trong' END
 WHERE id=NEW.can_ho_id;
END;
CREATE TRIGGER trg_can_ho_khong_lech BEFORE UPDATE OF trang_thai ON can_ho
WHEN NEW.trang_thai!='DangThue' AND EXISTS(SELECT 1 FROM hop_dong h WHERE h.can_ho_id=NEW.id AND h.trang_thai='HieuLuc')
BEGIN SELECT RAISE(ABORT,'Active contract requires occupied apartment status'); END;
CREATE TRIGGER trg_hop_dong_khoa_chuyen_can BEFORE UPDATE OF can_ho_id,khach_thue_id ON hop_dong
WHEN OLD.trang_thai!='Nhap' AND (NEW.can_ho_id!=OLD.can_ho_id OR NEW.khach_thue_id!=OLD.khach_thue_id)
BEGIN SELECT RAISE(ABORT,'Active or ended contract identities cannot be changed'); END;
CREATE TRIGGER trg_hop_dong_khoa_dieu_khoan BEFORE UPDATE OF gia_thue,tien_coc,ngay_bat_dau,han_thanh_toan ON hop_dong
WHEN OLD.trang_thai!='Nhap' AND (NEW.gia_thue!=OLD.gia_thue OR NEW.tien_coc!=OLD.tien_coc OR NEW.ngay_bat_dau!=OLD.ngay_bat_dau OR NEW.han_thanh_toan!=OLD.han_thanh_toan)
BEGIN SELECT RAISE(ABORT,'Activated contract terms are immutable in version 1'); END;
CREATE TRIGGER trg_hop_dong_gia_han BEFORE UPDATE OF ngay_ket_thuc ON hop_dong
WHEN NEW.ngay_ket_thuc!=OLD.ngay_ket_thuc AND (OLD.trang_thai='DaKetThuc' OR (OLD.trang_thai='HieuLuc' AND NEW.ngay_ket_thuc<=OLD.ngay_ket_thuc))
BEGIN SELECT RAISE(ABORT,'Only active contract extensions are allowed'); END;

CREATE TRIGGER trg_audit_lich_su_hop_dong_update BEFORE UPDATE ON lich_su_hop_dong
BEGIN SELECT RAISE(ABORT,'Audit record is append-only'); END;

CREATE TRIGGER trg_audit_lich_su_hop_dong_delete BEFORE DELETE ON lich_su_hop_dong
BEGIN SELECT RAISE(ABORT,'Audit record is append-only'); END;

CREATE TRIGGER trg_audit_ket_thuc_hop_dong_update BEFORE UPDATE ON ket_thuc_hop_dong
BEGIN SELECT RAISE(ABORT,'Audit record is append-only'); END;

CREATE TRIGGER trg_audit_ket_thuc_hop_dong_delete BEFORE DELETE ON ket_thuc_hop_dong
BEGIN SELECT RAISE(ABORT,'Audit record is append-only'); END;

CREATE TRIGGER trg_audit_khoa_ghi_nhan_thanh_toan_update BEFORE UPDATE ON khoa_ghi_nhan_thanh_toan
BEGIN SELECT RAISE(ABORT,'Audit record is append-only'); END;

CREATE TRIGGER trg_audit_khoa_ghi_nhan_thanh_toan_delete BEFORE DELETE ON khoa_ghi_nhan_thanh_toan
BEGIN SELECT RAISE(ABORT,'Audit record is append-only'); END;

COMMIT;
