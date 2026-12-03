"""Thông báo gửi khách: luôn lưu trong ứng dụng, và gửi email khi đã cấu hình SMTP (xem services/email_gui.py).

Mỗi thông báo ghi kênh và trạng thái gửi. Lúc tạo, trạng thái là `LuuTrongUngDung`: khách xem qua trang tra cứu
(khách chưa thuê) hoặc cổng khách đang thuê; người quản lý xem ở màn hình “Thông báo đã tạo”. Nếu người nhận có email,
mã thông báo được xếp vào hàng chờ của request; sau khi giao dịch COMMIT, app gửi thư và ghi kết quả thật
(`DaGuiEmail` hoặc `GuiEmailLoi`). Hệ thống không bao giờ ghi “đã gửi email” khi chưa gửi được.
"""
import sqlite3
from urllib.parse import quote_plus

from flask import g, has_request_context

from .phan_quyen import sql_toa, yeu_cau_quan_ly
from ..db import now

KENH = {"UngDung": "Trong ứng dụng", "Email": "Email"}
TRANG_THAI_GUI = {"LuuTrongUngDung": "Đã lưu trong ứng dụng (chưa gửi email)", "DaGuiEmail": "Đã gửi email",
                  "GuiEmailLoi": "Gửi email lỗi"}
LOAI = {"LichXem": "Lịch xem phòng", "HoSo": "Hồ sơ thuê", "HopDong": "Hợp đồng", "HoaDon": "Hóa đơn", "ThanhToan": "Thanh toán"}


def link_maps(dia_chi: str) -> str:
    """Link Google Maps theo mẫu https://www.google.com/maps/search/?api=1&query=<địa chỉ đã URL-encode>."""
    return "https://www.google.com/maps/search/?api=1&query=" + quote_plus(dia_chi or "")


def gio_hen(gia_tri: str) -> str:
    """'2026-11-26T10:00' → '2026-11-26 10:00' (định dạng của bộ dữ liệu)."""
    return (gia_tri or "")[:16].replace("T", " ")


def tin_lich_xem(ma_phong: str, thoi_gian: str, dia_chi: str) -> str:
    return (f"Lịch xem phòng {ma_phong} lúc {gio_hen(thoi_gian)}. Điểm hẹn tại {dia_chi}. "
            f"Google Maps {link_maps(dia_chi)}")


def tao(conn: sqlite3.Connection, *, loai: str, nguoi_nhan: str, tieu_de: str, noi_dung: str, dia_chi_nhan: str | None = None,
        lien_ket: str | None = None, yeu_cau_thue_id=None, khach_thue_id=None, hoa_don_id=None, nguoi_tao=None,
        thoi_diem: str | None = None) -> int:
    cur = conn.execute("""INSERT INTO thong_bao(loai, yeu_cau_thue_id, khach_thue_id, hoa_don_id, nguoi_nhan, dia_chi_nhan, tieu_de,
                          noi_dung, lien_ket, kenh, trang_thai_gui, nguoi_tao, thoi_diem)
                          VALUES (?,?,?,?,?,?,?,?,?, 'UngDung', 'LuuTrongUngDung', ?, ?)""",
                       (loai, yeu_cau_thue_id, khach_thue_id, hoa_don_id, nguoi_nhan, dia_chi_nhan, tieu_de, noi_dung, lien_ket,
                        nguoi_tao, thoi_diem or now()))
    if has_request_context() and dia_chi_nhan and "@" in dia_chi_nhan:
        g.setdefault("email_cho_gui", []).append(cur.lastrowid)   # gửi sau khi request xong (giao dịch đã COMMIT)
    return cur.lastrowid


def lay_cua_quan_ly(conn, tk, tb_id: int) -> dict | None:
    """Một thông báo thuộc phạm vi tòa của người quản lý (None nếu không có / ngoài phạm vi)."""
    return next((t for t in cua_quan_ly(conn, tk, tb_id=tb_id)), None)


def cua_yeu_cau(conn, yc_id: int) -> list:
    return [dict(r) for r in conn.execute("SELECT * FROM thong_bao WHERE yeu_cau_thue_id=? ORDER BY id DESC", (yc_id,))]


def cua_khach(conn, khach_thue_id: int) -> list:
    return [dict(r) for r in conn.execute("SELECT * FROM thong_bao WHERE khach_thue_id=? ORDER BY id DESC", (khach_thue_id,))]


def cua_quan_ly(conn, tk, loai: str = "", tb_id: int | None = None) -> list:
    """Thông báo liên quan tới các tòa trong phạm vi của người quản lý."""
    yeu_cau_quan_ly(tk)
    dk, ts = sql_toa(tk)
    sql = f"""SELECT tb.*, c.ma_can_ho, c.toa_nha FROM thong_bao tb
              LEFT JOIN yeu_cau_thue y ON y.id = tb.yeu_cau_thue_id
              LEFT JOIN hoa_don hd ON hd.id = tb.hoa_don_id
              LEFT JOIN hop_dong h ON h.id = hd.hop_dong_id
              JOIN can_ho c ON c.id = COALESCE(y.can_ho_id, h.can_ho_id,
                   (SELECT h2.can_ho_id FROM hop_dong h2 WHERE h2.khach_thue_id = tb.khach_thue_id ORDER BY h2.id DESC LIMIT 1))
              WHERE {dk}"""
    if loai:
        sql += " AND tb.loai=?"
        ts.append(loai)
    if tb_id is not None:
        sql += " AND tb.id=?"
        ts.append(tb_id)
    return [dict(r) for r in conn.execute(sql + " ORDER BY tb.id DESC LIMIT 200", ts)]
