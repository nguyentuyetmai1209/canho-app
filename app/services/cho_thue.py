"""Luồng thuê căn: xem căn trống → hẹn xem → chốt căn (giữ chỗ) → khách điền Bên B → xác nhận đã ký → cấp tài khoản.

Quy tắc chính:
- Gửi yêu cầu xem KHÔNG đổi trạng thái căn hộ.
- Chốt căn: căn phải Trống, không có hợp đồng trùng thời gian; căn chuyển Đang giữ và rời danh sách công khai.
- Xem/in hợp đồng không kích hoạt hợp đồng. Chỉ khi người quản lý xác nhận ngày ký, hợp đồng mới Hiệu lực.
- Xác nhận ký lặp lại không tạo trùng khách thuê hay tài khoản (idempotent).
"""
import re
import secrets
import sqlite3
from datetime import date, datetime

from werkzeug.security import generate_password_hash

from . import KhongCoQuyen, LoiNghiepVu, LoiNhapLieu
from .phan_quyen import kiem_tra_can_ho, la_khach, la_quan_ly, sql_toa, trong_pham_vi, yeu_cau_quan_ly
from ..db import now
from . import thong_bao
from .chinh_sach import dieu_kien_van_ban

TRANG_THAI_CAN = {"Trong": "Trống", "DangGiu": "Chờ ký", "DangThue": "Đã cho thuê", "DangSuaChua": "Bảo trì"}
TRANG_THAI_YC = {"ChoXacNhan": "Chờ xác nhận lịch", "DaHenLich": "Đã xác nhận lịch", "DaXem": "Đã xem – chờ khách trả lời",
                 "ChoCoc": "Đồng ý thuê – chờ đặt cọc", "DongYThue": "Đã nhận cọc – chờ khách điền hồ sơ",
                 "KhongThue": "Đã xem – không thuê", "DaChot": "Đã chốt – chờ khách điền Bên B",
                 "ChoKy": "Chờ ký hợp đồng", "DaKy": "Đã ký hợp đồng", "DaHuy": "Đã hủy"}
TRANG_THAI_HOP_DONG = {"Nhap": "Chờ khách điền Bên B", "ChoKy": "Chờ ký", "HieuLuc": "Đã ký – đang hiệu lực",
                       "DaKetThuc": "Đã kết thúc", "DaHuy": "Đã hủy"}
LOAI_PHI = {"Dien": "Điện", "Nuoc": "Nước", "CoDinh": "Phí cố định hằng tháng"}
DANG_GIU = ("Nhap", "ChoKy", "HieuLuc")             # hợp đồng đang chiếm căn trong khoảng thời gian của nó
_KY_TU_MA = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"        # bỏ I, O, 0, 1 để khách đọc mã không nhầm
SDT = re.compile(r"^0\d{9}$")
SO_GIAY_TO = re.compile(r"^(\d{9}|\d{12})$")


def _ngay(gia_tri: str):
    try:
        return date.fromisoformat((gia_tri or "").strip())
    except ValueError:
        return None


def _so(gia_tri):
    try:
        return int(str(gia_tri).replace(".", "").replace(",", "").replace(" ", "").strip())
    except (TypeError, ValueError):
        return None


def chuan_hoa_ma(ma: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", (ma or "").upper())


def _sinh_ma(conn) -> str:
    while True:
        tho = "".join(secrets.choice(_KY_TU_MA) for _ in range(12))           # ~60 bit, không đoán được
        ma = f"{tho[:4]}-{tho[4:8]}-{tho[8:]}"
        if not conn.execute("SELECT 1 FROM yeu_cau_thue WHERE ma_tra_cuu=?", (ma,)).fetchone():
            return ma


# ----------------------------------------------------------------- Khách chưa thuê
def danh_sach_can_trong(conn: sqlite3.Connection, toa: str = "", gia_toi_da=None, dt_toi_thieu=None) -> list:
    sql = """SELECT c.*, t.ten AS ten_toa, t.dia_chi AS dia_chi_toa FROM can_ho c JOIN toa_nha t ON t.ma = c.toa_nha
             WHERE c.trang_thai = 'Trong'"""
    ts = []
    if toa:
        sql += " AND c.toa_nha = ?"; ts.append(toa)
    if _so(gia_toi_da):
        sql += " AND c.gia_niem_yet <= ?"; ts.append(_so(gia_toi_da))
    if _so(dt_toi_thieu):
        sql += " AND c.dien_tich >= ?"; ts.append(_so(dt_toi_thieu))
    return [dict(r) for r in conn.execute(sql + " ORDER BY c.gia_niem_yet, c.ma_can_ho", ts)]


def tim_phong(conn: sqlite3.Connection, toa: str = "", loai: str = "", gia_tu=None, gia_den=None, trang: int = 1,
              moi_trang: int = 24) -> dict:
    """Danh sách phòng đang mở cho thuê (Trống) có lọc theo tòa, loại phòng, khoảng giá và phân trang."""
    dk, ts = ["c.trang_thai = 'Trong'"], []
    if toa:
        dk.append("c.toa_nha = ?"); ts.append(toa)
    if loai:
        dk.append("c.ma_loai = ?"); ts.append(loai)
    if _so(gia_tu):
        dk.append("c.gia_niem_yet >= ?"); ts.append(_so(gia_tu))
    if _so(gia_den):
        dk.append("c.gia_niem_yet <= ?"); ts.append(_so(gia_den))
    where = " AND ".join(dk)
    tong = conn.execute(f"SELECT COUNT(*) FROM can_ho c WHERE {where}", ts).fetchone()[0]
    so_trang = max(1, -(-tong // moi_trang))
    trang = min(max(1, trang or 1), so_trang)
    ds = conn.execute(f"""SELECT c.*, t.ten AS ten_toa, t.dia_chi AS dia_chi_toa, lp.ten AS ten_loai,
                          c.gia_niem_yet * COALESCE(c.so_thang_coc, 1) AS tien_coc
                          FROM can_ho c JOIN toa_nha t ON t.ma = c.toa_nha LEFT JOIN loai_phong lp ON lp.ma = c.ma_loai
                          WHERE {where} ORDER BY c.toa_nha, c.tang, c.ma_can_ho LIMIT ? OFFSET ?""",
                      ts + [moi_trang, (trang - 1) * moi_trang]).fetchall()
    return {"ds": [dict(r, link_maps=thong_bao.link_maps(r["dia_chi_toa"])) for r in ds], "tong": tong, "trang": trang,
            "so_trang": so_trang}


def _dong_ma(ma_tra_cuu: str, ma_lich: str | None, duong_dan_tra_cuu=None) -> str:
    """Khối "mã tra cứu" chèn vào email gửi khách – để khách luôn tìm lại được yêu cầu của mình."""
    link = duong_dan_tra_cuu(ma_tra_cuu) if duong_dan_tra_cuu else f"/tra-cuu/{ma_tra_cuu}"
    return (f"MÃ TRA CỨU: {ma_tra_cuu}" + (f" (lịch {ma_lich})" if ma_lich else "")
            + f"\nTheo dõi lịch xem, trả lời sau buổi xem và đặt cọc tại: {link}")


def tao_yeu_cau_xem(conn: sqlite3.Connection, can_ho_id: int, ho_ten: str, so_dien_thoai: str, thoi_gian: str, ghi_chu: str = "",
                    email: str | None = None, duong_dan_tra_cuu=None) -> str:
    """Trả về mã tra cứu. Không thay đổi trạng thái căn hộ. Tạo mã lịch (LXnn) và mã khách (KHnn, trạng thái Chưa thuê).
    `email=None`: gọi từ mã cũ không có trường email; chuỗi rỗng từ biểu mẫu → báo thiếu email."""
    ho_ten, sdt = (ho_ten or "").strip(), re.sub(r"[\s.]", "", so_dien_thoai or "")
    loi = {}
    if email is not None:
        email = email.strip()
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
            loi["email"] = "Nhập email hợp lệ để nhận xác nhận lịch"
    if len(ho_ten) < 2:
        loi["ho_ten"] = "Nhập họ tên"
    if not SDT.match(sdt):
        loi["so_dien_thoai"] = "Số điện thoại gồm 10 chữ số, bắt đầu bằng 0"
    try:
        tg = datetime.fromisoformat((thoi_gian or "").strip())
        if tg < datetime.now():
            loi["thoi_gian"] = "Chọn thời điểm trong tương lai"
    except ValueError:
        loi["thoi_gian"] = "Chọn ngày giờ muốn xem"
    if len(ghi_chu or "") > 500:
        loi["ghi_chu"] = "Ghi chú tối đa 500 ký tự"
    if loi:
        raise LoiNhapLieu(loi)
    ch = conn.execute("SELECT trang_thai FROM can_ho WHERE id=?", (can_ho_id,)).fetchone()
    if ch is None or ch["trang_thai"] != "Trong":
        raise LoiNghiepVu("Căn hộ không còn trống, vui lòng chọn căn khác", "CT-01")
    from .ho_so_thue import _tao_khach, ma_tiep_theo
    ma = _sinh_ma(conn)
    conn.execute("BEGIN IMMEDIATE")
    try:
        kh_id = _tao_khach(conn, ho_ten, sdt, email or None)
        ma_lich = ma_tiep_theo(conn, "yeu_cau_thue", "ma_lich", "LX")
        yc_id = conn.execute("""INSERT INTO yeu_cau_thue(ma_tra_cuu, ma_lich, can_ho_id, khach_thue_id, ho_ten, so_dien_thoai, email,
                        thoi_gian_muon, ghi_chu, ngay_tao) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                     (ma, ma_lich, can_ho_id, kh_id, ho_ten, sdt, email or None,
                      tg.isoformat(timespec="minutes"), (ghi_chu or "").strip() or None, now())).lastrowid
        if email:
            ma_can_ho = conn.execute("SELECT ma_can_ho FROM can_ho WHERE id=?", (can_ho_id,)).fetchone()[0]
            thong_bao.tao(conn, loai="LichXem", yeu_cau_thue_id=yc_id, khach_thue_id=kh_id, nguoi_nhan=ho_ten, dia_chi_nhan=email,
                          tieu_de=f"Đã nhận yêu cầu xem phòng {ma_can_ho} – mã tra cứu {ma}",
                          noi_dung=(f"Cảm ơn bạn đã đặt lịch xem phòng {ma_can_ho} lúc {tg:%H:%M %d/%m/%Y}. "
                                    "Người quản lý tòa sẽ xác nhận hoặc đổi lịch và gửi email kèm địa chỉ, Google Maps.\n\n"
                                    + _dong_ma(ma, ma_lich, duong_dan_tra_cuu)),
                          lien_ket=duong_dan_tra_cuu(ma) if duong_dan_tra_cuu else None)
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return ma


def tra_cuu(conn: sqlite3.Connection, ma: str) -> dict | None:
    """Tra cứu bằng mã (không phân biệt hoa thường, bỏ qua dấu gạch). Trả về None nếu sai mã."""
    m = chuan_hoa_ma(ma)
    if len(m) != 12:
        return None
    yc = conn.execute("""SELECT y.*, c.ma_can_ho, c.so_can_ho, c.toa_nha, c.dien_tich, c.gia_niem_yet, c.anh, c.loai, t.ten AS ten_toa, t.dia_chi AS dia_chi_toa
                         FROM yeu_cau_thue y JOIN can_ho c ON c.id=y.can_ho_id JOIN toa_nha t ON t.ma=c.toa_nha
                         WHERE replace(y.ma_tra_cuu,'-','')=?""", (m,)).fetchone()
    if yc is None:
        return None
    kq = dict(yc)
    kq["hop_dong"] = lay_hop_dong(conn, yc["hop_dong_id"]) if yc["hop_dong_id"] else None
    return kq


# ----------------------------------------------------------------- Người quản lý: yêu cầu thuê
def _yeu_cau_trong_pham_vi(conn, tk, yc_id):
    yeu_cau_quan_ly(tk)
    yc = conn.execute("""SELECT y.*, c.toa_nha, c.ma_can_ho, c.trang_thai AS trang_thai_can FROM yeu_cau_thue y
                         JOIN can_ho c ON c.id=y.can_ho_id WHERE y.id=?""", (yc_id,)).fetchone()
    if yc is None or not trong_pham_vi(tk, yc["toa_nha"]):
        raise KhongCoQuyen("Yêu cầu ngoài phạm vi quản lý")
    return yc


def danh_sach_yeu_cau(conn: sqlite3.Connection, tk, trang_thai: str = "") -> list:
    yeu_cau_quan_ly(tk)
    dk, ts = sql_toa(tk)
    sql = f"""SELECT y.*, c.ma_can_ho, c.toa_nha, c.trang_thai AS trang_thai_can, h.ma_hop_dong, h.trang_thai AS trang_thai_hd
              FROM yeu_cau_thue y JOIN can_ho c ON c.id=y.can_ho_id LEFT JOIN hop_dong h ON h.id=y.hop_dong_id WHERE {dk}"""
    if trang_thai == "mo":
        sql += " AND y.trang_thai NOT IN ('DaKy','DaHuy')"
    elif trang_thai:
        sql += " AND y.trang_thai=?"; ts.append(trang_thai)
    return [dict(r) for r in conn.execute(sql + " ORDER BY COALESCE(y.lich_hen, y.thoi_gian_muon)", ts)]


def lay_yeu_cau(conn, tk, yc_id) -> dict:
    yc = dict(_yeu_cau_trong_pham_vi(conn, tk, yc_id))
    yc["hop_dong"] = lay_hop_dong(conn, yc["hop_dong_id"]) if yc["hop_dong_id"] else None
    yc["can_ho"] = dict(conn.execute("""SELECT c.*, t.ten AS ten_toa, t.dia_chi AS dia_chi_toa FROM can_ho c
                                        JOIN toa_nha t ON t.ma=c.toa_nha WHERE c.id=?""", (yc["can_ho_id"],)).fetchone())
    return yc


def hen_lich(conn: sqlite3.Connection, tk, yc_id: int, lich_hen: str, duong_dan_tra_cuu=None) -> None:
    """Xác nhận lịch khách đề xuất hoặc đổi sang lịch khác."""
    yc = _yeu_cau_trong_pham_vi(conn, tk, yc_id)
    if yc["trang_thai"] not in ("ChoXacNhan", "DaHenLich"):
        raise LoiNghiepVu("Chỉ hẹn lịch cho yêu cầu chưa chốt", "CT-02")
    try:
        tg = datetime.fromisoformat((lich_hen or yc["thoi_gian_muon"]).strip())
    except ValueError:
        raise LoiNhapLieu({"lich_hen": "Ngày giờ không hợp lệ"})
    lich = tg.isoformat(timespec="minutes")
    dia_chi = conn.execute("SELECT t.dia_chi FROM can_ho c JOIN toa_nha t ON t.ma=c.toa_nha WHERE c.id=?", (yc["can_ho_id"],)).fetchone()[0]
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute("UPDATE yeu_cau_thue SET lich_hen=?, trang_thai='DaHenLich', nguoi_xac_nhan_lich=? WHERE id=?", (lich, tk["id"], yc_id))
        thong_bao.tao(conn, loai="LichXem", yeu_cau_thue_id=yc_id, khach_thue_id=yc["khach_thue_id"], nguoi_nhan=yc["ho_ten"],
                      dia_chi_nhan=yc["email"] or yc["so_dien_thoai"],
                      tieu_de=("Đổi lịch" if yc["trang_thai"] == "DaHenLich" else "Xác nhận lịch") + f" xem phòng {yc['ma_can_ho']}",
                      noi_dung=thong_bao.tin_lich_xem(yc["ma_can_ho"], lich, dia_chi) + "\n\n" + dieu_kien_van_ban(
                          conn.execute("SELECT gia_niem_yet FROM can_ho WHERE id=?", (yc["can_ho_id"],)).fetchone()[0])
                          + "\n\n" + _dong_ma(yc["ma_tra_cuu"], yc["ma_lich"], duong_dan_tra_cuu),
                      lien_ket=thong_bao.link_maps(dia_chi),
                      nguoi_tao=tk["id"])
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise


def _ma_hop_dong(conn, nam: int) -> str:
    so = [int(r[0].rsplit("-", 1)[1]) for r in conn.execute("SELECT ma_hop_dong FROM hop_dong WHERE ma_hop_dong LIKE ?", (f"HD-{nam}-%",))
          if r[0].rsplit("-", 1)[1].isdigit()]
    return f"HD-{nam}-{(max(so) if so else 0) + 1:02d}"


def kiem_tra_trung_thoi_gian(conn, can_ho_id: int, bat_dau: str, ket_thuc: str, bo_qua_hd: int | None = None) -> None:
    """Chặn hợp đồng có khoảng thời gian giao nhau trên cùng một căn (khoảng [bắt đầu, kết thúc])."""
    r = conn.execute(f"""SELECT ma_hop_dong FROM hop_dong WHERE can_ho_id=? AND trang_thai IN ({",".join("?" * len(DANG_GIU))})
                         AND ngay_bat_dau <= ? AND ngay_ket_thuc >= ? AND id IS NOT ?""",
                     (can_ho_id, *DANG_GIU, ket_thuc, bat_dau, bo_qua_hd)).fetchone()
    if r:
        raise LoiNghiepVu(f"Căn hộ đã có hợp đồng {r[0]} trùng thời gian", "CT-04")


def chot_can(conn: sqlite3.Connection, tk, yc_id: int, f: dict) -> int:
    """Chốt căn: tạo hợp đồng ở trạng thái chờ Bên B, căn chuyển Đang giữ. Trả về id hợp đồng."""
    yc = _yeu_cau_trong_pham_vi(conn, tk, yc_id)
    if yc["trang_thai"] not in ("ChoXacNhan", "DaHenLich"):
        raise LoiNghiepVu("Yêu cầu này đã được chốt hoặc đã hủy", "CT-02")
    loi = {}
    for k, ten in (("ben_a_ten", "Tên Bên A"), ("ben_a_so_giay_to", "Số giấy tờ Bên A"), ("ben_a_dia_chi", "Địa chỉ Bên A"),
                   ("ben_a_dien_thoai", "Điện thoại Bên A"), ("dia_chi_can_ho", "Địa chỉ căn hộ")):
        if not (f.get(k) or "").strip():
            loi[k] = f"Nhập {ten.lower()}"
    bd, kt = _ngay(f.get("ngay_bat_dau")), _ngay(f.get("ngay_ket_thuc"))
    if not bd:
        loi["ngay_bat_dau"] = "Chọn ngày bắt đầu"
    if not kt:
        loi["ngay_ket_thuc"] = "Chọn ngày kết thúc"
    elif bd and kt <= bd:
        loi["ngay_ket_thuc"] = "Ngày kết thúc phải sau ngày bắt đầu"
    gia, coc, han = _so(f.get("gia_thue")), _so(f.get("tien_coc")), _so(f.get("han_thanh_toan"))
    if not gia or gia <= 0:
        loi["gia_thue"] = "Giá thuê phải là số lớn hơn 0"
    if coc is None or coc < 0:
        loi["tien_coc"] = "Tiền cọc phải là số không âm"
    if not han or not 1 <= han <= 28:
        loi["han_thanh_toan"] = "Ngày thanh toán hằng tháng từ 1 đến 28"
    phi = []
    for loai, ten_mac_dinh, dv in (("Dien", "Tiền điện", "kWh"), ("Nuoc", "Tiền nước", "m³"), ("CoDinh", "Phí dịch vụ", "tháng")):
        dg = _so(f.get(f"phi_{loai}"))
        if dg is None or dg < 0:
            loi[f"phi_{loai}"] = "Đơn giá phải là số không âm"
        else:
            phi.append((loai, (f.get(f"ten_phi_{loai}") or ten_mac_dinh).strip(), dg, dv))
    if loi:
        raise LoiNhapLieu(loi)
    conn.execute("BEGIN IMMEDIATE")
    try:
        ch = conn.execute("SELECT trang_thai FROM can_ho WHERE id=?", (yc["can_ho_id"],)).fetchone()
        if ch["trang_thai"] != "Trong":
            raise LoiNghiepVu("Căn hộ không còn trống (đang được giữ hoặc đã cho thuê)", "CT-03")
        kiem_tra_trung_thoi_gian(conn, yc["can_ho_id"], bd.isoformat(), kt.isoformat())
        cur = conn.execute("""INSERT INTO hop_dong(ma_hop_dong, can_ho_id, ngay_lap, ngay_bat_dau, ngay_ket_thuc, gia_thue, tien_coc,
                              han_thanh_toan, trang_thai, ben_a_ten, ben_a_so_giay_to, ben_a_dia_chi, ben_a_dien_thoai, dia_chi_can_ho,
                              ben_b_ho_ten, ben_b_dien_thoai, yeu_cau_thue_id)
                              VALUES (?,?,?,?,?,?,?,?, 'Nhap', ?,?,?,?,?, ?,?,?)""",
                           (_ma_hop_dong(conn, bd.year), yc["can_ho_id"], date.today().isoformat(), bd.isoformat(), kt.isoformat(),
                            gia, coc, han, f["ben_a_ten"].strip(), f["ben_a_so_giay_to"].strip(), f["ben_a_dia_chi"].strip(),
                            f["ben_a_dien_thoai"].strip(), f["dia_chi_can_ho"].strip(), yc["ho_ten"], yc["so_dien_thoai"], yc_id))
        hd_id = cur.lastrowid
        for loai, ten, dg, dv in phi:
            conn.execute("INSERT INTO phi_hop_dong(hop_dong_id, loai, ten, don_gia, don_vi) VALUES (?,?,?,?,?)", (hd_id, loai, ten, dg, dv))
        conn.execute("UPDATE can_ho SET trang_thai='DangGiu' WHERE id=?", (yc["can_ho_id"],))
        conn.execute("UPDATE yeu_cau_thue SET trang_thai='DaChot', hop_dong_id=? WHERE id=?", (hd_id, yc_id))
        ghi_lich_su(conn, hd_id, "Tao", None, "Nhap", f"Chốt căn theo yêu cầu xem #{yc_id}", tk["id"], kt_moi=kt.isoformat())
        conn.execute("COMMIT")
    except sqlite3.IntegrityError:
        conn.execute("ROLLBACK")
        raise LoiNghiepVu("Căn hộ vừa được chốt cho khách khác", "CT-03")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return hd_id


def huy_yeu_cau(conn: sqlite3.Connection, tk, yc_id: int, ly_do: str) -> None:
    """Hủy yêu cầu xem; nếu đã chốt (đang giữ căn) thì hủy giữ: hợp đồng Đã hủy, căn trở lại Trống."""
    yc = _yeu_cau_trong_pham_vi(conn, tk, yc_id)
    if yc["trang_thai"] in ("DaKy", "DaHuy", "KhongThue"):
        raise LoiNghiepVu("Yêu cầu đã kết thúc", "CT-02")
    if not (ly_do or "").strip():
        raise LoiNhapLieu({"ly_do": "Nhập lý do hủy"})
    conn.execute("BEGIN IMMEDIATE")
    try:
        if yc["hop_dong_id"]:
            n = conn.execute("UPDATE hop_dong SET trang_thai='DaHuy' WHERE id=? AND trang_thai IN ('Nhap','ChoKy')", (yc["hop_dong_id"],)).rowcount
            if n != 1:
                raise LoiNghiepVu("Hợp đồng đã ký, không thể hủy giữ căn", "CT-05")
            ghi_lich_su(conn, yc["hop_dong_id"], "Huy", None, "DaHuy", ly_do.strip(), tk["id"])
            conn.execute("UPDATE can_ho SET trang_thai='Trong' WHERE id=? AND trang_thai='DangGiu'", (yc["can_ho_id"],))
        elif yc["trang_thai_coc"] == "DaNhan":           # đã nhận cọc, chưa lập hợp đồng → trả phòng về Trống (hoàn cọc ngoài hệ thống)
            conn.execute("UPDATE can_ho SET trang_thai='Trong' WHERE id=? AND trang_thai='DangGiu'", (yc["can_ho_id"],))
        conn.execute("UPDATE yeu_cau_thue SET trang_thai='DaHuy', ly_do_huy=? WHERE id=?", (ly_do.strip(), yc_id))
        conn.execute("UPDATE ho_so_thue SET trang_thai='DaHuy' WHERE yeu_cau_thue_id=? AND trang_thai != 'DaXacNhanKy'", (yc_id,))
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise


def ghi_lich_su(conn, hd_id: int, su_kien: str, trang_thai_cu, trang_thai_moi: str, ly_do: str, nguoi=None,
                kt_cu=None, kt_moi=None) -> None:
    """Nhật ký vòng đời hợp đồng (chỉ ghi thêm). nguoi=None: khách chưa có tài khoản thao tác qua mã tra cứu."""
    conn.execute("""INSERT INTO lich_su_hop_dong(hop_dong_id, su_kien, ngay_ket_thuc_cu, ngay_ket_thuc_moi, trang_thai_cu,
                    trang_thai_moi, ly_do, nguoi_thuc_hien, thoi_diem) VALUES (?,?,?,?,?,?,?,?, datetime('now','localtime'))""",
                 (hd_id, su_kien, kt_cu, kt_moi, trang_thai_cu, trang_thai_moi, ly_do, nguoi))


# ----------------------------------------------------------------- Khách điền Bên B
def luu_ben_b(conn: sqlite3.Connection, ma: str, f: dict) -> dict:
    yc = tra_cuu(conn, ma)
    if yc is None:
        raise LoiNghiepVu("Mã tra cứu không đúng", "CT-06")
    hd = yc["hop_dong"]
    if hd is None or hd["trang_thai"] not in ("Nhap", "ChoKy"):
        raise LoiNghiepVu("Yêu cầu chưa được chốt căn hoặc hợp đồng đã ký/đã hủy – không thể sửa thông tin Bên B", "CT-07")
    g = {k: (f.get(k) or "").strip() for k in ("ben_b_ho_ten", "ben_b_so_giay_to", "ben_b_ngay_cap", "ben_b_noi_cap", "ben_b_dia_chi")}
    loi = {}
    if len(g["ben_b_ho_ten"]) < 2:
        loi["ben_b_ho_ten"] = "Nhập họ tên đầy đủ"
    if not SO_GIAY_TO.match(g["ben_b_so_giay_to"]):
        loi["ben_b_so_giay_to"] = "CMND gồm 9 chữ số hoặc CCCD gồm 12 chữ số (giữ nguyên số 0 ở đầu)"
    nc = _ngay(g["ben_b_ngay_cap"])
    if not nc:
        loi["ben_b_ngay_cap"] = "Chọn ngày cấp"
    elif nc > date.today():
        loi["ben_b_ngay_cap"] = "Ngày cấp không được sau hôm nay"
    if not g["ben_b_noi_cap"]:
        loi["ben_b_noi_cap"] = "Nhập nơi cấp"
    if len(g["ben_b_dia_chi"]) < 5:
        loi["ben_b_dia_chi"] = "Nhập địa chỉ thường trú"
    if loi:
        raise LoiNhapLieu(loi)
    conn.execute("BEGIN IMMEDIATE")
    try:
        n = conn.execute("""UPDATE hop_dong SET ben_b_ho_ten=?, ben_b_so_giay_to=?, ben_b_ngay_cap=?, ben_b_noi_cap=?, ben_b_dia_chi=?,
                            trang_thai='ChoKy' WHERE id=? AND trang_thai IN ('Nhap','ChoKy')""",
                         (g["ben_b_ho_ten"], g["ben_b_so_giay_to"], g["ben_b_ngay_cap"], g["ben_b_noi_cap"], g["ben_b_dia_chi"], hd["id"])).rowcount
        if n != 1:
            raise LoiNghiepVu("Hợp đồng vừa được ký hoặc hủy – không thể sửa thông tin Bên B", "CT-07")
        conn.execute("UPDATE yeu_cau_thue SET trang_thai='ChoKy' WHERE id=?", (yc["id"],))
        ghi_lich_su(conn, hd["id"], "BenB", hd["trang_thai"], "ChoKy",
                    "Khách điền thông tin Bên B" if hd["trang_thai"] == "Nhap" else "Khách sửa thông tin Bên B")
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return tra_cuu(conn, ma)


# ----------------------------------------------------------------- Hợp đồng
def lay_hop_dong(conn: sqlite3.Connection, hd_id: int) -> dict | None:
    hd = conn.execute("""SELECT h.*, c.ma_can_ho, c.so_can_ho, c.toa_nha, c.dien_tich, c.loai, c.tien_nghi, k.ma_khach,
                         t.ten AS ten_toa FROM hop_dong h JOIN can_ho c ON c.id=h.can_ho_id JOIN toa_nha t ON t.ma=c.toa_nha
                         LEFT JOIN khach_thue k ON k.id=h.khach_thue_id WHERE h.id=?""", (hd_id,)).fetchone()
    if hd is None:
        return None
    kq = dict(hd)
    kq["phi"] = [dict(r) for r in conn.execute("SELECT * FROM phi_hop_dong WHERE hop_dong_id=? ORDER BY id", (hd_id,))]
    kq["gia_han"] = [dict(r) for r in conn.execute("SELECT * FROM gia_han_hop_dong WHERE hop_dong_id=? ORDER BY tu_ngay", (hd_id,))]
    # Ngày/nơi cấp bắt buộc ở biểu mẫu Bên B và hồ sơ thuê; dữ liệu nhập từ bộ dữ liệu mẫu có thể không có hai trường này
    kq["du_ben_b"] = all(kq[k] for k in ("ben_b_ho_ten", "ben_b_so_giay_to", "ben_b_dia_chi"))
    return kq


def xem_hop_dong(conn: sqlite3.Connection, tk, hd_id: int) -> dict:
    """Kiểm tra quyền phía máy chủ: quản lý trong phạm vi tòa nhà; khách thuê chỉ hợp đồng của mình."""
    hd = lay_hop_dong(conn, hd_id)
    if hd is None:
        raise KhongCoQuyen("Không tìm thấy hợp đồng")
    if la_quan_ly(tk) and trong_pham_vi(tk, hd["toa_nha"]):
        return hd
    if la_khach(tk) and hd["khach_thue_id"] == tk["khach_thue_id"] and hd["trang_thai"] in ("HieuLuc", "DaKetThuc"):
        return hd
    raise KhongCoQuyen("Không có quyền xem hợp đồng này")


def danh_sach_hop_dong(conn: sqlite3.Connection, tk, trang_thai: str = "") -> list:
    if la_quan_ly(tk):
        dk, ts = sql_toa(tk)
    else:
        dk, ts = "h.khach_thue_id=? AND h.trang_thai IN ('HieuLuc','DaKetThuc')", [tk["khach_thue_id"]]
    sql = f"""SELECT h.*, c.ma_can_ho, c.toa_nha, COALESCE(k.ho_ten, h.ben_b_ho_ten) AS ten_khach FROM hop_dong h
              JOIN can_ho c ON c.id=h.can_ho_id LEFT JOIN khach_thue k ON k.id=h.khach_thue_id WHERE {dk}"""
    if trang_thai:
        sql += " AND h.trang_thai=?"; ts.append(trang_thai)
    return [dict(r) for r in conn.execute(sql + " ORDER BY CASE h.trang_thai WHEN 'ChoKy' THEN 0 WHEN 'Nhap' THEN 1 WHEN 'HieuLuc' THEN 2 ELSE 3 END, h.ngay_bat_dau DESC", ts)]


def _ma_khach_moi(conn) -> str:
    so = [int(r[0][3:]) for r in conn.execute("SELECT ma_khach FROM khach_thue WHERE ma_khach LIKE 'KT-%'") if r[0][3:].isdigit()]
    return f"KT-{(max(so) if so else 0) + 1:02d}"


def xac_nhan_da_ky(conn: sqlite3.Connection, tk, hd_id: int, ngay_ky: str) -> dict:
    """Người quản lý xác nhận hai bên đã ký. Kích hoạt hợp đồng, căn Đang thuê, tạo/liên kết khách và tài khoản.

    Trả về {'ten_dang_nhap', 'mat_khau_tam' (None nếu dùng lại tài khoản cũ), 'da_xac_nhan_truoc' (True nếu gọi lặp lại)}.
    """
    yeu_cau_quan_ly(tk)
    hd = xem_hop_dong(conn, tk, hd_id)
    if hd["trang_thai"] == "HieuLuc" and hd["ngay_ky"]:
        tkk = conn.execute("SELECT ten_dang_nhap FROM tai_khoan WHERE khach_thue_id=?", (hd["khach_thue_id"],)).fetchone()
        return {"ten_dang_nhap": tkk[0] if tkk else None, "mat_khau_tam": None, "da_xac_nhan_truoc": True}
    if hd["trang_thai"] != "ChoKy" or not hd["du_ben_b"]:
        raise LoiNghiepVu("Hợp đồng chưa đủ thông tin Bên B – chưa thể xác nhận ký", "CT-08")
    nk = _ngay(ngay_ky)
    if not nk:
        raise LoiNhapLieu({"ngay_ky": "Chọn ngày ký"})
    if nk > date.today():
        raise LoiNhapLieu({"ngay_ky": "Ngày ký không được sau hôm nay"})
    conn.execute("BEGIN IMMEDIATE")
    try:
        if conn.execute("SELECT trang_thai FROM hop_dong WHERE id=?", (hd_id,)).fetchone()[0] != "ChoKy":
            raise LoiNghiepVu("Hợp đồng vừa được xác nhận bởi người khác", "CT-09")
        kiem_tra_trung_thoi_gian(conn, hd["can_ho_id"], hd["ngay_bat_dau"], hd["ngay_ket_thuc"], bo_qua_hd=hd_id)
        kh = conn.execute("SELECT * FROM khach_thue WHERE so_giay_to=?", (hd["ben_b_so_giay_to"],)).fetchone()
        if kh is None:                    # khách đã có mã từ lúc đặt lịch (chưa có giấy tờ) → điền vào hồ sơ khách đó
            kh = conn.execute("""SELECT k.* FROM khach_thue k WHERE k.so_giay_to IS NULL AND k.id = COALESCE(?,
                                 (SELECT y.khach_thue_id FROM yeu_cau_thue y WHERE y.id=?))""",
                              (hd["khach_thue_id"], hd["yeu_cau_thue_id"])).fetchone()
            if kh is not None:
                conn.execute("UPDATE khach_thue SET so_giay_to=?, ngay_sinh=COALESCE(?, ngay_sinh), email=COALESCE(?, email) WHERE id=?",
                             (hd["ben_b_so_giay_to"], hd.get("ben_b_ngay_sinh"), hd.get("ben_b_email"), kh["id"]))
        if kh is None:
            kh_id = conn.execute("""INSERT INTO khach_thue(ma_khach, ho_ten, so_giay_to, ngay_cap, noi_cap, so_dien_thoai, dia_chi)
                                    VALUES (?,?,?,?,?,?,?)""",
                                 (_ma_khach_moi(conn), hd["ben_b_ho_ten"], hd["ben_b_so_giay_to"], hd["ben_b_ngay_cap"],
                                  hd["ben_b_noi_cap"], hd["ben_b_dien_thoai"], hd["ben_b_dia_chi"])).lastrowid
        else:
            kh_id = kh["id"]
            conn.execute("UPDATE khach_thue SET ho_ten=?, ngay_cap=?, noi_cap=?, so_dien_thoai=?, dia_chi=? WHERE id=?",
                         (hd["ben_b_ho_ten"], hd["ben_b_ngay_cap"], hd["ben_b_noi_cap"], hd["ben_b_dien_thoai"], hd["ben_b_dia_chi"], kh_id))
        conn.execute("""UPDATE hop_dong SET trang_thai='HieuLuc', khach_thue_id=?, ngay_ky=?, nguoi_xac_nhan_ky=?, thoi_diem_xac_nhan_ky=?
                        WHERE id=?""", (kh_id, nk.isoformat(), tk["id"], now(), hd_id))
        conn.execute("UPDATE can_ho SET trang_thai='DangThue' WHERE id=?", (hd["can_ho_id"],))
        conn.execute("UPDATE khach_thue SET trang_thai='DangThue' WHERE id=?", (kh_id,))
        conn.execute("UPDATE yeu_cau_thue SET trang_thai='DaKy' WHERE hop_dong_id=?", (hd_id,))
        # BUG-04: sau khi ký, link hồ sơ chỉ còn xem trang kết quả thêm 7 ngày – khách dùng tài khoản riêng
        conn.execute("""UPDATE ho_so_thue SET trang_thai='DaXacNhanKy', het_han_truy_cap=strftime('%Y-%m-%dT%H:%M:%S','now','localtime','+7 days')
                        WHERE hop_dong_id=?""", (hd_id,))
        ghi_lich_su(conn, hd_id, "KichHoat", "ChoKy", "HieuLuc", f"Hai bên đã ký ngày {nk:%d/%m/%Y}", tk["id"])
        tkk = conn.execute("SELECT * FROM tai_khoan WHERE khach_thue_id=?", (kh_id,)).fetchone()
        mat_khau_tam = None
        if tkk is None:
            ma = conn.execute("SELECT ma_khach FROM khach_thue WHERE id=?", (kh_id,)).fetchone()[0]
            ten = ma.lower().replace("-", "")
            while conn.execute("SELECT 1 FROM tai_khoan WHERE ten_dang_nhap=?", (ten,)).fetchone():
                ten += "a"
            mat_khau_tam = "".join(secrets.choice(_KY_TU_MA) for _ in range(4)) + "-" + "".join(secrets.choice(_KY_TU_MA) for _ in range(4))
            conn.execute("""INSERT INTO tai_khoan(ten_dang_nhap, mat_khau_ma_hoa, vai_tro, khach_thue_id, phai_doi_mat_khau)
                            VALUES (?, ?, 'KhachThue', ?, 1)""", (ten, generate_password_hash(mat_khau_tam), kh_id))
        else:
            ten = tkk["ten_dang_nhap"]
            conn.execute("UPDATE tai_khoan SET trang_thai=1 WHERE id=?", (tkk["id"],))
        conn.execute("COMMIT")
    except sqlite3.IntegrityError as e:
        conn.execute("ROLLBACK")
        raise LoiNghiepVu(f"Không thể kích hoạt hợp đồng: căn hộ đã có hợp đồng hiệu lực ({e})", "CT-04")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return {"ten_dang_nhap": ten, "mat_khau_tam": mat_khau_tam, "da_xac_nhan_truoc": False}


def gia_han(conn: sqlite3.Connection, tk, hd_id: int, den_ngay: str, gia_thue, ghi_chu: str = "") -> None:
    yeu_cau_quan_ly(tk)
    hd = xem_hop_dong(conn, tk, hd_id)
    if hd["trang_thai"] != "HieuLuc":
        raise LoiNghiepVu("Chỉ gia hạn hợp đồng đang hiệu lực", "CT-10")
    dn, gia = _ngay(den_ngay), _so(gia_thue)
    loi = {}
    if not dn or dn.isoformat() <= hd["ngay_ket_thuc"]:
        loi["den_ngay"] = "Ngày kết thúc mới phải sau ngày kết thúc hiện tại"
    if not gia or gia <= 0:
        loi["gia_thue"] = "Giá thuê phải lớn hơn 0"
    if loi:
        raise LoiNhapLieu(loi)
    conn.execute("BEGIN IMMEDIATE")
    try:
        tu = hd["ngay_ket_thuc"]
        kiem_tra_trung_thoi_gian(conn, hd["can_ho_id"], tu, dn.isoformat(), bo_qua_hd=hd_id)
        conn.execute("INSERT INTO gia_han_hop_dong(hop_dong_id, ngay_gia_han, tu_ngay, den_ngay, gia_thue, ghi_chu) VALUES (?,?,?,?,?,?)",
                     (hd_id, date.today().isoformat(), tu, dn.isoformat(), gia, (ghi_chu or "").strip() or None))
        conn.execute("UPDATE hop_dong SET ngay_ket_thuc=?, gia_thue=? WHERE id=?", (dn.isoformat(), gia, hd_id))
        ghi_lich_su(conn, hd_id, "GiaHan", "HieuLuc", "HieuLuc", (ghi_chu or "").strip() or f"Gia hạn, giá thuê {gia:,} đ".replace(",", "."),
                    tk["id"], kt_cu=tu, kt_moi=dn.isoformat())
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise


def doi_trang_thai_can(conn: sqlite3.Connection, tk, can_ho_id: int, trang_thai: str) -> None:
    """Người quản lý chuyển căn Trống ↔ Bảo trì (các trạng thái khác do luồng hợp đồng điều khiển)."""
    yeu_cau_quan_ly(tk)
    kiem_tra_can_ho(conn, tk, can_ho_id)
    if trang_thai not in ("Trong", "DangSuaChua"):
        raise LoiNghiepVu("Chỉ chuyển giữa Trống và Bảo trì", "CT-11")
    n = conn.execute("UPDATE can_ho SET trang_thai=? WHERE id=? AND trang_thai IN ('Trong','DangSuaChua')", (trang_thai, can_ho_id)).rowcount
    if n != 1:
        raise LoiNghiepVu("Căn đang giữ hoặc đang cho thuê – không đổi được", "CT-11")


def ghi_ket_thuc(conn: sqlite3.Connection, tk, hd: dict, ngay_iso: str, ly_do: str, can_sua_chua: bool, hoan: int) -> None:
    """Ghi biên bản kết thúc + chuyển trạng thái hợp đồng/căn/khách – gọi bên trong giao dịch đã mở."""
    conn.execute("""INSERT INTO ket_thuc_hop_dong(hop_dong_id, ngay_thuc_te, ly_do, can_sua_chua, tien_coc_hoan, nguoi_xac_nhan)
                    VALUES (?,?,?,?,?,?)""", (hd["id"], ngay_iso, ly_do, int(bool(can_sua_chua)), hoan, tk["id"]))
    conn.execute("UPDATE hop_dong SET trang_thai='DaKetThuc' WHERE id=?", (hd["id"],))
    conn.execute("UPDATE can_ho SET trang_thai=? WHERE id=?", ("DangSuaChua" if can_sua_chua else "Trong", hd["can_ho_id"]))
    conn.execute("""UPDATE khach_thue SET trang_thai='DaThue' WHERE id=? AND NOT EXISTS
                    (SELECT 1 FROM hop_dong h WHERE h.khach_thue_id=khach_thue.id AND h.trang_thai='HieuLuc')""", (hd["khach_thue_id"],))
    ghi_lich_su(conn, hd["id"], "KetThuc", "HieuLuc", "DaKetThuc", ly_do, tk["id"], kt_cu=hd["ngay_ket_thuc"], kt_moi=ngay_iso)


def ket_thuc_hop_dong(conn: sqlite3.Connection, tk, hd_id: int, ngay_thuc_te: str, ly_do: str, can_sua_chua: bool,
                      tien_coc_hoan) -> None:
    """UC-HD-04: lập biên bản kết thúc (ngày thực tế, lý do, tiền cọc hoàn), hợp đồng Đã kết thúc,
    căn trở lại Trống hoặc Bảo trì nếu cần sửa chữa. Tài khoản khách vẫn giữ để xem lịch sử, hóa đơn, công nợ."""
    yeu_cau_quan_ly(tk)
    hd = xem_hop_dong(conn, tk, hd_id)
    if hd["trang_thai"] != "HieuLuc":
        raise LoiNghiepVu("Chỉ kết thúc hợp đồng đang hiệu lực", "CT-12")
    loi = {}
    nt = _ngay(ngay_thuc_te)
    if not nt:
        loi["ngay_thuc_te"] = "Chọn ngày kết thúc thực tế"
    elif nt > date.today():
        loi["ngay_thuc_te"] = "Ngày kết thúc thực tế không được sau hôm nay"
    elif not hd["ngay_bat_dau"] <= nt.isoformat() <= hd["ngay_ket_thuc"]:
        loi["ngay_thuc_te"] = "Ngày kết thúc phải nằm trong thời hạn hợp đồng"
    if not (ly_do or "").strip():
        loi["ly_do"] = "Nhập lý do kết thúc"
    hoan = _so(tien_coc_hoan) if str(tien_coc_hoan or "").strip() else 0
    if hoan is None or not 0 <= hoan <= hd["tien_coc"]:
        loi["tien_coc_hoan"] = f"Tiền cọc hoàn từ 0 đến {hd['tien_coc']:,} đ".replace(",", ".")
    if loi:
        raise LoiNhapLieu(loi)
    conn.execute("BEGIN IMMEDIATE")
    try:
        ghi_ket_thuc(conn, tk, hd, nt.isoformat(), ly_do.strip(), can_sua_chua, hoan)
        conn.execute("COMMIT")
    except sqlite3.IntegrityError as e:
        conn.execute("ROLLBACK")
        raise LoiNghiepVu(f"Không thể kết thúc hợp đồng: {e}", "CT-12")
    except Exception:
        conn.execute("ROLLBACK")
        raise


def lich_su_hop_dong(conn: sqlite3.Connection, hd_id: int) -> list:
    return [dict(r) for r in conn.execute("""SELECT l.*, t.ten_dang_nhap FROM lich_su_hop_dong l
                                              LEFT JOIN tai_khoan t ON t.id=l.nguoi_thuc_hien WHERE l.hop_dong_id=? ORDER BY l.id""", (hd_id,))]
