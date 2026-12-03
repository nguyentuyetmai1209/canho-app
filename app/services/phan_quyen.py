"""Kiểm tra quyền theo vai trò và phạm vi dữ liệu (UC-PQ-01, FR-PQ-01, QT-07)."""
import sqlite3

from . import KhongCoQuyen

QUAN_LY = "QuanLy"
KHACH_THUE = "KhachThue"

# Tài khoản nội bộ (vai_tro = QuanLy) chia ba chức vụ – RBAC:
#   QuanTri   (Admin)            : mọi tòa; thêm quản trị tài khoản và xem nhật ký thao tác.
#   QuanLyToa (Property Manager) : tòa được cấp; toàn bộ nghiệp vụ thuê – hợp đồng – tài chính – sửa chữa.
#   NhanVien  (Staff)            : tòa được cấp; chỉ điện nước, hóa đơn, thanh toán, sửa chữa, thông báo.
QUAN_TRI, QUAN_LY_TOA, NHAN_VIEN = "QuanTri", "QuanLyToa", "NhanVien"
CHUC_VU = {QUAN_TRI: "Quản trị hệ thống", QUAN_LY_TOA: "Quản lý tòa", NHAN_VIEN: "Nhân viên"}


def la_quan_ly(tk) -> bool:
    return tk is not None and tk["vai_tro"] == QUAN_LY


def la_khach(tk) -> bool:
    return tk is not None and tk["vai_tro"] == KHACH_THUE


def chuc_vu(tk) -> str | None:
    if not la_quan_ly(tk):
        return None
    try:
        return tk["chuc_vu"] or QUAN_LY_TOA
    except (IndexError, KeyError):                 # CSDL cũ chưa có cột chức vụ
        return QUAN_LY_TOA


def la_quan_tri(tk) -> bool:
    return chuc_vu(tk) == QUAN_TRI


def la_nhan_vien(tk) -> bool:
    return chuc_vu(tk) == NHAN_VIEN


def yeu_cau_quan_tri(tk) -> None:
    if not la_quan_tri(tk):
        raise KhongCoQuyen("Chức năng chỉ dành cho quản trị hệ thống")


def ds_toa(tk) -> list:
    """Danh sách tòa nhà người quản lý được cấp (pham_vi dạng 'A' hoặc 'B,C')."""
    return [t.strip() for t in (tk["pham_vi"] or "").split(",") if t.strip()] if la_quan_ly(tk) else []


def trong_pham_vi(tk, toa_nha: str) -> bool:
    return toa_nha in ds_toa(tk)


def sql_toa(tk, cot: str = "c.toa_nha", toa: str = "") -> tuple:
    """Mệnh đề SQL giới hạn theo phạm vi; `toa` (nếu có) lọc thêm một tòa trong phạm vi."""
    ds = ds_toa(tk)
    if toa:
        ds = [t for t in ds if t == toa]
    if not ds:
        return "0", []
    return f"{cot} IN ({','.join('?' * len(ds))})", ds


def yeu_cau_quan_ly(tk) -> None:
    if not la_quan_ly(tk):
        raise KhongCoQuyen("Chức năng chỉ dành cho người quản lý")


def kiem_tra_can_ho(conn: sqlite3.Connection, tk, can_ho_id: int, can_hop_dong_hieu_luc: bool = False) -> None:
    """Người quản lý: căn hộ phải thuộc tòa nhà được cấp. Khách thuê: căn hộ phải gắn với hợp đồng của chính khách."""
    ch = conn.execute("SELECT * FROM can_ho WHERE id=?", (can_ho_id,)).fetchone()
    if ch is None:
        raise KhongCoQuyen("Không tìm thấy căn hộ")
    if la_quan_ly(tk):
        if not trong_pham_vi(tk, ch["toa_nha"]):
            raise KhongCoQuyen("Căn hộ ngoài phạm vi quản lý")
        return
    if not la_khach(tk):
        raise KhongCoQuyen("Vai trò không hợp lệ")
    sql = "SELECT 1 FROM hop_dong WHERE can_ho_id=? AND khach_thue_id=?"
    if can_hop_dong_hieu_luc:
        sql += " AND trang_thai='HieuLuc'"
    if conn.execute(sql, (can_ho_id, tk["khach_thue_id"])).fetchone() is None:
        raise KhongCoQuyen("Căn hộ không thuộc hợp đồng của tài khoản" +
                           (" hoặc hợp đồng đã kết thúc" if can_hop_dong_hieu_luc else ""))


def kiem_tra_hoa_don(conn: sqlite3.Connection, tk, hoa_don_id: int):
    """Trả về hóa đơn nếu tài khoản có quyền xem; khách thuê xem được cả hợp đồng đã kết thúc (chỉ đọc)."""
    hd = conn.execute("""SELECT hd.*, h.khach_thue_id, h.can_ho_id, c.toa_nha
                         FROM hoa_don hd JOIN hop_dong h ON h.id = hd.hop_dong_id
                         JOIN can_ho c ON c.id = h.can_ho_id WHERE hd.id=?""", (hoa_don_id,)).fetchone()
    if hd is None:
        raise KhongCoQuyen("Không tìm thấy hóa đơn")
    if la_quan_ly(tk) and trong_pham_vi(tk, hd["toa_nha"]):
        return hd
    if la_khach(tk) and hd["khach_thue_id"] == tk["khach_thue_id"] and hd["trang_thai_phat_hanh"] == "DaPhatHanh":
        return hd                                   # hóa đơn nháp chỉ người quản lý thấy
    raise KhongCoQuyen("Không có quyền truy cập hóa đơn này")
