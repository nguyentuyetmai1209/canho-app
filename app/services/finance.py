"""Hóa đơn, thanh toán nhiều lần, công nợ và báo cáo (FR-TT-01..03, FR-HDA-02, FR-BC-01, QT-04, QT-05, QT-08)."""
import sqlite3
import re
from datetime import date

from . import LoiNghiepVu
from .phan_quyen import kiem_tra_hoa_don, la_quan_ly, yeu_cau_quan_ly
from ..db import now

PHUONG_THUC = {"TienMat": "Tiền mặt", "ChuyenKhoan": "Chuyển khoản"}
TRANG_THAI_HD = {"ChuaThanhToan": "Chưa thanh toán", "MotPhan": "Thanh toán một phần", "DaThanhToan": "Đã thanh toán đủ"}


def tong_hop(conn: sqlite3.Connection, hoa_don_id: int) -> dict:
    """Phải thu P, thực thu T, công nợ C = P − T của một hóa đơn."""
    p = conn.execute("SELECT tong_tien FROM hoa_don WHERE id=?", (hoa_don_id,)).fetchone()[0]
    t = conn.execute("SELECT COALESCE(SUM(so_tien),0) FROM thanh_toan WHERE hoa_don_id=?", (hoa_don_id,)).fetchone()[0]
    return {"phai_thu": p, "thuc_thu": t, "cong_no": p - t}


def trang_thai_theo_so_tien(p: int, t: int) -> str:
    if t == 0:
        return "ChuaThanhToan"
    return "DaThanhToan" if t >= p else "MotPhan"


def _so_nguyen_duong(gia_tri, ten: str) -> int:
    try:
        so = int(str(gia_tri).replace(".", "").replace(",", "").strip())
    except (TypeError, ValueError):
        raise LoiNghiepVu(f"{ten} phải là số nguyên (đồng)", "DL")
    if so <= 0:
        raise LoiNghiepVu(f"{ten} phải lớn hơn 0", "TT-01")
    return so


def ghi_nhan_thanh_toan(conn: sqlite3.Connection, tk, hoa_don_id: int, so_tien, ngay: str, phuong_thuc: str,
                        ghi_chu: str = "", ma_yeu_cau: str | None = None) -> dict:
    """UC-TT-01: ghi nhận một lần thanh toán; giao dịch nguyên tử để tránh ghi trùng khi gửi đồng thời (LT-12)."""
    yeu_cau_quan_ly(tk)                                   # PQ-03: khách thuê không được ghi nhận
    kiem_tra_hoa_don(conn, tk, hoa_don_id)                # PQ-07: ngoài phạm vi bị từ chối
    if not ngay:
        raise LoiNghiepVu("Thiếu ngày thanh toán", "DL")
    try:
        date.fromisoformat(ngay)
    except ValueError:
        raise LoiNghiepVu("Ngày thanh toán không hợp lệ", "DL")
    if phuong_thuc not in PHUONG_THUC:
        raise LoiNghiepVu("Hình thức thanh toán không hợp lệ", "DL")
    so = _so_nguyen_duong(so_tien, "Số tiền thanh toán")
    # QD09_PATCH_V1: token do form tạo, chỉ có hiệu lực sau MIG-001.
    if ma_yeu_cau is not None and not re.fullmatch(r"[A-Za-z0-9_-]{16,128}", ma_yeu_cau):
        raise LoiNghiepVu("Mã yêu cầu thanh toán không hợp lệ", "QD-09")
    if ma_yeu_cau is not None and conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='khoa_ghi_nhan_thanh_toan'"
    ).fetchone() is None:
        raise LoiNghiepVu("CSDL chưa áp dụng MIG-001 để chống ghi nhận trùng", "QD-09")
    conn.execute("BEGIN IMMEDIATE")
    try:
        if ma_yeu_cau is not None:
            cu = conn.execute("""SELECT t.hoa_don_id, t.ngay_thanh_toan, t.so_tien,
                         t.phuong_thuc, COALESCE(t.ghi_chu,'') AS ghi_chu, t.nguoi_ghi_nhan
                         FROM khoa_ghi_nhan_thanh_toan k
                         JOIN thanh_toan t ON t.id=k.thanh_toan_id
                         WHERE k.ma_yeu_cau=?""", (ma_yeu_cau,)).fetchone()
            if cu is not None:
                if (cu["hoa_don_id"] != hoa_don_id or cu["ngay_thanh_toan"] != ngay
                    or cu["so_tien"] != so or cu["phuong_thuc"] != phuong_thuc
                    or cu["ghi_chu"] != (ghi_chu or "") or cu["nguoi_ghi_nhan"] != tk["id"]):
                    raise LoiNghiepVu("Mã yêu cầu đã sử dụng cho giao dịch khác", "QD-09")
                th = tong_hop(conn, hoa_don_id)
                conn.execute("COMMIT")
                return th  # QD09_PATCH_V1: gửi lại cùng yêu cầu không ghi thêm tiền
        th = tong_hop(conn, hoa_don_id)
        if th["cong_no"] <= 0:
            raise LoiNghiepVu("Hóa đơn đã thanh toán đủ, không ghi nhận thêm", "LT-06")
        if so > th["cong_no"]:
            raise LoiNghiepVu(f"Số tiền vượt số còn phải trả ({th['cong_no']:,} đồng)".replace(",", "."), "QT-08")
        cur = conn.execute("""INSERT INTO thanh_toan(hoa_don_id, ngay_thanh_toan, so_tien, phuong_thuc, ghi_chu, nguoi_ghi_nhan, thoi_diem_ghi)
                        VALUES (?,?,?,?,?,?,?)""", (hoa_don_id, ngay, so, phuong_thuc, ghi_chu or None, tk["id"], now()))
        if ma_yeu_cau is not None:
            conn.execute("""INSERT INTO khoa_ghi_nhan_thanh_toan
                         (ma_yeu_cau, thanh_toan_id, hoa_don_id, nguoi_ghi)
                         VALUES (?,?,?,?)""", (ma_yeu_cau, cur.lastrowid, hoa_don_id, tk["id"]))
        th = tong_hop(conn, hoa_don_id)
        conn.execute("UPDATE hoa_don SET trang_thai=? WHERE id=?", (trang_thai_theo_so_tien(th["phai_thu"], th["thuc_thu"]), hoa_don_id))
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return th


def danh_sach_hoa_don(conn: sqlite3.Connection, tk) -> list:
    sql = """SELECT hd.*, c.ma_can_ho, k.ho_ten, h.ma_hop_dong, h.trang_thai AS trang_thai_hop_dong,
                    COALESCE((SELECT SUM(so_tien) FROM thanh_toan t WHERE t.hoa_don_id = hd.id), 0) AS thuc_thu
             FROM hoa_don hd JOIN hop_dong h ON h.id = hd.hop_dong_id
             JOIN can_ho c ON c.id = h.can_ho_id JOIN khach_thue k ON k.id = h.khach_thue_id"""
    if la_quan_ly(tk):
        rows = conn.execute(sql + " WHERE c.toa_nha=? ORDER BY hd.ky DESC, c.ma_can_ho", (tk["pham_vi"],)).fetchall()
    else:
        rows = conn.execute(sql + " WHERE h.khach_thue_id=? ORDER BY hd.ngay_lap DESC", (tk["khach_thue_id"],)).fetchall()
    return [dict(r, cong_no=r["tong_tien"] - r["thuc_thu"]) for r in rows]


def chi_tiet_hoa_don(conn: sqlite3.Connection, tk, hoa_don_id: int) -> dict:
    """FR-HDA-02, FR-TT-03: chi tiết, lịch sử thanh toán và công nợ – cùng một nguồn dữ liệu cho mọi vai trò (NFR-DL-01)."""
    hd = kiem_tra_hoa_don(conn, tk, hoa_don_id)
    thong_tin = conn.execute("""SELECT hd.*, c.ma_can_ho, c.toa_nha, k.ho_ten, h.ma_hop_dong FROM hoa_don hd
                                JOIN hop_dong h ON h.id=hd.hop_dong_id JOIN can_ho c ON c.id=h.can_ho_id
                                JOIN khach_thue k ON k.id=h.khach_thue_id WHERE hd.id=?""", (hd["id"],)).fetchone()
    return {
        "hoa_don": dict(thong_tin),
        "chi_tiet": [dict(r) for r in conn.execute("SELECT * FROM chi_tiet_hoa_don WHERE hoa_don_id=? ORDER BY id", (hd["id"],))],
        "thanh_toan": [dict(r) for r in conn.execute("SELECT * FROM thanh_toan WHERE hoa_don_id=? ORDER BY ngay_thanh_toan, id", (hd["id"],))],
        **tong_hop(conn, hd["id"]),
    }


def bao_cao_ky(conn: sqlite3.Connection, tk, ky: str) -> dict:
    """FR-BC-01: tổng hợp riêng phải thu – thực thu – công nợ theo kỳ hóa đơn trong phạm vi quản lý."""
    yeu_cau_quan_ly(tk)
    dong = [r for r in danh_sach_hoa_don(conn, tk) if r["ky"] == ky]
    phai_thu = sum(r["tong_tien"] for r in dong)
    thuc_thu = sum(r["thuc_thu"] for r in dong)
    return {"ky": ky, "dong": dong, "phai_thu": phai_thu, "thuc_thu": thuc_thu, "cong_no": phai_thu - thuc_thu}
