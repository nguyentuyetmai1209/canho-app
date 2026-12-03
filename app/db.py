"""Kết nối SQLite và khởi tạo dữ liệu mẫu."""
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path

from flask import current_app, g, has_request_context, request
from werkzeug.security import generate_password_hash

SCHEMA = Path(__file__).with_name("schema.sql")

# Mật khẩu thử nghiệm dùng chung cho mọi tài khoản mẫu (chỉ dùng trên máy phát triển).
MAT_KHAU_MAU = "Matkhau@123"


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        conn = sqlite3.connect(current_app.config["DATABASE"], isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        g.db = conn
        if has_request_context():
            g.ma_yeu_cau = uuid.uuid4().hex[:16]
        if current_app.config.get("LICH_SU_DU_LIEU", True) and not (has_request_context() and request.endpoint == "static"):
            bat_lich_su_du_lieu(conn, g.get("ma_yeu_cau"))
    return g.db


# ---------------------------------------------------------------- Lịch sử dữ liệu trước/sau (audit)
# Bảng nghiệp vụ được ghi lại mọi thêm/sửa/xóa kèm toàn bộ giá trị trước và sau (JSON). Cột bí mật bị loại.
BANG_LICH_SU = ("hoa_don", "hop_dong", "thanh_toan", "can_ho", "khach_thue", "tai_khoan", "bao_chuyen_khoan",
                "yeu_cau_sua_chua", "ho_so_thue", "quyet_toan_tra_phong", "phi_hop_dong", "yeu_cau_thue", "toa_nha")
COT_BI_MAT = {"tai_khoan": {"mat_khau_ma_hoa"}, "ho_so_thue": {"ma_truy_cap"}, "yeu_cau_thue": {"ma_tra_cuu"}}


def bat_lich_su_du_lieu(conn: sqlite3.Connection, ma_yeu_cau: str | None = None, tai_khoan_id: int | None = None) -> None:
    """Đăng ký TEMP trigger (chỉ sống trong kết nối này) ghi vào main.lich_su_du_lieu.

    Dùng TEMP trigger thay cho trigger cố định để biết *ai* và *request nào* gây ra thay đổi: hai giá trị đó nằm
    trong bảng tạm ngu_canh của chính kết nối. CSDL chưa có bảng lich_su_du_lieu (trước migration 6) → bỏ qua.
    """
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='lich_su_du_lieu'").fetchone():
        return
    conn.execute("CREATE TEMP TABLE IF NOT EXISTS ngu_canh (khoa TEXT PRIMARY KEY, gia_tri)")
    conn.execute("INSERT OR REPLACE INTO temp.ngu_canh VALUES ('ma_yeu_cau', ?), ('tai_khoan_id', ?)", (ma_yeu_cau, tai_khoan_id))
    ai = "(SELECT gia_tri FROM ngu_canh WHERE khoa='tai_khoan_id')"
    req = "(SELECT gia_tri FROM ngu_canh WHERE khoa='ma_yeu_cau')"
    for bang in BANG_LICH_SU:
        cot = [r[1] for r in conn.execute(f"PRAGMA main.table_info({bang})") if r[1] not in COT_BI_MAT.get(bang, ())]
        if not cot:
            continue
        cot = cot[:60]                           # json_object tối đa 127 đối số (2 cho mỗi cột)
        js = lambda x: "json_object(" + ", ".join(f"'{c}', {x}.\"{c}\"" for c in cot) + ")"
        doi = " OR ".join(f'OLD."{c}" IS NOT NEW."{c}"' for c in cot)
        # Bên trong trigger, bảng đích phải viết không kèm tên schema; lich_su_du_lieu chỉ có ở main.
        conn.executescript(f"""
            CREATE TEMP TRIGGER IF NOT EXISTS ls_{bang}_them AFTER INSERT ON main.{bang} BEGIN
              INSERT INTO lich_su_du_lieu(bang, ban_ghi_id, thao_tac, du_lieu_sau, tai_khoan_id, ma_yeu_cau)
              VALUES ('{bang}', NEW.rowid, 'Them', {js('NEW')}, {ai}, {req}); END;
            CREATE TEMP TRIGGER IF NOT EXISTS ls_{bang}_sua AFTER UPDATE ON main.{bang} WHEN {doi} BEGIN
              INSERT INTO lich_su_du_lieu(bang, ban_ghi_id, thao_tac, du_lieu_truoc, du_lieu_sau, tai_khoan_id, ma_yeu_cau)
              VALUES ('{bang}', NEW.rowid, 'Sua', {js('OLD')}, {js('NEW')}, {ai}, {req}); END;
            CREATE TEMP TRIGGER IF NOT EXISTS ls_{bang}_xoa AFTER DELETE ON main.{bang} BEGIN
              INSERT INTO lich_su_du_lieu(bang, ban_ghi_id, thao_tac, du_lieu_truoc, tai_khoan_id, ma_yeu_cau)
              VALUES ('{bang}', OLD.rowid, 'Xoa', {js('OLD')}, {ai}, {req}); END;""")


def dat_nguoi_thao_tac(conn: sqlite3.Connection, tai_khoan_id) -> None:
    """Ghi tài khoản đang thao tác vào ngữ cảnh kết nối (dùng bởi trigger lịch sử dữ liệu)."""
    try:
        conn.execute("UPDATE temp.ngu_canh SET gia_tri=? WHERE khoa='tai_khoan_id'", (tai_khoan_id,))
    except sqlite3.OperationalError:
        pass                                     # kết nối không bật lịch sử dữ liệu


def close_db(_exc=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def init_db(conn: sqlite3.Connection, with_demo_payments: bool = False, bo_du_lieu: str = "cu", tep_excel=None) -> None:
    """Tạo lại CSDL.

    bo_du_lieu="pse": lược đồ + mọi migration + bộ dữ liệu CNPM-PSE.G202 đọc từ tệp Excel (592 phòng) – dùng cho demo.
    bo_du_lieu="cu":  lược đồ gốc (phiên bản 0) + dữ liệu mẫu gốc rồi chạy migration như CSDL đang dùng thật – dùng cho
                      bộ kiểm thử hồi quy của các phân hệ (giữ nguyên kịch bản 157 ca đã có).
    """
    if bo_du_lieu == "pse":
        from .migrate import migrate
        from .seed_pse import seed_pse
        conn.execute("PRAGMA foreign_keys = OFF")
        for (ten,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall():
            conn.execute(f'DROP TABLE IF EXISTS "{ten}"')
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript(SCHEMA.read_text(encoding="utf-8"))
        migrate(conn)
        conn.execute("DELETE FROM toa_nha")             # migration 1 tạo sẵn tòa mặc định; bộ dữ liệu ghi lại đầy đủ
        seed_pse(conn, tep_excel)
        if with_demo_payments:
            seed_demo_pse(conn)
        return
    from .migrate import migrate
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = OFF")
    for (ten,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall():
        conn.execute(f'DROP TABLE IF EXISTS "{ten}"')
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA.read_text(encoding="utf-8"))
    seed(conn, False)
    migrate(conn)
    seed_v1(conn)
    if with_demo_payments:
        seed_demo(conn)


def seed(conn: sqlite3.Connection, with_demo_payments: bool) -> None:
    """Dữ liệu giả lập dựa trên bộ dữ liệu mẫu tài chính kỳ 10/2026 của nhóm (N6)."""
    khach = [
        ("KT-01", "Nguyễn Văn A", "1998-04-12", "001098000001", "0900000001", "Hà Nội"),
        ("KT-02", "Trần Thị B", "2000-08-23", "001200000002", "0900000002", "Hà Nội"),
        ("KT-03", "Lê Minh C", "1995-01-30", "001095000003", "0900000003", "Hà Nam"),
        ("KT-04", "Phạm Thu D", "1997-11-05", "001197000004", "0900000004", "Nam Định"),
        ("KT-05", "Hoàng Quốc E", "1993-06-18", "001093000005", "0900000005", "Hà Nội"),
        ("KT-06", "Đỗ Lan F", "2001-02-14", "001201000006", "0900000006", "Thái Bình"),
        ("KT-07", "Vũ Hữu G", "1990-09-09", "001090000007", "0900000007", "Hà Nội"),
    ]
    for k in khach:
        conn.execute("INSERT INTO khach_thue(ma_khach, ho_ten, ngay_sinh, so_giay_to, so_dien_thoai, dia_chi)"
                     " VALUES (?,?,?,?,?,?)", k)
    can_ho = [  # mã, số, tòa, tầng, diện tích, giá niêm yết, trạng thái
        ("CH-101", "101", "A", 1, 32, 4_500_000, "DangThue"),
        ("CH-102", "102", "A", 1, 22, 2_400_000, "DangThue"),
        ("CH-201", "201", "A", 2, 28, 3_800_000, "DangThue"),
        ("CH-202", "202", "A", 2, 38, 5_200_000, "DangThue"),
        ("CH-301", "301", "B", 3, 30, 4_000_000, "DangThue"),
        ("CH-302", "302", "B", 3, 27, 3_600_000, "DangThue"),
        ("CH-303", "303", "B", 3, 27, 3_600_000, "Trong"),
    ]
    for c in can_ho:
        conn.execute("INSERT INTO can_ho(ma_can_ho, so_can_ho, toa_nha, tang, dien_tich, gia_niem_yet, trang_thai)"
                     " VALUES (?,?,?,?,?,?,?)", c)
    pw = generate_password_hash(MAT_KHAU_MAU)
    conn.execute("INSERT INTO tai_khoan(ten_dang_nhap, mat_khau_ma_hoa, vai_tro, pham_vi) VALUES ('ql01', ?, 'QuanLy', 'A')", (pw,))
    conn.execute("INSERT INTO tai_khoan(ten_dang_nhap, mat_khau_ma_hoa, vai_tro, pham_vi) VALUES ('ql02', ?, 'QuanLy', 'B')", (pw,))
    for i in range(1, 8):
        conn.execute("INSERT INTO tai_khoan(ten_dang_nhap, mat_khau_ma_hoa, vai_tro, khach_thue_id) VALUES (?, ?, 'KhachThue', ?)",
                     (f"kt0{i}", pw, i))
    hop_dong = [  # mã, căn hộ, khách, bắt đầu, kết thúc, giá thuê, cọc, trạng thái
        ("HD-2026-01", 1, 1, "2026-03-01", "2027-02-28", 4_500_000, 4_500_000, "HieuLuc"),
        ("HD-2026-02", 2, 2, "2026-05-01", "2027-04-30", 2_400_000, 2_400_000, "HieuLuc"),
        ("HD-2026-03", 3, 3, "2026-06-01", "2027-05-31", 3_800_000, 3_800_000, "HieuLuc"),
        ("HD-2026-04", 4, 4, "2026-07-01", "2027-06-30", 5_200_000, 5_200_000, "HieuLuc"),
        ("HD-2026-05", 5, 5, "2026-08-01", "2027-07-31", 4_000_000, 4_000_000, "HieuLuc"),
        ("HD-2026-06", 6, 6, "2026-09-01", "2027-08-31", 3_600_000, 3_600_000, "HieuLuc"),
        ("HD-2025-09", 1, 7, "2025-03-01", "2026-02-28", 4_300_000, 4_300_000, "DaKetThuc"),
    ]
    for h in hop_dong:
        conn.execute("INSERT INTO hop_dong(ma_hop_dong, can_ho_id, khach_thue_id, ngay_lap, ngay_bat_dau, ngay_ket_thuc,"
                     " gia_thue, tien_coc, han_thanh_toan, trang_thai) VALUES (?,?,?,?,?,?,?,?,5,?)",
                     (h[0], h[1], h[2], h[3], h[3], h[4], h[5], h[6], h[7]))
    # Hóa đơn kỳ 10/2026 (Bảng 4 bộ dữ liệu mẫu): (mã, hợp đồng, thuê, kWh, đơn giá điện, m3, đơn giá nước, phí DV)
    hoa_don = [
        ("HDN-202610-101", 1, 4_500_000, 150, 3_800, 8, 25_000, 200_000),
        ("HDN-202610-102", 2, 2_400_000, 100, 3_500, 6, 25_000, 100_000),
        ("HDN-202610-201", 3, 3_800_000, 100, 3_800, 8, 25_000, 120_000),
        ("HDN-202610-202", 4, 5_200_000, 200, 4_000, 10, 25_000, 300_000),
        ("HDN-202610-301", 5, 4_000_000, 133, 3_800, 7, 25_000, 150_000),
    ]
    for ma, hd, thue, kwh, dgd, m3, dgn, dv in hoa_don:
        tong = thue + kwh * dgd + m3 * dgn + dv
        cur = conn.execute("INSERT INTO hoa_don(ma_hoa_don, hop_dong_id, ky, ngay_lap, han_thanh_toan, tong_tien)"
                           " VALUES (?,?,'10/2026','2026-11-01','2026-11-05',?)", (ma, hd, tong))
        hid = cur.lastrowid
        for km, sl, dg in (("TienThue", 1, thue), ("Dien", kwh, dgd), ("Nuoc", m3, dgn), ("DichVuKhac", 1, dv)):
            conn.execute("INSERT INTO chi_tiet_hoa_don(hoa_don_id, khoan_muc, so_luong, don_gia, thanh_tien) VALUES (?,?,?,?,?)",
                         (hid, km, sl, dg, int(sl * dg)))
    # Hóa đơn cũ của hợp đồng đã kết thúc (phục vụ PQ-08), đã thanh toán đủ
    cur = conn.execute("INSERT INTO hoa_don(ma_hoa_don, hop_dong_id, ky, ngay_lap, han_thanh_toan, tong_tien, trang_thai)"
                       " VALUES ('HDN-202602-101', 7, '02/2026', '2026-03-01', '2026-03-05', 4300000, 'DaThanhToan')")
    conn.execute("INSERT INTO chi_tiet_hoa_don(hoa_don_id, khoan_muc, so_luong, don_gia, thanh_tien) VALUES (?, 'TienThue', 1, 4300000, 4300000)",
                 (cur.lastrowid,))
    conn.execute("INSERT INTO thanh_toan(hoa_don_id, ngay_thanh_toan, so_tien, phuong_thuc, nguoi_ghi_nhan, thoi_diem_ghi)"
                 " VALUES (?, '2026-03-03', 4300000, 'ChuyenKhoan', 1, ?)", (cur.lastrowid, now()))


def seed_v1(conn: sqlite3.Connection) -> None:
    """Dữ liệu mẫu bổ sung sau migration 1: căn trống để xem, tòa C, người quản lý nhiều tòa, chỉ số điện nước kỳ 10/2026."""
    conn.execute("INSERT INTO toa_nha(ma, ten, dia_chi) VALUES ('C', 'Tòa C', 'Số 25 Tô Hiệu, Hà Đông, Hà Nội')")
    them = [  # mã, số, tòa, tầng, diện tích, giá, loại, tiện nghi, mô tả
        ("CH-203", "203", "A", 2, 25, 3_200_000, "Studio", "Điều hòa; Nóng lạnh; Giường, tủ; Bếp; Wifi; Máy giặt chung",
         "Studio tầng 2, cửa sổ hướng đông, gần thang máy."),
        ("CH-304", "304", "B", 3, 42, 6_000_000, "1 phòng ngủ", "Điều hòa; Nóng lạnh; Giường, tủ; Bếp; Wifi; Ban công; Máy giặt riêng",
         "Căn 1 phòng ngủ có ban công, phòng khách riêng."),
        ("CH-C01", "C01", "C", 1, 30, 3_900_000, "Studio", "Điều hòa; Nóng lạnh; Giường, tủ; Bếp; Wifi",
         "Studio tầng 1, phù hợp 1–2 người."),
    ]
    for ma, so, toa, tang, dt, gia, loai, tn, mt in them:
        conn.execute("""INSERT INTO can_ho(ma_can_ho, so_can_ho, toa_nha, tang, dien_tich, gia_niem_yet, trang_thai, loai, tien_nghi, mo_ta, anh)
                        VALUES (?,?,?,?,?,?, 'Trong', ?,?,?, ?)""", (ma, so, toa, tang, dt, gia, loai, tn, mt, f"can_ho/{ma.lower().replace('-', '')}.svg"))
    conn.execute("UPDATE can_ho SET mo_ta='Studio tầng 3 tòa B, yên tĩnh, có cửa sổ lớn.' WHERE ma_can_ho='CH-303'")
    pw = generate_password_hash(MAT_KHAU_MAU)
    conn.execute("INSERT INTO tai_khoan(ten_dang_nhap, mat_khau_ma_hoa, vai_tro, pham_vi) VALUES ('ql03', ?, 'QuanLy', 'B,C')", (pw,))
    # Chỉ số công tơ kỳ 10/2026 khớp với số kWh, m³ trên hóa đơn mẫu
    ql = {"A": 1, "B": 2}
    for r in conn.execute("""SELECT h.can_ho_id, c.toa_nha,
                               MAX(CASE WHEN ct.khoan_muc='Dien' THEN ct.so_luong END) AS kwh,
                               MAX(CASE WHEN ct.khoan_muc='Nuoc' THEN ct.so_luong END) AS m3
                             FROM hoa_don hd JOIN hop_dong h ON h.id=hd.hop_dong_id JOIN can_ho c ON c.id=h.can_ho_id
                             JOIN chi_tiet_hoa_don ct ON ct.hoa_don_id=hd.id WHERE hd.ky='10/2026' GROUP BY h.can_ho_id""").fetchall():
        dien_cu, nuoc_cu = 1000 + r["can_ho_id"] * 37, 100 + r["can_ho_id"] * 3
        conn.execute("""INSERT INTO chi_so_dien_nuoc(can_ho_id, ky, dien_cu, dien_moi, nuoc_cu, nuoc_moi, ngay_ghi, nguoi_ghi, ghi_chu)
                        VALUES (?, '10/2026', ?, ?, ?, ?, '2026-10-31', ?, 'Kỳ đầu – chỉ số theo biên bản bàn giao (dữ liệu mẫu)')""",
                     (r["can_ho_id"], dien_cu, dien_cu + int(r["kwh"]), nuoc_cu, nuoc_cu + int(r["m3"]), ql[r["toa_nha"]]))
    for km, ten in (("TienThue", None), ("Dien", "Tiền điện"), ("Nuoc", "Tiền nước"), ("DichVuKhac", "Phí dịch vụ")):
        conn.execute("UPDATE chi_tiet_hoa_don SET mo_ta=? WHERE khoan_muc=? AND mo_ta IS NULL", (ten or "Tiền thuê", km))


def seed_demo(conn: sqlite3.Connection) -> None:
    """Thanh toán, yêu cầu sửa chữa, yêu cầu xem căn minh họa (chỉ dùng cho bản demo `flask init-db`)."""
    from .services import finance
    demo = [("HDN-202610-101", "2026-11-03", 5_470_000, "ChuyenKhoan"), ("HDN-202610-102", "2026-11-02", 1_000_000, "ChuyenKhoan"),
            ("HDN-202610-102", "2026-11-08", 500_000, "TienMat"), ("HDN-202610-201", "2026-11-01", 2_500_000, "ChuyenKhoan"),
            ("HDN-202610-201", "2026-11-05", 1_500_000, "ChuyenKhoan"), ("HDN-202610-201", "2026-11-10", 500_000, "ChuyenKhoan")]
    ql01 = conn.execute("SELECT * FROM tai_khoan WHERE ten_dang_nhap='ql01'").fetchone()
    for ma, ngay, tien, pt in demo:
        hid = conn.execute("SELECT id FROM hoa_don WHERE ma_hoa_don=?", (ma,)).fetchone()[0]
        finance.ghi_nhan_thanh_toan(conn, ql01, hid, tien, ngay, pt)
    ql02 = conn.execute("SELECT * FROM tai_khoan WHERE ten_dang_nhap='ql02'").fetchone()
    hid = conn.execute("SELECT id FROM hoa_don WHERE ma_hoa_don='HDN-202610-301'").fetchone()[0]
    for ngay, tien, pt in (("2026-11-02", 2_000_000, "ChuyenKhoan"), ("2026-11-06", 1_500_000, "ChuyenKhoan"), ("2026-11-12", 1_000_000, "TienMat")):
        finance.ghi_nhan_thanh_toan(conn, ql02, hid, tien, ngay, pt)
    from .services import repair
    kt01 = conn.execute("SELECT * FROM tai_khoan WHERE ten_dang_nhap='kt01'").fetchone()
    kt02 = conn.execute("SELECT * FROM tai_khoan WHERE ten_dang_nhap='kt02'").fetchone()
    y1 = repair.tao_yeu_cau(conn, kt01, 1, "Vòi nước bồn rửa rò rỉ", "Vòi nước bồn rửa nhỏ giọt liên tục cả ngày", "Gap",
                            "Sau 18h các ngày trong tuần", anh=[("minh-hoa-voi-nuoc.jpg", 0)])
    repair.chuyen_trang_thai(conn, ql01, y1["id"], "DaTiepNhan")
    repair.phan_loai(conn, ql01, y1["id"], "Gap", "Thợ quen")
    repair.chuyen_trang_thai(conn, ql01, y1["id"], "DangXuLy")
    repair.chuyen_trang_thai(conn, ql01, y1["id"], "ChoXacNhan", ket_qua="Thay vòi nước mới", chi_phi=150_000, ben_chiu="ChuNha")
    repair.tao_yeu_cau(conn, ql01, 2, "Bóng đèn phòng ngủ hỏng", "Khách gọi điện báo bóng đèn phòng ngủ không sáng", nguon="DienThoai")
    repair.tao_yeu_cau(conn, kt02, 2, "Điều hòa chảy nước", "Điều hòa chảy nước xuống sàn khi bật chế độ lạnh")
    from .services import cho_thue
    cho_thue.tao_yeu_cau_xem(conn, conn.execute("SELECT id FROM can_ho WHERE ma_can_ho='CH-203'").fetchone()[0],
                             "Trần Văn Khách", "0911000111", "2026-12-05T18:30", "Muốn xem buổi tối sau giờ làm")
    cho_thue.tao_yeu_cau_xem(conn, conn.execute("SELECT id FROM can_ho WHERE ma_can_ho='CH-303'").fetchone()[0],
                             "Lê Thị Hẹn", "0911000222", "2026-12-06T09:00", "")


def seed_demo_pse(conn: sqlite3.Connection) -> None:
    """Một yêu cầu sửa chữa minh họa cho khách đang thuê KH01 (chạy lại không tạo thêm)."""
    from .services import repair
    kh01 = conn.execute("SELECT * FROM tai_khoan WHERE ten_dang_nhap='kh01'").fetchone()
    if kh01 is None or conn.execute("SELECT 1 FROM yeu_cau_sua_chua WHERE khach_thue_id=?", (kh01["khach_thue_id"],)).fetchone():
        return
    can = conn.execute("SELECT can_ho_id FROM hop_dong WHERE khach_thue_id=? AND trang_thai='HieuLuc'", (kh01["khach_thue_id"],)).fetchone()
    if can:
        repair.tao_yeu_cau(conn, kh01, can[0], "Vòi nước bồn rửa rò rỉ", "Vòi nước bồn rửa nhỏ giọt liên tục cả ngày", "Gap",
                           "Sau 18h các ngày trong tuần")
