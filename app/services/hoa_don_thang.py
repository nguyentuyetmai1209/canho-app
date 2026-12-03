"""Hóa đơn hằng tháng: xem trước → lưu nháp → phát hành (gửi thông báo cho khách).

Dùng CHUNG lõi tính phí `tinh_phi.tinh_phi_ky` với luồng điện nước (QD-01..07) – một công thức duy nhất (BUG-01):
- Tiền phòng và phí dịch vụ cố định tính theo số ngày thuê thực tế trong kỳ = giao của [đầu kỳ, cuối kỳ] với
  [ngày bắt đầu, ngày kết thúc (hoặc ngày trả phòng thực tế)] của hợp đồng (BUG-02). Kỳ không giao → từ chối.
- Điện = (cuối − đầu) × đơn giá; nước = (cuối − đầu) × đơn giá nước của hợp đồng (bắt buộc nhập khi hợp đồng có phí nước).
- Chỉ số chỉ nhận số thập phân hữu hạn không âm (từ chối NaN, Infinity, 1e5, số âm – BUG-07); làm tròn đến đồng.
- Từ chối: chỉ số cuối < đầu, hợp đồng không hiệu lực/ngoài phạm vi, hóa đơn trùng hợp đồng trong cùng kỳ.
- Hóa đơn nháp chỉ người quản lý thấy, sửa/xóa được; đã phát hành thì khóa (trigger m003) và khách mới thấy.
"""
import sqlite3
from datetime import date, timedelta

from . import LoiNghiepVu, LoiNhapLieu, thong_bao
from .cho_thue import _ngay, _so, xem_hop_dong
from .phan_quyen import sql_toa, yeu_cau_quan_ly
from .tinh_phi import LoiTinhPhi, _chi_so, tinh_phi_ky
from ..db import now

TRANG_THAI_PHAT_HANH = {"Nhap": "Nháp", "DaPhatHanh": "Đã phát hành"}


def chuan_ky(ky: str) -> str | None:
    """Nhận 'MM/YYYY' hoặc 'YYYY-MM' (ô chọn tháng) → 'MM/YYYY'."""
    ky = (ky or "").strip()
    try:
        if len(ky) == 7 and ky[4] == "-":
            return f"{int(ky[5:]):02d}/{int(ky[:4])}" if 1 <= int(ky[5:]) <= 12 and int(ky[:4]) > 2000 else None
        if len(ky) == 7 and ky[2] == "/":
            return ky if 1 <= int(ky[:2]) <= 12 and int(ky[3:]) > 2000 else None
    except ValueError:
        return None
    return None


def chuan_chi_so(gia_tri) -> str | None:
    """Chuỗi chỉ số hợp lệ ('1250', '1250.5', '1250,5') hoặc None. Không nhận NaN/Infinity/số mũ/số âm."""
    s = str(gia_tri if gia_tri is not None else "").strip().replace(",", ".")
    try:
        return str(_chi_so(s, "Chỉ số"))
    except LoiTinhPhi:
        return None


def khoang_thue(conn, hd: dict, ky: str) -> tuple[date, date, date, date]:
    """(đầu kỳ, cuối kỳ, từ ngày, đến ngày) – khoảng thuê thực tế của hợp đồng trong kỳ. Không giao → LoiNhapLieu."""
    from .dien_nuoc_hoa_don import ky_bien
    dau, cuoi = ky_bien(ky)
    kt = date.fromisoformat(hd["ngay_ket_thuc"])
    tt = conn.execute("SELECT ngay_thuc_te FROM ket_thuc_hop_dong WHERE hop_dong_id=?", (hd["id"],)).fetchone()
    if tt:
        kt = min(kt, date.fromisoformat(tt[0]))
    tu, den = max(dau, date.fromisoformat(hd["ngay_bat_dau"])), min(cuoi, kt)
    if tu > den:
        raise LoiNhapLieu({"ky": f"Kỳ {ky} nằm ngoài thời hạn hợp đồng {hd['ma_hop_dong']} "
                                 f"({date.fromisoformat(hd['ngay_bat_dau']):%d/%m/%Y} – {kt:%d/%m/%Y})"})
    return dau, cuoi, tu, den


def phi_hop_dong(hd: dict) -> dict:
    phi = hd.get("phi") or []
    co_dinh = [p for p in phi if p["loai"] == "CoDinh"]
    return {"dien": next((p["don_gia"] for p in phi if p["loai"] == "Dien"), 3_800),
            "nuoc": next((p["don_gia"] for p in phi if p["loai"] == "Nuoc"), 0),
            "dich_vu": sum(p["don_gia"] for p in co_dinh), "ten_dich_vu": ", ".join(p["ten"] for p in co_dinh) or "Phí dịch vụ"}


def hop_dong_lap_duoc(conn, tk) -> list:
    """Khách đang thuê (hợp đồng hiệu lực) thuộc các tòa trong phạm vi."""
    yeu_cau_quan_ly(tk)
    dk, ts = sql_toa(tk)
    return [dict(r) for r in conn.execute(f"""SELECT h.id, h.ma_hop_dong, h.gia_thue, c.ma_can_ho, c.toa_nha, k.ma_khach, k.ho_ten
                                             FROM hop_dong h JOIN can_ho c ON c.id=h.can_ho_id JOIN khach_thue k ON k.id=h.khach_thue_id
                                             WHERE h.trang_thai='HieuLuc' AND {dk} ORDER BY c.ma_can_ho""", ts)]


def goi_y(conn, tk, hop_dong_id: int) -> dict:
    """Gợi ý chỉ số đầu kỳ = chỉ số cuối kỳ của hóa đơn gần nhất của phòng; đơn giá điện theo hợp đồng."""
    hd = xem_hop_dong(conn, tk, hop_dong_id)
    truoc = conn.execute("""SELECT hd.chi_so_dien_cuoi, hd.ky FROM hoa_don hd JOIN hop_dong h ON h.id=hd.hop_dong_id
                            WHERE h.can_ho_id=? AND hd.chi_so_dien_cuoi IS NOT NULL
                            ORDER BY substr(hd.ky,4)||substr(hd.ky,1,2) DESC LIMIT 1""", (hd["can_ho_id"],)).fetchone()
    if truoc is None:                                   # dữ liệu cũ: chỉ số trong bảng điện nước
        cs = conn.execute("SELECT dien_moi AS chi_so_dien_cuoi, ky FROM chi_so_dien_nuoc WHERE can_ho_id=? ORDER BY ky_so DESC LIMIT 1",
                          (hd["can_ho_id"],)).fetchone()
        truoc = cs
    nuoc = conn.execute("""SELECT hd.chi_so_nuoc_cuoi FROM hoa_don hd JOIN hop_dong h ON h.id=hd.hop_dong_id
                           WHERE h.can_ho_id=? AND hd.chi_so_nuoc_cuoi IS NOT NULL
                           ORDER BY substr(hd.ky,4)||substr(hd.ky,1,2) DESC LIMIT 1""", (hd["can_ho_id"],)).fetchone()
    phi = phi_hop_dong(hd)
    return {"hop_dong": hd, "chi_so_dau": truoc["chi_so_dien_cuoi"] if truoc else None, "ky_truoc": truoc["ky"] if truoc else None,
            "don_gia_dien": phi["dien"], "don_gia_nuoc": phi["nuoc"], "chi_so_nuoc_dau": nuoc[0] if nuoc else None}


def tinh(conn, hd: dict, ky: str, f: dict) -> dict:
    """Bảng tính một hóa đơn – gọi lõi tinh_phi_ky (cùng công thức với luồng điện nước)."""
    loi = {}
    dau = chuan_chi_so(f.get("chi_so_dau"))
    cuoi = chuan_chi_so(f.get("chi_so_cuoi"))
    if dau is None:
        loi["chi_so_dau"] = "Chỉ số điện đầu kỳ phải là số không âm (ví dụ 1250 hoặc 1250.5)"
    if cuoi is None:
        loi["chi_so_cuoi"] = "Chỉ số điện cuối kỳ phải là số không âm (ví dụ 1310 hoặc 1310.5)"
    elif dau is not None and float(cuoi) < float(dau):
        loi["chi_so_cuoi"] = "Chỉ số cuối kỳ không được nhỏ hơn chỉ số đầu kỳ"
    dg = _so(f.get("don_gia_dien"))
    if dg is None or dg < 0:
        loi["don_gia_dien"] = "Đơn giá điện phải là số nguyên không âm"
    phi = phi_hop_dong(hd)
    co_nuoc = phi["nuoc"] > 0
    nuoc_dau, nuoc_cuoi = "0", "0"
    if co_nuoc:
        nuoc_dau, nuoc_cuoi = chuan_chi_so(f.get("chi_so_nuoc_dau")), chuan_chi_so(f.get("chi_so_nuoc_cuoi"))
        if nuoc_dau is None:
            loi["chi_so_nuoc_dau"] = "Hợp đồng có phí nước – nhập chỉ số nước đầu kỳ (số không âm)"
        if nuoc_cuoi is None:
            loi["chi_so_nuoc_cuoi"] = "Nhập chỉ số nước cuối kỳ (số không âm)"
        elif nuoc_dau is not None and float(nuoc_cuoi) < float(nuoc_dau):
            loi["chi_so_nuoc_cuoi"] = "Chỉ số nước cuối kỳ không được nhỏ hơn đầu kỳ"
    try:
        _, _, tu, den = khoang_thue(conn, hd, ky)
    except LoiNhapLieu as e:
        loi.update(e.loi)
    if loi:
        raise LoiNhapLieu(loi)
    try:
        so = tinh_phi_ky(ky=ky, dien_cu=dau, dien_moi=cuoi, nuoc_cu=nuoc_dau, nuoc_moi=nuoc_cuoi, don_gia_dien=dg,
                         don_gia_nuoc=phi["nuoc"], gia_thue=hd["gia_thue"], phi_dich_vu=phi["dich_vu"],
                         tu_ngay=tu.isoformat(), den_ngay=den.isoformat())
    except LoiTinhPhi as e:
        raise LoiNhapLieu({"chi_so_cuoi": str(e)}) from e
    k = so["khoan"]
    return {"chi_so_dau": float(dau), "chi_so_cuoi": float(cuoi), "kwh": float(so["dien_tieu_thu"]), "don_gia_dien": dg,
            "co_nuoc": co_nuoc, "chi_so_nuoc_dau": float(nuoc_dau) if co_nuoc else None,
            "chi_so_nuoc_cuoi": float(nuoc_cuoi) if co_nuoc else None, "m3": float(so["nuoc_tieu_thu"]), "don_gia_nuoc": phi["nuoc"],
            "gia_thue": hd["gia_thue"], "tien_phong": k["TienThue"], "tien_dien": k["Dien"], "tien_nuoc": k["Nuoc"],
            "phi_dich_vu_thang": phi["dich_vu"], "ten_dich_vu": phi["ten_dich_vu"], "tien_dich_vu": k["DichVuKhac"],
            "tu_ngay": so["tu_ngay"], "den_ngay": so["den_ngay"], "so_ngay_thue": so["so_ngay_thue"],
            "so_ngay_thang": so["so_ngay_thang"], "du_thang": so["so_ngay_thue"] == so["so_ngay_thang"], "tong": so["tong_tien"]}


def xem_truoc(conn, tk, f: dict) -> dict:
    """Bảng tính trước khi lưu. f: hop_dong_id, ky, chi_so_dau, chi_so_cuoi, don_gia_dien, [chi_so_nuoc_*], han_thanh_toan."""
    hd_id = _so(f.get("hop_dong_id"))
    if not hd_id:
        raise LoiNhapLieu({"hop_dong_id": "Chọn khách đang thuê"})
    hd = xem_hop_dong(conn, tk, hd_id)
    loi = {}
    if hd["trang_thai"] != "HieuLuc":
        loi["hop_dong_id"] = "Chỉ lập hóa đơn cho hợp đồng đang hiệu lực"
    ky = chuan_ky(f.get("ky"))
    if not ky:
        loi["ky"] = "Chọn kỳ hóa đơn"
    han = _ngay(f.get("han_thanh_toan"))
    if not han:
        loi["han_thanh_toan"] = "Chọn hạn thanh toán"
    bt = None
    if ky:
        try:
            bt = tinh(conn, hd, ky, f)
        except LoiNhapLieu as e:
            loi.update(e.loi)
    if loi:
        raise LoiNhapLieu(loi)
    if bt["tong"] <= 0:
        raise LoiNghiepVu("Hóa đơn phải có số tiền dương", "HDA-01")
    return {**bt, "hop_dong": hd, "ky": ky, "han_thanh_toan": han.isoformat(),
            "ma_hoa_don": f"HDN-{ky[3:]}{ky[:2]}-{hd['ma_can_ho']}", "noi_dung_ck": f"PSE {ky[3:]}{ky[:2]} {hd['ma_can_ho'].replace('-', '')}"}


def _ghi_dong(conn, hoa_don_id: int, bt: dict) -> None:
    ngay = "" if bt["du_thang"] else f" ({bt['so_ngay_thue']}/{bt['so_ngay_thang']} ngày)"
    ti_le = bt["so_ngay_thue"] / bt["so_ngay_thang"]
    dong = [("TienThue", ti_le, bt["gia_thue"], bt["tien_phong"], "Tiền phòng" + ngay),
            ("Dien", bt["kwh"], bt["don_gia_dien"], bt["tien_dien"], f"Tiền điện ({bt['chi_so_cuoi']:g} − {bt['chi_so_dau']:g} kWh)")]
    if bt["co_nuoc"]:
        dong.append(("Nuoc", bt["m3"], bt["don_gia_nuoc"], bt["tien_nuoc"],
                     f"Tiền nước ({bt['chi_so_nuoc_cuoi']:g} − {bt['chi_so_nuoc_dau']:g} m³)"))
    if bt["phi_dich_vu_thang"]:
        dong.append(("DichVuKhac", ti_le, bt["phi_dich_vu_thang"], bt["tien_dich_vu"], bt["ten_dich_vu"] + ngay))
    for km, sl, dg, tt, mt in dong:
        conn.execute("""INSERT INTO chi_tiet_hoa_don(hoa_don_id, khoan_muc, so_luong, don_gia, thanh_tien, mo_ta)
                        VALUES (?,?,?,?,?,?)""", (hoa_don_id, km, sl, dg, tt, mt))


def luu_nhap(conn: sqlite3.Connection, tk, f: dict, hoa_don_id: int | None = None) -> int:
    """Tạo hoặc cập nhật hóa đơn nháp. Một hợp đồng chỉ có một hóa đơn trong một kỳ."""
    bt = xem_truoc(conn, tk, f)
    hd = bt["hop_dong"]
    conn.execute("BEGIN IMMEDIATE")
    try:
        trung = conn.execute("SELECT id, ma_hoa_don FROM hoa_don WHERE hop_dong_id=? AND ky=? AND id IS NOT ?",
                             (hd["id"], bt["ky"], hoa_don_id)).fetchone()
        if trung:
            raise LoiNghiepVu(f"Hợp đồng {hd['ma_hop_dong']} đã có hóa đơn {trung['ma_hoa_don']} kỳ {bt['ky']}", "EX-TC-06")
        if hoa_don_id:
            cu = conn.execute("SELECT * FROM hoa_don WHERE id=?", (hoa_don_id,)).fetchone()
            if cu is None or cu["trang_thai_phat_hanh"] != "Nhap" or cu["hop_dong_id"] != hd["id"]:
                raise LoiNghiepVu("Chỉ sửa được hóa đơn nháp của chính hợp đồng này", "HDA-02")
            conn.execute("DELETE FROM chi_tiet_hoa_don WHERE hoa_don_id=?", (hoa_don_id,))
            conn.execute("""UPDATE hoa_don SET ky=?, ma_hoa_don=?, ngay_lap=?, han_thanh_toan=?, tong_tien=?, chi_so_dien_dau=?,
                            chi_so_dien_cuoi=?, don_gia_dien=?, gia_thue_ap_dung=?, noi_dung_ck=?, chi_so_nuoc_dau=?, chi_so_nuoc_cuoi=?
                            WHERE id=?""",
                         (bt["ky"], bt["ma_hoa_don"], date.today().isoformat(), bt["han_thanh_toan"], bt["tong"], bt["chi_so_dau"],
                          bt["chi_so_cuoi"], bt["don_gia_dien"], bt["gia_thue"], bt["noi_dung_ck"], bt["chi_so_nuoc_dau"],
                          bt["chi_so_nuoc_cuoi"], hoa_don_id))
        else:
            hoa_don_id = conn.execute("""INSERT INTO hoa_don(ma_hoa_don, hop_dong_id, ky, ngay_lap, han_thanh_toan, tong_tien,
                                         trang_thai_phat_hanh, chi_so_dien_dau, chi_so_dien_cuoi, don_gia_dien, gia_thue_ap_dung,
                                         noi_dung_ck, chi_so_nuoc_dau, chi_so_nuoc_cuoi) VALUES (?,?,?,?,?,?, 'Nhap', ?,?,?,?,?,?,?)""",
                                      (bt["ma_hoa_don"], hd["id"], bt["ky"], date.today().isoformat(), bt["han_thanh_toan"], bt["tong"],
                                       bt["chi_so_dau"], bt["chi_so_cuoi"], bt["don_gia_dien"], bt["gia_thue"],
                                       bt["noi_dung_ck"], bt["chi_so_nuoc_dau"], bt["chi_so_nuoc_cuoi"])).lastrowid
        _ghi_dong(conn, hoa_don_id, bt)
        conn.execute("COMMIT")
    except sqlite3.IntegrityError as e:
        conn.execute("ROLLBACK")
        raise LoiNghiepVu(f"Không lưu được hóa đơn: {e}", "HDA-01")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return hoa_don_id


def _hoa_don_quan_ly(conn, tk, hoa_don_id):
    from .phan_quyen import kiem_tra_hoa_don
    yeu_cau_quan_ly(tk)
    return kiem_tra_hoa_don(conn, tk, hoa_don_id)


def xoa_nhap(conn, tk, hoa_don_id: int) -> None:
    h = _hoa_don_quan_ly(conn, tk, hoa_don_id)
    if h["trang_thai_phat_hanh"] != "Nhap":
        raise LoiNghiepVu("Hóa đơn đã phát hành không xóa được", "HDA-02")
    conn.execute("DELETE FROM hoa_don WHERE id=? AND trang_thai_phat_hanh='Nhap'", (hoa_don_id,))


def phat_hanh(conn: sqlite3.Connection, tk, hoa_don_id: int, lien_ket: str | None = None) -> bool:
    """Phát hành và gửi thông báo trên cổng khách. Bấm lặp lại không tạo thông báo thứ hai. Trả về True nếu vừa phát hành."""
    h = _hoa_don_quan_ly(conn, tk, hoa_don_id)
    if h["trang_thai_phat_hanh"] == "DaPhatHanh":
        return False
    conn.execute("BEGIN IMMEDIATE")
    try:
        n = conn.execute("""UPDATE hoa_don SET trang_thai_phat_hanh='DaPhatHanh', ngay_phat_hanh=?, nguoi_phat_hanh=?
                            WHERE id=? AND trang_thai_phat_hanh='Nhap'""", (date.today().isoformat(), tk["id"], hoa_don_id)).rowcount
        if n == 1:
            hd = conn.execute("SELECT * FROM hoa_don WHERE id=?", (hoa_don_id,)).fetchone()
            kh = conn.execute("SELECT k.id, k.ho_ten, k.email FROM khach_thue k JOIN hop_dong h ON h.khach_thue_id=k.id WHERE h.id=?",
                              (hd["hop_dong_id"],)).fetchone()
            thong_bao.tao(conn, loai="HoaDon", khach_thue_id=kh["id"], hoa_don_id=hoa_don_id, nguoi_nhan=kh["ho_ten"],
                          dia_chi_nhan=kh["email"], tieu_de=f"Hóa đơn {hd['ma_hoa_don']} kỳ {hd['ky']}",
                          noi_dung=f"Hóa đơn kỳ {hd['ky']}: tổng phải trả {hd['tong_tien']:,} đ, hạn thanh toán "
                                   f"{date.fromisoformat(hd['han_thanh_toan']):%d/%m/%Y}. Mở mục Hóa đơn và bấm “Thanh toán” để lấy mã QR."
                                   .replace(",", "."), lien_ket=lien_ket, nguoi_tao=tk["id"])
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return n == 1


def trang_thai_hien_thi(h: dict, hom_nay: str | None = None) -> str:
    """Nhap / ChuaThanhToan / MotPhan / DaThanhToan / QuaHan (còn nợ và đã qua hạn)."""
    if h.get("trang_thai_phat_hanh") == "Nhap":
        return "Nhap"
    if h["trang_thai"] != "DaThanhToan" and h["han_thanh_toan"] < (hom_nay or date.today().isoformat()):
        return "QuaHan"
    return h["trang_thai"]


def han_mac_dinh() -> str:
    return (date.today() + timedelta(days=7)).isoformat()
