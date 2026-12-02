"""Nghiệp vụ quản lý căn hộ, khách thuê và hợp đồng (FR-CH-01, FR-KT-01/02, FR-HD-01/02, RB01–RB04)."""
from datetime import date
import re
import sqlite3

from . import KhongCoQuyen, LoiNghiepVu
from .phan_quyen import (
    kiem_tra_can_ho,
    kiem_tra_hop_dong,
    kiem_tra_khach_thue,
    la_khach,
    yeu_cau_quan_ly,
)

TRANG_THAI_CH = {
    "Trong": "Trống",
    "DangThue": "Đang thuê",
    "DangSuaChua": "Đang sửa chữa",
}

TRANG_THAI_HOP_DONG = {
    "Nhap": "Nháp",
    "HieuLuc": "Hiệu lực",
    "DaKetThuc": "Đã kết thúc",
}


def _ngay(chuoi: str, ten_truong: str) -> date:
    s = (chuoi or "").strip()
    if not s:
        raise LoiNghiepVu(f"Vui lòng nhập {ten_truong}", "FR-DL-01")
    try:
        return date.fromisoformat(s)
    except ValueError as e:
        raise LoiNghiepVu(f"{ten_truong} không đúng định dạng YYYY-MM-DD", "FR-DL-01") from e


def _so_nguyen(gia_tri, ten_truong: str, min_val: int | None = None, max_val: int | None = None, bat_buoc: bool = True) -> int | None:
    s = str(gia_tri if gia_tri is not None else "").strip().replace(".", "").replace(",", "")
    if not s:
        if bat_buoc:
            raise LoiNghiepVu(f"Vui lòng nhập {ten_truong}", "FR-DL-01")
        return None
    try:
        so = int(s)
    except ValueError as e:
        raise LoiNghiepVu(f"{ten_truong} phải là số nguyên hợp lệ", "FR-DL-01") from e
    if min_val is not None and so < min_val:
        raise LoiNghiepVu(f"{ten_truong} phải lớn hơn hoặc bằng {min_val}", "FR-DL-01")
    if max_val is not None and so > max_val:
        raise LoiNghiepVu(f"{ten_truong} phải nhỏ hơn hoặc bằng {max_val}", "FR-DL-01")
    return so


def _so_thuc(gia_tri, ten_truong: str, lon_hon_0: bool = True) -> float:
    s = str(gia_tri if gia_tri is not None else "").strip().replace(",", ".")
    if not s:
        raise LoiNghiepVu(f"Vui lòng nhập {ten_truong}", "FR-DL-01")
    try:
        so = float(s)
    except ValueError as e:
        raise LoiNghiepVu(f"{ten_truong} phải là số hợp lệ", "FR-DL-01") from e
    if lon_hon_0 and so <= 0:
        raise LoiNghiepVu(f"{ten_truong} phải lớn hơn 0", "FR-DL-01")
    return so


def _sinh_ma(conn: sqlite3.Connection, bang: str, cot: str, tien_to: str, rong: int = 2) -> str:
    rows = conn.execute(f"SELECT {cot} FROM {bang} WHERE {cot} LIKE ?", (f"{tien_to}%",)).fetchall()
    lon_nhat = 0
    for r in rows:
        phan_so = r[0][len(tien_to):]
        if phan_so.isdigit():
            lon_nhat = max(lon_nhat, int(phan_so))
    return f"{tien_to}{lon_nhat + 1:0{rong}d}"


# ============================================================================
# 1. QUẢN LÝ CĂN HỘ (FR-CH-01, UC-CH-01, MH-QL-02, MH-QL-03)
# ============================================================================

def danh_sach_can_ho(conn: sqlite3.Connection, tk, tu_khoa: str = "", trang_thai: str = "", tang: str = "") -> list[dict]:
    yeu_cau_quan_ly(tk)
    sql = """SELECT c.*,
                    h.id AS hop_dong_id, h.ma_hop_dong, h.ngay_ket_thuc,
                    k.ho_ten AS khach_dang_thue
             FROM can_ho c
             LEFT JOIN hop_dong h ON h.can_ho_id = c.id AND h.trang_thai = 'HieuLuc'
             LEFT JOIN khach_thue k ON k.id = h.khach_thue_id
             WHERE c.toa_nha = ?"""
    params: list = [tk["pham_vi"]]
    if tu_khoa and tu_khoa.strip():
        kw = f"%{tu_khoa.strip()}%"
        sql += " AND (c.ma_can_ho LIKE ? OR c.so_can_ho LIKE ?)"
        params.extend([kw, kw])
    if trang_thai in TRANG_THAI_CH:
        sql += " AND c.trang_thai = ?"
        params.append(trang_thai)
    if tang and str(tang).strip().isdigit():
        sql += " AND c.tang = ?"
        params.append(int(str(tang).strip()))
    sql += " ORDER BY c.tang, c.so_can_ho, c.ma_can_ho"
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def chi_tiet_can_ho(conn: sqlite3.Connection, tk, can_ho_id: int) -> dict:
    yeu_cau_quan_ly(tk)
    ch = dict(kiem_tra_can_ho(conn, tk, can_ho_id))
    hop_dong = [dict(r) for r in conn.execute(
        """SELECT h.*, k.ma_khach, k.ho_ten, k.so_dien_thoai
           FROM hop_dong h JOIN khach_thue k ON k.id = h.khach_thue_id
           WHERE h.can_ho_id = ?
           ORDER BY CASE h.trang_thai WHEN 'HieuLuc' THEN 0 WHEN 'Nhap' THEN 1 ELSE 2 END, h.ngay_bat_dau DESC""",
        (can_ho_id,),
    ).fetchall()]
    ch["hop_dong"] = hop_dong
    return ch


def tao_can_ho(conn: sqlite3.Connection, tk, du_lieu: dict) -> dict:
    yeu_cau_quan_ly(tk)
    ma = (du_lieu.get("ma_can_ho") or "").strip().upper()
    so = (du_lieu.get("so_can_ho") or "").strip()
    toa = (du_lieu.get("toa_nha") or tk["pham_vi"]).strip().upper()
    if toa != tk["pham_vi"]:
        raise KhongCoQuyen("Không được thêm căn hộ ngoài phạm vi tòa nhà được cấp")
    if not ma:
        raise LoiNghiepVu("Vui lòng nhập mã căn hộ", "FR-DL-01")
    if not so:
        raise LoiNghiepVu("Vui lòng nhập số căn hộ", "FR-DL-01")
    tang = _so_nguyen(du_lieu.get("tang"), "Tầng", min_val=1)
    dien_tich = _so_thuc(du_lieu.get("dien_tich"), "Diện tích", lon_hon_0=True)
    so_phong_ngu = _so_nguyen(du_lieu.get("so_phong_ngu"), "Số phòng ngủ", min_val=0, bat_buoc=False)
    gia = _so_nguyen(du_lieu.get("gia_niem_yet"), "Giá niêm yết", min_val=1)
    trang_thai = (du_lieu.get("trang_thai") or "Trong").strip()
    if trang_thai not in TRANG_THAI_CH:
        raise LoiNghiepVu("Tình trạng căn hộ không hợp lệ", "FR-DL-01")
    if trang_thai == "DangThue":
        raise LoiNghiepVu("Không thể đặt trạng thái Đang thuê khi căn hộ chưa có hợp đồng hiệu lực", "QT-HD-01")
    mo_ta = (du_lieu.get("mo_ta_noi_that") or "").strip() or None

    if conn.execute("SELECT 1 FROM can_ho WHERE ma_can_ho=?", (ma,)).fetchone():
        raise LoiNghiepVu(f"Mã căn hộ {ma} đã tồn tại", "RB04")
    cur = conn.execute(
        """INSERT INTO can_ho(ma_can_ho, so_can_ho, toa_nha, tang, dien_tich, so_phong_ngu, gia_niem_yet, trang_thai, mo_ta_noi_that)
           VALUES (?,?,?,?,?,?,?,?,?)""",
        (ma, so, toa, tang, dien_tich, so_phong_ngu, gia, trang_thai, mo_ta),
    )
    return dict(conn.execute("SELECT * FROM can_ho WHERE id=?", (cur.lastrowid,)).fetchone())


def cap_nhat_can_ho(conn: sqlite3.Connection, tk, can_ho_id: int, du_lieu: dict) -> dict:
    yeu_cau_quan_ly(tk)
    ch_cu = kiem_tra_can_ho(conn, tk, can_ho_id)
    ma = (du_lieu.get("ma_can_ho") or "").strip().upper()
    so = (du_lieu.get("so_can_ho") or "").strip()
    toa = (du_lieu.get("toa_nha") or ch_cu["toa_nha"]).strip().upper()
    if toa != tk["pham_vi"]:
        raise KhongCoQuyen("Không được chuyển căn hộ sang ngoài phạm vi quản lý")
    if not ma:
        raise LoiNghiepVu("Vui lòng nhập mã căn hộ", "FR-DL-01")
    if not so:
        raise LoiNghiepVu("Vui lòng nhập số căn hộ", "FR-DL-01")
    tang = _so_nguyen(du_lieu.get("tang"), "Tầng", min_val=1)
    dien_tich = _so_thuc(du_lieu.get("dien_tich"), "Diện tích", lon_hon_0=True)
    so_phong_ngu = _so_nguyen(du_lieu.get("so_phong_ngu"), "Số phòng ngủ", min_val=0, bat_buoc=False)
    gia = _so_nguyen(du_lieu.get("gia_niem_yet"), "Giá niêm yết", min_val=1)
    trang_thai = (du_lieu.get("trang_thai") or ch_cu["trang_thai"]).strip()
    if trang_thai not in TRANG_THAI_CH:
        raise LoiNghiepVu("Tình trạng căn hộ không hợp lệ", "FR-DL-01")
    mo_ta = (du_lieu.get("mo_ta_noi_that") or "").strip() or None

    if conn.execute("SELECT 1 FROM can_ho WHERE ma_can_ho=? AND id<>?", (ma, can_ho_id)).fetchone():
        raise LoiNghiepVu(f"Mã căn hộ {ma} đã tồn tại", "RB04")

    co_hd_hieu_luc = conn.execute(
        "SELECT 1 FROM hop_dong WHERE can_ho_id=? AND trang_thai='HieuLuc'", (can_ho_id,)
    ).fetchone() is not None
    if co_hd_hieu_luc and trang_thai != "DangThue":
        raise LoiNghiepVu("Căn hộ đang có hợp đồng hiệu lực, cần kết thúc hợp đồng trước khi đổi trạng thái", "QT-HD-01")
    if not co_hd_hieu_luc and trang_thai == "DangThue":
        raise LoiNghiepVu("Không thể chuyển sang Đang thuê khi căn hộ chưa có hợp đồng hiệu lực", "QT-HD-01")

    conn.execute(
        """UPDATE can_ho
           SET ma_can_ho=?, so_can_ho=?, toa_nha=?, tang=?, dien_tich=?, so_phong_ngu=?, gia_niem_yet=?, trang_thai=?, mo_ta_noi_that=?
           WHERE id=?""",
        (ma, so, toa, tang, dien_tich, so_phong_ngu, gia, trang_thai, mo_ta, can_ho_id),
    )
    return dict(conn.execute("SELECT * FROM can_ho WHERE id=?", (can_ho_id,)).fetchone())


# ============================================================================
# 2. QUẢN LÝ HỒ SƠ KHÁCH THUÊ (FR-KT-01, UC-KT-01, MH-QL-04, MH-QL-05)
# ============================================================================

def danh_sach_khach_thue(conn: sqlite3.Connection, tk, tu_khoa: str = "") -> list[dict]:
    yeu_cau_quan_ly(tk)
    sql = """SELECT k.*,
                    (SELECT c.ma_can_ho FROM hop_dong h JOIN can_ho c ON c.id = h.can_ho_id
                     WHERE h.khach_thue_id = k.id AND h.trang_thai = 'HieuLuc' AND c.toa_nha = ?
                     ORDER BY h.ngay_bat_dau DESC LIMIT 1) AS can_ho_hien_tai,
                    (SELECT h.trang_thai FROM hop_dong h JOIN can_ho c ON c.id = h.can_ho_id
                     WHERE h.khach_thue_id = k.id AND c.toa_nha = ?
                     ORDER BY CASE h.trang_thai WHEN 'HieuLuc' THEN 0 WHEN 'Nhap' THEN 1 ELSE 2 END,
                              h.ngay_bat_dau DESC LIMIT 1) AS trang_thai_hd
             FROM khach_thue k
             WHERE (
                EXISTS (SELECT 1 FROM hop_dong h JOIN can_ho c ON c.id = h.can_ho_id
                        WHERE h.khach_thue_id = k.id AND c.toa_nha = ?)
                OR NOT EXISTS (SELECT 1 FROM hop_dong h WHERE h.khach_thue_id = k.id)
             )"""
    params: list = [tk["pham_vi"], tk["pham_vi"], tk["pham_vi"]]
    if tu_khoa and tu_khoa.strip():
        kw = f"%{tu_khoa.strip()}%"
        sql += """ AND (k.ma_khach LIKE ? OR k.ho_ten LIKE ? OR k.so_dien_thoai LIKE ?
                        OR EXISTS (SELECT 1 FROM hop_dong h JOIN can_ho c ON c.id = h.can_ho_id
                                   WHERE h.khach_thue_id = k.id AND c.toa_nha = ? AND c.ma_can_ho LIKE ?))"""
        params.extend([kw, kw, kw, tk["pham_vi"], kw])
    sql += " ORDER BY k.ma_khach"
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def chi_tiet_khach_thue(conn: sqlite3.Connection, tk, khach_thue_id: int) -> dict:
    kt = dict(kiem_tra_khach_thue(conn, tk, khach_thue_id))
    hop_dong = [dict(r) for r in conn.execute(
        """SELECT h.*, c.ma_can_ho, c.so_can_ho, c.toa_nha, c.tang
           FROM hop_dong h JOIN can_ho c ON c.id = h.can_ho_id
           WHERE h.khach_thue_id = ? AND c.toa_nha = ?
           ORDER BY CASE h.trang_thai WHEN 'HieuLuc' THEN 0 WHEN 'Nhap' THEN 1 ELSE 2 END, h.ngay_bat_dau DESC""",
        (khach_thue_id, tk["pham_vi"]),
    ).fetchall()]
    kt["hop_dong"] = hop_dong
    return kt


def _kiem_tra_du_lieu_khach(du_lieu: dict) -> tuple[str, str, str, str, str | None, str]:
    ho_ten = (du_lieu.get("ho_ten") or "").strip()
    if not ho_ten:
        raise LoiNghiepVu("Vui lòng nhập họ và tên khách thuê", "FR-DL-01")
    ngay_sinh_dt = _ngay(du_lieu.get("ngay_sinh"), "Ngày sinh")
    if ngay_sinh_dt >= date.today():
        raise LoiNghiepVu("Ngày sinh phải nhỏ hơn ngày hiện tại", "FR-DL-01")
    so_giay_to = (du_lieu.get("so_giay_to") or "").strip()
    if not so_giay_to or len(so_giay_to) < 6:
        raise LoiNghiepVu("Vui lòng nhập số giấy tờ tùy thân hợp lệ (tối thiểu 6 ký tự)", "FR-DL-01")
    sdt = (du_lieu.get("so_dien_thoai") or "").strip()
    if not re.fullmatch(r"0\d{8,10}", sdt):
        raise LoiNghiepVu("Số điện thoại không hợp lệ (gồm 9–11 chữ số, bắt đầu bằng 0)", "FR-DL-01")
    email = (du_lieu.get("email") or "").strip() or None
    if email and "@" not in email:
        raise LoiNghiepVu("Địa chỉ email không hợp lệ", "FR-DL-01")
    dia_chi = (du_lieu.get("dia_chi") or "").strip()
    if not dia_chi:
        raise LoiNghiepVu("Vui lòng nhập địa chỉ thường trú", "FR-DL-01")
    return ho_ten, ngay_sinh_dt.isoformat(), so_giay_to, sdt, email, dia_chi


def tao_khach_thue(conn: sqlite3.Connection, tk, du_lieu: dict) -> dict:
    yeu_cau_quan_ly(tk)
    ma = (du_lieu.get("ma_khach") or "").strip().upper() or _sinh_ma(conn, "khach_thue", "ma_khach", "KT-", 2)
    ho_ten, ngay_sinh, so_giay_to, sdt, email, dia_chi = _kiem_tra_du_lieu_khach(du_lieu)
    if conn.execute("SELECT 1 FROM khach_thue WHERE ma_khach=?", (ma,)).fetchone():
        raise LoiNghiepVu(f"Mã khách thuê {ma} đã tồn tại", "RB04")
    if conn.execute("SELECT 1 FROM khach_thue WHERE so_giay_to=?", (so_giay_to,)).fetchone():
        raise LoiNghiepVu("Số giấy tờ tùy thân đã tồn tại trên hệ thống", "RB03")
    cur = conn.execute(
        """INSERT INTO khach_thue(ma_khach, ho_ten, ngay_sinh, so_giay_to, so_dien_thoai, email, dia_chi)
           VALUES (?,?,?,?,?,?,?)""",
        (ma, ho_ten, ngay_sinh, so_giay_to, sdt, email, dia_chi),
    )
    return dict(conn.execute("SELECT * FROM khach_thue WHERE id=?", (cur.lastrowid,)).fetchone())


def cap_nhat_khach_thue(conn: sqlite3.Connection, tk, khach_thue_id: int, du_lieu: dict) -> dict:
    kt_cu = kiem_tra_khach_thue(conn, tk, khach_thue_id)
    ma = (du_lieu.get("ma_khach") or kt_cu["ma_khach"]).strip().upper()
    ho_ten, ngay_sinh, so_giay_to, sdt, email, dia_chi = _kiem_tra_du_lieu_khach(du_lieu)
    if conn.execute("SELECT 1 FROM khach_thue WHERE ma_khach=? AND id<>?", (ma, khach_thue_id)).fetchone():
        raise LoiNghiepVu(f"Mã khách thuê {ma} đã tồn tại", "RB04")
    if conn.execute("SELECT 1 FROM khach_thue WHERE so_giay_to=? AND id<>?", (so_giay_to, khach_thue_id)).fetchone():
        raise LoiNghiepVu("Số giấy tờ tùy thân đã thuộc về khách thuê khác", "RB03")
    conn.execute(
        """UPDATE khach_thue
           SET ma_khach=?, ho_ten=?, ngay_sinh=?, so_giay_to=?, so_dien_thoai=?, email=?, dia_chi=?
           WHERE id=?""",
        (ma, ho_ten, ngay_sinh, so_giay_to, sdt, email, dia_chi, khach_thue_id),
    )
    return dict(conn.execute("SELECT * FROM khach_thue WHERE id=?", (khach_thue_id,)).fetchone())


# ============================================================================
# 3. QUẢN LÝ HỢP ĐỒNG (FR-HD-01, FR-HD-02, UC-HD-01/02, MH-QL-06, MH-QL-07)
# ============================================================================

def danh_sach_hop_dong(
    conn: sqlite3.Connection,
    tk,
    tu_ngay: str = "",
    den_ngay: str = "",
    trang_thai: str = "",
    tu_khoa: str = "",
    ngay_tham_chieu: date | None = None,
) -> list[dict]:
    yeu_cau_quan_ly(tk)
    d_tu = _ngay(tu_ngay, "Từ ngày") if (tu_ngay and tu_ngay.strip()) else None
    d_den = _ngay(den_ngay, "Đến ngày") if (den_ngay and den_ngay.strip()) else None
    if d_tu and d_den and d_tu > d_den:
        raise LoiNghiepVu("Từ ngày không được lớn hơn đến ngày", "FR-HD-02")

    sql = """SELECT h.*, c.ma_can_ho, c.so_can_ho, c.toa_nha, k.ma_khach, k.ho_ten
             FROM hop_dong h
             JOIN can_ho c ON c.id = h.can_ho_id
             JOIN khach_thue k ON k.id = h.khach_thue_id
             WHERE c.toa_nha = ?"""
    params: list = [tk["pham_vi"]]
    if d_tu:
        sql += " AND h.ngay_ket_thuc >= ?"
        params.append(d_tu.isoformat())
    if d_den:
        sql += " AND h.ngay_ket_thuc <= ?"
        params.append(d_den.isoformat())
    if trang_thai in TRANG_THAI_HOP_DONG:
        sql += " AND h.trang_thai = ?"
        params.append(trang_thai)
    if tu_khoa and tu_khoa.strip():
        kw = f"%{tu_khoa.strip()}%"
        sql += " AND (h.ma_hop_dong LIKE ? OR c.ma_can_ho LIKE ? OR c.so_can_ho LIKE ? OR k.ho_ten LIKE ?)"
        params.extend([kw, kw, kw, kw])
    sql += " ORDER BY CASE h.trang_thai WHEN 'HieuLuc' THEN 0 WHEN 'Nhap' THEN 1 ELSE 2 END, h.ngay_ket_thuc ASC"

    hom_nay = ngay_tham_chieu or date.today()
    kq = []
    for r in conn.execute(sql, params).fetchall():
        item = dict(r)
        if item["trang_thai"] == "HieuLuc":
            so_ngay = (date.fromisoformat(item["ngay_ket_thuc"]) - hom_nay).days
            item["con_ngay"] = so_ngay
        else:
            item["con_ngay"] = None
        kq.append(item)
    return kq


def chi_tiet_hop_dong(conn: sqlite3.Connection, tk, hop_dong_id: int) -> dict:
    hd = dict(kiem_tra_hop_dong(conn, tk, hop_dong_id))
    if hd["trang_thai"] == "HieuLuc":
        hd["con_ngay"] = (date.fromisoformat(hd["ngay_ket_thuc"]) - date.today()).days
    else:
        hd["con_ngay"] = None
    return hd


def tao_hop_dong(conn: sqlite3.Connection, tk, du_lieu: dict, kich_hoat: bool = False) -> dict:
    yeu_cau_quan_ly(tk)
    can_ho_id = _so_nguyen(du_lieu.get("can_ho_id"), "Căn hộ", min_val=1)
    khach_thue_id = _so_nguyen(du_lieu.get("khach_thue_id"), "Khách thuê", min_val=1)
    ch = kiem_tra_can_ho(conn, tk, can_ho_id)
    kiem_tra_khach_thue(conn, tk, khach_thue_id)

    ngay_bd = _ngay(du_lieu.get("ngay_bat_dau"), "Ngày bắt đầu")
    ngay_kt = _ngay(du_lieu.get("ngay_ket_thuc"), "Ngày kết thúc")
    if ngay_kt <= ngay_bd:
        raise LoiNghiepVu("Ngày kết thúc phải sau ngày bắt đầu", "RB02")

    ngay_lap_str = (du_lieu.get("ngay_lap") or "").strip()
    ngay_lap = _ngay(ngay_lap_str, "Ngày lập").isoformat() if ngay_lap_str else date.today().isoformat()
    gia_thue = _so_nguyen(du_lieu.get("gia_thue"), "Giá thuê", min_val=1)
    tien_coc = _so_nguyen(du_lieu.get("tien_coc", 0), "Tiền cọc", min_val=0)
    han_tt = _so_nguyen(du_lieu.get("han_thanh_toan", 5), "Hạn thanh toán hằng kỳ", min_val=1, max_val=31)
    dieu_khoan = (du_lieu.get("dieu_khoan") or "").strip() or None

    ma_hd = (du_lieu.get("ma_hop_dong") or "").strip().upper()
    if not ma_hd:
        nam = ngay_bd.year
        ma_hd = _sinh_ma(conn, "hop_dong", "ma_hop_dong", f"HD-{nam}-", 2)
    elif conn.execute("SELECT 1 FROM hop_dong WHERE ma_hop_dong=?", (ma_hd,)).fetchone():
        raise LoiNghiepVu(f"Mã hợp đồng {ma_hd} đã tồn tại", "RB04")

    trang_thai = "HieuLuc" if kich_hoat else "Nhap"
    if kich_hoat:
        if ch["trang_thai"] == "DangSuaChua":
            raise LoiNghiepVu("Căn hộ đang sửa chữa, không thể chuyển hợp đồng sang Hiệu lực", "QT-HD-01")
        if conn.execute("SELECT 1 FROM hop_dong WHERE can_ho_id=? AND trang_thai='HieuLuc'", (can_ho_id,)).fetchone():
            raise LoiNghiepVu("Căn hộ đã có hợp đồng đang hiệu lực (không được trùng hợp đồng hiệu lực)", "RB01")

    conn.execute("BEGIN IMMEDIATE")
    try:
        cur = conn.execute(
            """INSERT INTO hop_dong(ma_hop_dong, can_ho_id, khach_thue_id, ngay_lap, ngay_bat_dau, ngay_ket_thuc,
                                    gia_thue, tien_coc, han_thanh_toan, trang_thai, dieu_khoan)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (ma_hd, can_ho_id, khach_thue_id, ngay_lap, ngay_bd.isoformat(), ngay_kt.isoformat(),
             gia_thue, tien_coc, han_tt, trang_thai, dieu_khoan),
        )
        if kich_hoat:
            conn.execute("UPDATE can_ho SET trang_thai='DangThue' WHERE id=?", (can_ho_id,))
        conn.execute("COMMIT")
    except sqlite3.IntegrityError as e:
        conn.execute("ROLLBACK")
        raise LoiNghiepVu("Vi phạm ràng buộc dữ liệu hợp đồng (trùng mã hoặc trùng hợp đồng hiệu lực)", "RB01") from e
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return chi_tiet_hop_dong(conn, tk, cur.lastrowid)


def kich_hoat_hop_dong(conn: sqlite3.Connection, tk, hop_dong_id: int) -> dict:
    """Chuyển hợp đồng từ trạng thái Nháp sang Hiệu lực (kiểm tra RB01 và đồng bộ căn hộ -> DangThue)."""
    yeu_cau_quan_ly(tk)
    hd = kiem_tra_hop_dong(conn, tk, hop_dong_id)
    if hd["trang_thai"] != "Nhap":
        raise LoiNghiepVu("Chỉ hợp đồng ở trạng thái Nháp mới có thể chuyển sang Hiệu lực", "QT-HD-01")
    ch = kiem_tra_can_ho(conn, tk, hd["can_ho_id"])
    if ch["trang_thai"] == "DangSuaChua":
        raise LoiNghiepVu("Căn hộ đang sửa chữa, không thể kích hoạt hợp đồng", "QT-HD-01")
    if conn.execute("SELECT 1 FROM hop_dong WHERE can_ho_id=? AND trang_thai='HieuLuc' AND id<>?",
                    (hd["can_ho_id"], hop_dong_id)).fetchone():
        raise LoiNghiepVu("Căn hộ đã có hợp đồng đang hiệu lực (không được trùng hợp đồng hiệu lực)", "RB01")

    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute("UPDATE hop_dong SET trang_thai='HieuLuc' WHERE id=?", (hop_dong_id,))
        conn.execute("UPDATE can_ho SET trang_thai='DangThue' WHERE id=?", (hd["can_ho_id"],))
        conn.execute("COMMIT")
    except sqlite3.IntegrityError as e:
        conn.execute("ROLLBACK")
        raise LoiNghiepVu("Căn hộ đã có hợp đồng đang hiệu lực", "RB01") from e
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return chi_tiet_hop_dong(conn, tk, hop_dong_id)


def gia_han_hop_dong(
    conn: sqlite3.Connection,
    tk,
    hop_dong_id: int,
    ngay_ket_thuc_moi: str,
    gia_thue_moi=None,
    dieu_khoan_moi: str | None = None,
) -> dict:
    yeu_cau_quan_ly(tk)
    hd = kiem_tra_hop_dong(conn, tk, hop_dong_id)
    if hd["trang_thai"] != "HieuLuc":
        raise LoiNghiepVu("Chỉ có thể gia hạn hợp đồng đang ở trạng thái Hiệu lực", "QT-HD-01")
    ngay_moi = _ngay(ngay_ket_thuc_moi, "Ngày kết thúc mới")
    ngay_cu = date.fromisoformat(hd["ngay_ket_thuc"])
    if ngay_moi <= ngay_cu:
        raise LoiNghiepVu("Ngày kết thúc mới phải sau ngày kết thúc hiện tại", "RB02")
    gia = _so_nguyen(gia_thue_moi, "Giá thuê mới", min_val=1) if str(gia_thue_moi or "").strip() else hd["gia_thue"]
    dieu_khoan = dieu_khoan_moi.strip() if dieu_khoan_moi is not None and dieu_khoan_moi.strip() else hd["dieu_khoan"]

    conn.execute(
        "UPDATE hop_dong SET ngay_ket_thuc=?, gia_thue=?, dieu_khoan=? WHERE id=?",
        (ngay_moi.isoformat(), gia, dieu_khoan, hop_dong_id),
    )
    return chi_tiet_hop_dong(conn, tk, hop_dong_id)


def ket_thuc_hop_dong(
    conn: sqlite3.Connection,
    tk,
    hop_dong_id: int,
    ngay_cham_dut: str = "",
    ly_do: str = "",
    trang_thai_can_ho_sau: str = "Trong",
) -> dict:
    yeu_cau_quan_ly(tk)
    hd = kiem_tra_hop_dong(conn, tk, hop_dong_id)
    if hd["trang_thai"] != "HieuLuc":
        raise LoiNghiepVu("Chỉ có thể kết thúc hợp đồng đang ở trạng thái Hiệu lực", "QT-HD-01")
    d_cham_dut = _ngay(ngay_cham_dut, "Ngày chấm dứt") if (ngay_cham_dut and ngay_cham_dut.strip()) else date.today()
    if d_cham_dut < date.fromisoformat(hd["ngay_bat_dau"]):
        raise LoiNghiepVu("Ngày chấm dứt không được nhỏ hơn ngày bắt đầu hợp đồng", "FR-DL-01")
    ly_do_s = (ly_do or "").strip()
    if not ly_do_s:
        raise LoiNghiepVu("Vui lòng nhập lý do chấm dứt hợp đồng", "FR-DL-01")
    if trang_thai_can_ho_sau not in ("Trong", "DangSuaChua"):
        raise LoiNghiepVu("Trạng thái căn hộ sau khi kết thúc chỉ có thể là Trống hoặc Đang sửa chữa", "FR-DL-01")

    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute(
            "UPDATE hop_dong SET trang_thai='DaKetThuc', ngay_cham_dut=?, ly_do_cham_dut=? WHERE id=?",
            (d_cham_dut.isoformat(), ly_do_s, hop_dong_id),
        )
        conn.execute("UPDATE can_ho SET trang_thai=? WHERE id=?", (trang_thai_can_ho_sau, hd["can_ho_id"]))
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return chi_tiet_hop_dong(conn, tk, hop_dong_id)


# ============================================================================
# 4. HỒ SƠ & HỢP ĐỒNG CỦA TÔI – PHÍA KHÁCH THUÊ (FR-KT-02, MH-KT-02)
# ============================================================================

def ho_so_cua_toi(conn: sqlite3.Connection, tk) -> dict:
    """Trả về hồ sơ cá nhân (ẩn số giấy tờ tùy thân theo MH-KT-02) và danh sách hợp đồng thuộc tài khoản."""
    if not la_khach(tk):
        raise KhongCoQuyen("Chức năng dành riêng cho tài khoản khách thuê")
    kt = conn.execute(
        "SELECT id, ma_khach, ho_ten, ngay_sinh, so_dien_thoai, email, dia_chi FROM khach_thue WHERE id=?",
        (tk["khach_thue_id"],),
    ).fetchone()
    if kt is None:
        raise KhongCoQuyen("Không tìm thấy hồ sơ khách thuê")
    hop_dong = [dict(r) for r in conn.execute(
        """SELECT h.*, c.ma_can_ho, c.so_can_ho, c.toa_nha, c.tang, c.dien_tich, c.so_phong_ngu, c.mo_ta_noi_that
           FROM hop_dong h JOIN can_ho c ON c.id = h.can_ho_id
           WHERE h.khach_thue_id = ?
           ORDER BY CASE h.trang_thai WHEN 'HieuLuc' THEN 0 WHEN 'Nhap' THEN 1 ELSE 2 END, h.ngay_bat_dau DESC""",
        (tk["khach_thue_id"],),
    ).fetchall()]
    return {"khach": dict(kt), "hop_dong": hop_dong}
