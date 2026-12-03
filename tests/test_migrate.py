"""Migration giữ nguyên dữ liệu của CSDL phiên bản 0 đang dùng (TC-MG-xx)."""
import sqlite3

import pytest

from app import db
from app.migrate import MIGRATIONS, migrate, phien_ban


def csdl_v0(path):
    """Dựng CSDL đúng như bản chạy thử cũ: schema.sql + dữ liệu mẫu + vài giao dịch phát sinh."""
    conn = sqlite3.connect(path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(db.SCHEMA.read_text(encoding="utf-8"))
    db.seed(conn, False)
    conn.execute("INSERT INTO thanh_toan(hoa_don_id, ngay_thanh_toan, so_tien, phuong_thuc, nguoi_ghi_nhan, thoi_diem_ghi)"
                 " VALUES (1, '2026-11-03', 1000000, 'TienMat', 1, '2026-11-03T08:00:00')")
    conn.execute("INSERT INTO yeu_cau_sua_chua(ma_yeu_cau, can_ho_id, khach_thue_id, tieu_de, noi_dung, nguon_tiep_nhan, nguoi_tao, ngay_gui)"
                 " VALUES ('YC-202611-0001', 1, 1, 'Đèn hỏng', 'Đèn phòng ngủ không sáng', 'Web', 3, '2026-11-04T09:00:00')")
    return conn


def chup(conn):
    bang = ["khach_thue", "can_ho", "tai_khoan", "hop_dong", "hoa_don", "chi_tiet_hoa_don", "thanh_toan", "yeu_cau_sua_chua"]
    kq = {}
    for b in bang:
        cot = [r[1] for r in conn.execute(f"PRAGMA table_info({b})")]
        kq[b] = (cot, [tuple(r) for r in conn.execute(f"SELECT * FROM {b} ORDER BY id")])
    return kq


def test_TC_MG_01_giu_nguyen_du_lieu(tmp_path):
    conn = csdl_v0(tmp_path / "cu.sqlite3")
    truoc = chup(conn)
    assert phien_ban(conn) == 0
    assert migrate(conn) == [n for n, _ in MIGRATIONS]
    sau = chup(conn)
    for bang, (cot_cu, dong_cu) in truoc.items():
        cot_moi, dong_moi = sau[bang]
        assert set(cot_cu) <= set(cot_moi), bang
        vi_tri = [cot_moi.index(c) for c in cot_cu]
        assert [tuple(d[i] for i in vi_tri) for d in dong_moi] == dong_cu, bang
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_TC_MG_02_dien_du_lieu_mac_dinh_va_chay_lai_an_toan(tmp_path):
    conn = csdl_v0(tmp_path / "cu.sqlite3")
    migrate(conn)
    assert migrate(conn) == []                                           # chạy lại không làm gì
    hd = conn.execute("SELECT * FROM hop_dong WHERE ma_hop_dong='HD-2026-01'").fetchone()
    assert hd["ben_b_so_giay_to"] == "001098000001" and hd["ngay_ky"] == hd["ngay_lap"] and hd["ben_a_ten"]
    assert conn.execute("SELECT COUNT(*) FROM phi_hop_dong WHERE hop_dong_id=?", (hd["id"],)).fetchone()[0] == 3
    assert conn.execute("SELECT don_gia FROM phi_hop_dong WHERE hop_dong_id=? AND loai='Dien'", (hd["id"],)).fetchone()[0] == 3800
    assert {r[0] for r in conn.execute("SELECT ma FROM toa_nha")} == {"A", "B"}
    assert conn.execute("SELECT COUNT(*) FROM tai_khoan WHERE phai_doi_mat_khau=1").fetchone()[0] == 0
    # ràng buộc mới có hiệu lực
    conn.execute("UPDATE can_ho SET trang_thai='DangGiu' WHERE id=7")


def test_TC_MG_03_lenh_cli(tmp_path):
    from app import create_app
    duong_dan = tmp_path / "cli.sqlite3"
    csdl_v0(duong_dan).close()
    app = create_app({"TESTING": True, "DATABASE": str(duong_dan), "UPLOAD_FOLDER": str(tmp_path / "u")})
    kq = app.test_cli_runner().invoke(args=["migrate"])
    assert f"phiên bản hiện tại: {MIGRATIONS[-1][0]}" in kq.output
    kq = app.test_cli_runner().invoke(args=["migrate"])
    assert "không có" in kq.output


def test_TC_MG_04_nang_cap_tu_phien_ban_1_giu_chi_so(tmp_path):
    """CSDL đang ở phiên bản 1 (bản thuê căn trước khi tích hợp nhánh tài chính) lên phiên bản 2 không mất chỉ số."""
    import app.migrate as M
    conn = csdl_v0(tmp_path / "v1.sqlite3")
    goc = M.MIGRATIONS
    try:
        M.MIGRATIONS = goc[:1]
        assert migrate(conn) == [1]
    finally:
        M.MIGRATIONS = goc
    conn.execute("""INSERT INTO chi_so_dien_nuoc(can_ho_id, ky, ky_so, dien_cu, dien_moi, nuoc_cu, nuoc_moi, ngay_ghi, nguoi_ghi)
                    VALUES (1, '10/2026', 202610, 1000, 1120, 50, 54, '2026-10-31', 1)""")
    truoc = chup(conn)
    assert migrate(conn) == [2, 3, 4, 5, 6, 7, 8]
    r = conn.execute("SELECT * FROM chi_so_dien_nuoc").fetchone()
    assert (r["ky_so"], r["dien_moi"], r["nuoc_moi"], r["ghi_chu"]) == (202610, 1120, 54, None)
    sau = chup(conn)
    for bang, (cot, dong) in truoc.items():                           # các cột cũ giữ nguyên giá trị (migration 3 chỉ thêm cột)
        cot_moi = sau[bang][0]
        assert [tuple(r[cot_moi.index(c)] for c in cot) for r in sau[bang][1]] == dong, bang
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    with pytest.raises(sqlite3.IntegrityError):                       # ràng buộc mới: số mới ≥ số cũ
        conn.execute("UPDATE chi_so_dien_nuoc SET dien_moi=1 WHERE id=?", (r["id"],))
