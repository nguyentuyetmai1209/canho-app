"""Quản trị hệ thống (Admin): tài khoản nội bộ, khóa/mở, đặt lại mật khẩu.

Ràng buộc nghiệp vụ:
- Chỉ tài khoản chức vụ Quản trị được dùng.
- Ba quản lý tòa QL01–QL03 cố định theo bộ dữ liệu; quản trị chỉ tạo thêm tài khoản Nhân viên, phạm vi là tòa có thật.
- Không tự khóa / đặt lại mật khẩu cho chính mình, không thao tác trên tài khoản quản trị khác.
- Mật khẩu tạm chỉ hiển thị một lần; người dùng phải đổi khi đăng nhập lần đầu.
"""
import re
import secrets
import sqlite3

from werkzeug.security import generate_password_hash

from . import LoiNghiepVu, LoiNhapLieu
from .phan_quyen import NHAN_VIEN, QUAN_TRI, yeu_cau_quan_tri

_KY_TU = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def mat_khau_tam() -> str:
    return "".join(secrets.choice(_KY_TU) for _ in range(4)) + "-" + "".join(secrets.choice(_KY_TU) for _ in range(4))


def danh_sach(conn: sqlite3.Connection, tk) -> dict:
    yeu_cau_quan_tri(tk)
    noi_bo = [dict(r) for r in conn.execute("""
        SELECT t.*, (SELECT MAX(thoi_diem) FROM nhat_ky_thao_tac n WHERE n.tai_khoan_id=t.id AND n.hanh_dong='Đăng nhập'
                     AND n.ket_qua='ThanhCong') AS lan_cuoi
        FROM tai_khoan t WHERE t.vai_tro='QuanLy'
        ORDER BY CASE t.chuc_vu WHEN 'QuanTri' THEN 0 WHEN 'QuanLyToa' THEN 1 ELSE 2 END, t.ten_dang_nhap""")]
    khach = [dict(r) for r in conn.execute("""
        SELECT t.*, k.ma_khach, k.ho_ten AS ten_khach, k.trang_thai AS tt_khach FROM tai_khoan t
        JOIN khach_thue k ON k.id=t.khach_thue_id WHERE t.vai_tro='KhachThue' ORDER BY t.ten_dang_nhap""")]
    toa = [r[0] for r in conn.execute("SELECT ma FROM toa_nha ORDER BY ma")]
    return {"noi_bo": noi_bo, "khach": khach, "toa": toa}


def tao_nhan_vien(conn, tk, f: dict) -> tuple:
    yeu_cau_quan_tri(tk)
    ten = (f.get("ten_dang_nhap") or "").strip().lower()
    ho_ten = (f.get("ho_ten") or "").strip()
    email = (f.get("email") or "").strip()
    pham_vi = sorted({t.strip() for t in f.get("pham_vi", []) if t.strip()})
    loi = {}
    if not re.fullmatch(r"[a-z][a-z0-9_.]{2,29}", ten):
        loi["ten_dang_nhap"] = "3–30 ký tự, bắt đầu bằng chữ, chỉ gồm a-z, 0-9, dấu chấm, gạch dưới"
    elif conn.execute("SELECT 1 FROM tai_khoan WHERE ten_dang_nhap=?", (ten,)).fetchone():
        loi["ten_dang_nhap"] = "Tên đăng nhập đã tồn tại"
    if not ho_ten:
        loi["ho_ten"] = "Nhập họ tên"
    if email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        loi["email"] = "Email không hợp lệ"
    toa_co = {r[0] for r in conn.execute("SELECT ma FROM toa_nha")}
    if not pham_vi:
        loi["pham_vi"] = "Chọn ít nhất một tòa"
    elif not set(pham_vi) <= toa_co:
        loi["pham_vi"] = "Tòa không tồn tại"
    if loi:
        raise LoiNhapLieu(loi)
    mk = mat_khau_tam()
    so = conn.execute("SELECT COUNT(*) FROM tai_khoan WHERE chuc_vu='NhanVien'").fetchone()[0] + 1
    conn.execute("""INSERT INTO tai_khoan(ten_dang_nhap, mat_khau_ma_hoa, vai_tro, pham_vi, ho_ten, email, ma_nhan_vien,
                    chuc_vu, phai_doi_mat_khau) VALUES (?,?, 'QuanLy', ?,?,?,?, ?, 1)""",
                 (ten, generate_password_hash(mk), ",".join(pham_vi), ho_ten, email or None, f"NV{so:02d}", NHAN_VIEN))
    return ten, mk


def _tai_khoan_dich(conn, tk, tk_id: int):
    yeu_cau_quan_tri(tk)
    dich = conn.execute("SELECT * FROM tai_khoan WHERE id=?", (tk_id,)).fetchone()
    if dich is None:
        raise LoiNghiepVu("Không tìm thấy tài khoản")
    if dich["id"] == tk["id"]:
        raise LoiNghiepVu("Không thao tác trên chính tài khoản đang đăng nhập")
    if dich["chuc_vu"] == QUAN_TRI:
        raise LoiNghiepVu("Không thao tác trên tài khoản quản trị khác")
    return dich


def khoa_mo(conn, tk, tk_id: int) -> int:
    dich = _tai_khoan_dich(conn, tk, tk_id)
    moi = 0 if dich["trang_thai"] else 1
    conn.execute("UPDATE tai_khoan SET trang_thai=? WHERE id=?", (moi, tk_id))
    return moi


def dat_lai_mat_khau(conn, tk, tk_id: int) -> tuple:
    dich = _tai_khoan_dich(conn, tk, tk_id)
    mk = mat_khau_tam()
    conn.execute("UPDATE tai_khoan SET mat_khau_ma_hoa=?, phai_doi_mat_khau=1 WHERE id=?", (generate_password_hash(mk), tk_id))
    return dich["ten_dang_nhap"], mk
