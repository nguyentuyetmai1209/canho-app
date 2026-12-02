"""Kiểm tra quyền theo vai trò và phạm vi dữ liệu (UC-PQ-01, FR-PQ-01, QT-07)."""
import sqlite3

from . import KhongCoQuyen

QUAN_LY = "QuanLy"
KHACH_THUE = "KhachThue"


def la_quan_ly(tk) -> bool:
    return tk is not None and tk["vai_tro"] == QUAN_LY


def la_khach(tk) -> bool:
    return tk is not None and tk["vai_tro"] == KHACH_THUE


def yeu_cau_quan_ly(tk) -> None:
    if not la_quan_ly(tk):
        raise KhongCoQuyen("Chức năng chỉ dành cho người quản lý")


def kiem_tra_can_ho(conn: sqlite3.Connection, tk, can_ho_id: int, can_hop_dong_hieu_luc: bool = False):
    """Người quản lý: căn hộ phải thuộc tòa nhà được cấp. Khách thuê: căn hộ phải gắn với hợp đồng của chính khách."""
    ch = conn.execute("SELECT * FROM can_ho WHERE id=?", (can_ho_id,)).fetchone()
    if ch is None:
        raise KhongCoQuyen("Không tìm thấy căn hộ")
    if la_quan_ly(tk):
        if ch["toa_nha"] != tk["pham_vi"]:
            raise KhongCoQuyen("Căn hộ ngoài phạm vi quản lý")
        return ch
    sql = "SELECT 1 FROM hop_dong WHERE can_ho_id=? AND khach_thue_id=?"
    if can_hop_dong_hieu_luc:
        sql += " AND trang_thai='HieuLuc'"
    if conn.execute(sql, (can_ho_id, tk["khach_thue_id"])).fetchone() is None:
        raise KhongCoQuyen("Căn hộ không thuộc hợp đồng của tài khoản" +
                           (" hoặc hợp đồng đã kết thúc" if can_hop_dong_hieu_luc else ""))
    return ch


def kiem_tra_khach_thue(conn: sqlite3.Connection, tk, khach_thue_id: int):
    """Người quản lý chỉ xem/sửa khách thuê thuộc tòa nhà được cấp hoặc khách mới chưa có hợp đồng."""
    yeu_cau_quan_ly(tk)
    kt = conn.execute("SELECT * FROM khach_thue WHERE id=?", (khach_thue_id,)).fetchone()
    if kt is None:
        raise KhongCoQuyen("Không tìm thấy hồ sơ khách thuê")
    tong_hd = conn.execute("SELECT COUNT(*) FROM hop_dong WHERE khach_thue_id=?", (khach_thue_id,)).fetchone()[0]
    if tong_hd > 0:
        co_trong_pv = conn.execute("""SELECT 1 FROM hop_dong h
                                      JOIN can_ho c ON c.id = h.can_ho_id
                                      WHERE h.khach_thue_id=? AND c.toa_nha=?""",
                                   (khach_thue_id, tk["pham_vi"])).fetchone()
        if co_trong_pv is None:
            raise KhongCoQuyen("Hồ sơ khách thuê ngoài phạm vi quản lý")
    return kt


def kiem_tra_hop_dong(conn: sqlite3.Connection, tk, hop_dong_id: int):
    """Trả về hợp đồng nếu tài khoản có quyền xem (người quản lý đúng tòa nhà; khách thuê đúng chủ hợp đồng)."""
    hd = conn.execute("""SELECT h.*, c.ma_can_ho, c.so_can_ho, c.toa_nha, c.tang, c.dien_tich, c.trang_thai AS trang_thai_can_ho,
                                k.ma_khach, k.ho_ten, k.so_dien_thoai, k.email
                         FROM hop_dong h
                         JOIN can_ho c ON c.id = h.can_ho_id
                         JOIN khach_thue k ON k.id = h.khach_thue_id
                         WHERE h.id=?""", (hop_dong_id,)).fetchone()
    if hd is None:
        raise KhongCoQuyen("Không tìm thấy hợp đồng")
    if la_quan_ly(tk) and hd["toa_nha"] == tk["pham_vi"]:
        return hd
    if la_khach(tk) and hd["khach_thue_id"] == tk["khach_thue_id"]:
        return hd
    raise KhongCoQuyen("Không có quyền truy cập hợp đồng này")


def kiem_tra_hoa_don(conn: sqlite3.Connection, tk, hoa_don_id: int):
    """Trả về hóa đơn nếu tài khoản có quyền xem; khách thuê xem được cả hợp đồng đã kết thúc (chỉ đọc)."""
    hd = conn.execute("""SELECT hd.*, h.khach_thue_id, h.can_ho_id, c.toa_nha
                         FROM hoa_don hd JOIN hop_dong h ON h.id = hd.hop_dong_id
                         JOIN can_ho c ON c.id = h.can_ho_id WHERE hd.id=?""", (hoa_don_id,)).fetchone()
    if hd is None:
        raise KhongCoQuyen("Không tìm thấy hóa đơn")
    if la_quan_ly(tk) and hd["toa_nha"] == tk["pham_vi"]:
        return hd
    if la_khach(tk) and hd["khach_thue_id"] == tk["khach_thue_id"]:
        return hd
    raise KhongCoQuyen("Không có quyền truy cập hóa đơn này")
