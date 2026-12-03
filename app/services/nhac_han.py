"""Nhắc hợp đồng sắp hết hạn: tạo thông báo cho khách thuê ở các mốc 60 / 30 / 7 ngày trước ngày kết thúc.

Mỗi hợp đồng chỉ nhận một thông báo cho mỗi mốc (chạy lại không sinh trùng). Lần chạy đầu với hợp đồng còn 20 ngày
chỉ gửi mốc 30 (mốc nhỏ nhất còn chứa số ngày còn lại), không gửi dồn cả mốc 60.
Chạy bằng lệnh `flask --app app nhac-han` (đặt lịch hằng ngày) và tự chạy khi người quản lý mở trang Tổng quan.
"""
import sqlite3
from datetime import date

from . import thong_bao

MOC_NGAY = (7, 30, 60)


def tieu_de(ma_hop_dong: str, moc: int) -> str:
    return f"Hợp đồng {ma_hop_dong} sắp hết hạn – nhắc trước {moc} ngày"


def nhac_het_han(conn: sqlite3.Connection, hom_nay: date | None = None, dk_toa: tuple = ("1", [])) -> list:
    hom_nay = hom_nay or date.today()
    dk, ts = dk_toa
    da_tao = []
    for h in conn.execute(f"""SELECT h.*, c.ma_can_ho, k.ho_ten, k.email FROM hop_dong h JOIN can_ho c ON c.id=h.can_ho_id
                              JOIN khach_thue k ON k.id=h.khach_thue_id
                              WHERE h.trang_thai='HieuLuc' AND {dk}""", ts).fetchall():
        con = (date.fromisoformat(h["ngay_ket_thuc"]) - hom_nay).days
        if con < 0:
            continue
        moc = next((m for m in MOC_NGAY if con <= m), None)
        if moc is None:
            continue
        td = tieu_de(h["ma_hop_dong"], moc)
        if conn.execute("SELECT 1 FROM thong_bao WHERE loai='HopDong' AND khach_thue_id=? AND tieu_de=?",
                        (h["khach_thue_id"], td)).fetchone():
            continue
        tb_id = thong_bao.tao(conn, loai="HopDong", khach_thue_id=h["khach_thue_id"], nguoi_nhan=h["ho_ten"], dia_chi_nhan=h["email"],
                      tieu_de=td,
                      noi_dung=(f"Hợp đồng {h['ma_hop_dong']} thuê phòng {h['ma_can_ho']} kết thúc ngày "
                                f"{date.fromisoformat(h['ngay_ket_thuc']).strftime('%d/%m/%Y')} (còn {con} ngày). "
                                "Vui lòng liên hệ người quản lý tòa nếu muốn gia hạn hoặc chuẩn bị bàn giao phòng."))
        da_tao.append((h["ma_hop_dong"], moc, con, tb_id))
    return da_tao
