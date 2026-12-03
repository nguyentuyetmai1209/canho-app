"""Sơ đồ căn hộ trực quan: phòng theo tòa → tầng, màu theo trạng thái; chi tiết từng phòng (khách, hợp đồng, công nợ,
sửa chữa). Chỉ trong phạm vi tòa của người dùng nội bộ (kiểm tra ở đây, không chỉ ẩn trên giao diện)."""
import sqlite3
from datetime import date

from .cho_thue import TRANG_THAI_CAN, TRANG_THAI_HOP_DONG
from .phan_quyen import ds_toa, kiem_tra_can_ho, yeu_cau_quan_ly
from .repair import KET_THUC, TRANG_THAI as TRANG_THAI_SC

THU_TU = ("Trong", "DangThue", "DangGiu", "DangSuaChua")

# Hợp đồng "hiện hành" của một căn: hiệu lực trước, sau đó hợp đồng đang giữ chỗ (chờ ký / nháp).
_HD_HIEN_HANH = """(SELECT h.id FROM hop_dong h WHERE h.can_ho_id=c.id AND h.trang_thai IN ('HieuLuc','ChoKy','Nhap')
                    ORDER BY CASE h.trang_thai WHEN 'HieuLuc' THEN 0 ELSE 1 END, h.id DESC LIMIT 1)"""
_CONG_NO = """(SELECT COALESCE(SUM(hd.tong_tien - COALESCE((SELECT SUM(t.so_tien) FROM thanh_toan t WHERE t.hoa_don_id=hd.id), 0)), 0)
               FROM hoa_don hd JOIN hop_dong h2 ON h2.id=hd.hop_dong_id
               WHERE h2.can_ho_id=c.id AND hd.trang_thai_phat_hanh='DaPhatHanh' AND hd.trang_thai!='DaThanhToan')"""


def so_do(conn: sqlite3.Connection, tk, toa: str = "") -> dict:
    yeu_cau_quan_ly(tk)
    cac_toa = [dict(r) for r in conn.execute(
        f"SELECT * FROM toa_nha WHERE ma IN ({','.join('?' * len(ds_toa(tk))) or 'NULL'}) ORDER BY ma", ds_toa(tk))]
    if not cac_toa:
        return {"cac_toa": [], "toa": None, "tang": [], "dem": {}, "tong": 0}
    toa = toa if toa in [t["ma"] for t in cac_toa] else cac_toa[0]["ma"]
    hom_nay = date.today().isoformat()
    rows = conn.execute(f"""
        SELECT c.id, c.ma_can_ho, c.so_can_ho, c.tang, c.trang_thai, c.ma_loai, c.dien_tich, c.gia_niem_yet,
               h.ma_hop_dong, h.trang_thai AS trang_thai_hd, k.ho_ten,
               {_CONG_NO} AS cong_no,
               EXISTS (SELECT 1 FROM hoa_don hd JOIN hop_dong h3 ON h3.id=hd.hop_dong_id
                       WHERE h3.can_ho_id=c.id AND hd.trang_thai_phat_hanh='DaPhatHanh' AND hd.trang_thai!='DaThanhToan'
                       AND hd.han_thanh_toan < ?) AS qua_han,
               (SELECT COUNT(*) FROM yeu_cau_sua_chua y WHERE y.can_ho_id=c.id
                AND y.trang_thai NOT IN ({','.join('?' * len(KET_THUC))})) AS sc_mo
        FROM can_ho c LEFT JOIN hop_dong h ON h.id={_HD_HIEN_HANH} LEFT JOIN khach_thue k ON k.id=h.khach_thue_id
        WHERE c.toa_nha=? ORDER BY c.tang DESC, c.so_can_ho""", (hom_nay, *sorted(KET_THUC), toa)).fetchall()
    tang, dem = {}, {k: 0 for k in THU_TU}
    for r in rows:
        tang.setdefault(r["tang"], []).append(dict(r))
        dem[r["trang_thai"]] += 1
    return {"cac_toa": cac_toa, "toa": toa, "tang": sorted(tang.items(), reverse=True), "dem": dem, "tong": len(rows),
            "qua_han": sum(1 for r in rows if r["qua_han"]), "sc_mo": sum(1 for r in rows if r["sc_mo"])}


def chi_tiet_phong(conn: sqlite3.Connection, tk, can_ho_id: int) -> dict:
    """Khách thuê, hợp đồng, công nợ, sửa chữa của một phòng – kiểm tra phạm vi tòa ở backend."""
    yeu_cau_quan_ly(tk)
    kiem_tra_can_ho(conn, tk, can_ho_id)
    ch = dict(conn.execute("""SELECT c.*, t.ten AS ten_toa, t.dia_chi, l.ten AS ten_loai FROM can_ho c
                              JOIN toa_nha t ON t.ma=c.toa_nha LEFT JOIN loai_phong l ON l.ma=c.ma_loai WHERE c.id=?""",
                           (can_ho_id,)).fetchone())
    hd = conn.execute(f"""SELECT h.*, k.ho_ten, k.so_dien_thoai, k.email, k.ma_khach FROM hop_dong h
                          LEFT JOIN khach_thue k ON k.id=h.khach_thue_id
                          WHERE h.id=(SELECT h.id FROM hop_dong h WHERE h.can_ho_id=? AND h.trang_thai IN ('HieuLuc','ChoKy','Nhap')
                                      ORDER BY CASE h.trang_thai WHEN 'HieuLuc' THEN 0 ELSE 1 END, h.id DESC LIMIT 1)""",
                       (can_ho_id,)).fetchone()
    hom_nay = date.today()
    hoa_don = [dict(r) for r in conn.execute("""
        SELECT hd.id, hd.ma_hoa_don, hd.ky, hd.tong_tien, hd.han_thanh_toan, hd.trang_thai,
               hd.tong_tien - COALESCE((SELECT SUM(t.so_tien) FROM thanh_toan t WHERE t.hoa_don_id=hd.id), 0) AS con_no
        FROM hoa_don hd JOIN hop_dong h ON h.id=hd.hop_dong_id
        WHERE h.can_ho_id=? AND hd.trang_thai_phat_hanh='DaPhatHanh' AND hd.trang_thai!='DaThanhToan'
        ORDER BY hd.han_thanh_toan""", (can_ho_id,))]
    for h in hoa_don:
        h["qua_han_ngay"] = max(0, (hom_nay - date.fromisoformat(h["han_thanh_toan"])).days)
    sua_chua = [dict(r) for r in conn.execute("""SELECT id, ma_yeu_cau, tieu_de, trang_thai, muc_uu_tien, ngay_gui FROM yeu_cau_sua_chua
                                                WHERE can_ho_id=? ORDER BY id DESC LIMIT 5""", (can_ho_id,))]
    return {"can": ch, "hop_dong": dict(hd) if hd else None, "hoa_don": hoa_don,
            "cong_no": sum(h["con_no"] for h in hoa_don), "sua_chua": sua_chua,
            "sc_mo": sum(1 for s in sua_chua if s["trang_thai"] not in KET_THUC),
            "con_ngay": (date.fromisoformat(hd["ngay_ket_thuc"]) - hom_nay).days if hd and hd["trang_thai"] == "HieuLuc" else None,
            "TRANG_THAI_CAN": TRANG_THAI_CAN, "TRANG_THAI_HOP_DONG": TRANG_THAI_HOP_DONG, "TRANG_THAI_SC": TRANG_THAI_SC}
