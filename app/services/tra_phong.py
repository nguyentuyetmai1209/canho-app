"""Trả phòng và quyết toán tiền cọc (UC-HD-05).

Quy trình: kiểm tra phòng (biên bản từng hạng mục) → chốt chỉ số điện/nước → tính tiền phòng các ngày chưa lập hóa đơn
và điện nước phát sinh (dùng chung lõi `tinh_phi_ky`) → cộng công nợ hóa đơn đã phát hành → khấu trừ hư hỏng/thiếu
→ ra số tiền hoàn cho khách hoặc khách phải trả thêm → bàn giao (kết thúc hợp đồng, căn về Trống/Bảo trì).

Công thức (CSDL kiểm tra lại bằng CHECK):
    hoàn − trả thêm = cọc − công nợ hóa đơn − tiền phòng cuối − điện nước cuối − khấu trừ hư hỏng
Tiền cọc được cấn trừ vào hóa đơn còn nợ (thanh_toan phương thức CanTruCoc, nguồn QuyetToanCoc) sau khi đã trừ các khoản
cuối; hóa đơn nào cọc không đủ cấn trừ vẫn giữ công nợ để tiếp tục thu. Tiền phòng của kỳ đã lập hóa đơn không hoàn lại.
"""
import sqlite3
from datetime import date
from decimal import Decimal

from . import LoiNghiepVu, LoiNhapLieu, thong_bao
from .cho_thue import _ngay, _so, ghi_ket_thuc
from .finance import tong_hop, trang_thai_theo_so_tien
from .hoa_don_thang import chuan_chi_so, goi_y, phi_hop_dong
from .phan_quyen import yeu_cau_quan_ly
from .tinh_phi import LoiTinhPhi, tinh_phi_ky
from ..db import now

TINH_TRANG = {"Tot": "Tốt", "HuHong": "Hư hỏng", "Thieu": "Thiếu / mất"}
HANG_MUC_MAU = ("Cửa, khóa, chìa khóa", "Tường, sàn, trần", "Điện, đèn, ổ cắm", "Thiết bị vệ sinh, nước",
                "Điều hòa, bình nóng lạnh", "Nội thất (giường, tủ, bàn ghế)")


def _ky(d: date) -> str:
    return f"{d.month:02d}/{d.year}"


def _thang_sau(d: date) -> date:
    return date(d.year + (d.month == 12), 1 if d.month == 12 else d.month + 1, 1)


def _cuoi_thang(d: date) -> date:
    return date.fromordinal(_thang_sau(d).toordinal() - 1)


def khoi_tao(conn: sqlite3.Connection, tk, hd_id: int) -> dict:
    """Dữ liệu mặc định cho biểu mẫu trả phòng: chỉ số đầu (từ hóa đơn gần nhất), hóa đơn còn nợ, kỳ đã lập."""
    yeu_cau_quan_ly(tk)
    gy = goi_y(conn, tk, hd_id)
    hd = gy["hop_dong"]
    ky_cuoi = conn.execute("""SELECT ky FROM hoa_don WHERE hop_dong_id=? ORDER BY substr(ky,4)||substr(ky,1,2) DESC LIMIT 1""",
                           (hd_id,)).fetchone()
    con_no = [dict(r) for r in conn.execute("""
        SELECT id, ma_hoa_don, ky, han_thanh_toan, tong_tien,
               tong_tien - COALESCE((SELECT SUM(so_tien) FROM thanh_toan t WHERE t.hoa_don_id=hoa_don.id), 0) AS con_no
        FROM hoa_don WHERE hop_dong_id=? AND trang_thai_phat_hanh='DaPhatHanh' AND trang_thai!='DaThanhToan'
        ORDER BY han_thanh_toan, id""", (hd_id,))]
    nhap = conn.execute("SELECT ma_hoa_don FROM hoa_don WHERE hop_dong_id=? AND trang_thai_phat_hanh='Nhap'", (hd_id,)).fetchall()
    phi = phi_hop_dong(hd)
    return {"hop_dong": hd, "chi_so_dien_dau": gy["chi_so_dau"], "chi_so_nuoc_dau": gy["chi_so_nuoc_dau"],
            "don_gia_dien": phi["dien"], "don_gia_nuoc": phi["nuoc"], "co_nuoc": phi["nuoc"] > 0,
            "ky_cuoi": ky_cuoi[0] if ky_cuoi else None, "hoa_don_no": con_no,
            "hoa_don_nhap": [r[0] for r in nhap]}


def _hang_muc(f) -> tuple[list, dict]:
    """Đọc các dòng biên bản kiểm tra từ form (danh sách song song). Bỏ dòng để trống tên."""
    ds, loi = [], {}
    ten = f.getlist("hang_muc") if hasattr(f, "getlist") else f.get("hang_muc", [])
    tt = f.getlist("tinh_trang") if hasattr(f, "getlist") else f.get("tinh_trang", [])
    cp = f.getlist("chi_phi") if hasattr(f, "getlist") else f.get("chi_phi", [])
    gc = f.getlist("ghi_chu_hm") if hasattr(f, "getlist") else f.get("ghi_chu_hm", [])
    for i, t in enumerate(ten):
        t = (t or "").strip()
        if not t:
            continue
        tinh_trang = tt[i] if i < len(tt) else "Tot"
        chi_phi_s = str(cp[i] if i < len(cp) else "").strip() or "0"
        chi_phi = _so(chi_phi_s)
        if tinh_trang not in TINH_TRANG:
            loi[f"hang_muc_{i}"] = f"Tình trạng của “{t}” không hợp lệ"
        elif chi_phi is None or chi_phi < 0:
            loi[f"hang_muc_{i}"] = f"Chi phí của “{t}” phải là số nguyên VNĐ không âm"
        elif tinh_trang == "Tot" and chi_phi:
            loi[f"hang_muc_{i}"] = f"“{t}” ở tình trạng Tốt thì không khấu trừ"
        elif tinh_trang != "Tot" and not chi_phi and not (gc[i] if i < len(gc) else "").strip():
            loi[f"hang_muc_{i}"] = f"“{t}” hư hỏng/thiếu: nhập chi phí khấu trừ hoặc ghi chú lý do miễn"
        ds.append({"hang_muc": t[:120], "tinh_trang": tinh_trang, "chi_phi": chi_phi or 0,
                   "ghi_chu": ((gc[i] if i < len(gc) else "") or "").strip()[:300] or None})
    return ds, loi


def tinh_quyet_toan(conn: sqlite3.Connection, tk, hd_id: int, f) -> dict:
    """Bảng quyết toán (chưa ghi). Ném LoiNhapLieu nếu dữ liệu sai, LoiNghiepVu nếu chưa đủ điều kiện."""
    kt = khoi_tao(conn, tk, hd_id)
    hd = kt["hop_dong"]
    if hd["trang_thai"] != "HieuLuc":
        raise LoiNghiepVu("Chỉ quyết toán trả phòng cho hợp đồng đang hiệu lực", "TP-01")
    if kt["hoa_don_nhap"]:
        raise LoiNghiepVu("Còn hóa đơn nháp " + ", ".join(kt["hoa_don_nhap"]) + " – phát hành hoặc xóa trước khi quyết toán", "TP-02")
    if hd.get("trang_thai_coc") == "ChuaThu" and hd["tien_coc"] > 0:
        raise LoiNghiepVu("Hợp đồng chưa ghi nhận thu cọc – ghi nhận thu cọc trước khi quyết toán", "TP-03")
    loi = {}
    ngay = _ngay(f.get("ngay_tra_phong", ""))
    if not ngay:
        loi["ngay_tra_phong"] = "Chọn ngày trả phòng"
    elif ngay > date.today():
        loi["ngay_tra_phong"] = "Ngày trả phòng không được sau hôm nay"
    elif not hd["ngay_bat_dau"] <= ngay.isoformat() <= hd["ngay_ket_thuc"]:
        loi["ngay_tra_phong"] = "Ngày trả phòng phải nằm trong thời hạn hợp đồng"
    dien_dau, dien_chot = chuan_chi_so(f.get("chi_so_dien_dau")), chuan_chi_so(f.get("chi_so_dien_chot"))
    if dien_dau is None:
        loi["chi_so_dien_dau"] = "Chỉ số điện lần lập hóa đơn trước phải là số không âm"
    if dien_chot is None:
        loi["chi_so_dien_chot"] = "Chỉ số điện chốt phải là số không âm (ví dụ 1310 hoặc 1310.5)"
    elif dien_dau is not None and Decimal(dien_chot) < Decimal(dien_dau):
        loi["chi_so_dien_chot"] = "Chỉ số chốt không được nhỏ hơn chỉ số lần trước"
    nuoc_dau = nuoc_chot = "0"
    if kt["co_nuoc"]:
        nuoc_dau, nuoc_chot = chuan_chi_so(f.get("chi_so_nuoc_dau")), chuan_chi_so(f.get("chi_so_nuoc_chot"))
        if nuoc_dau is None:
            loi["chi_so_nuoc_dau"] = "Chỉ số nước lần trước phải là số không âm"
        if nuoc_chot is None:
            loi["chi_so_nuoc_chot"] = "Chỉ số nước chốt phải là số không âm"
        elif nuoc_dau is not None and Decimal(nuoc_chot) < Decimal(nuoc_dau):
            loi["chi_so_nuoc_chot"] = "Chỉ số nước chốt không được nhỏ hơn lần trước"
    hang_muc, loi_hm = _hang_muc(f)
    loi.update(loi_hm)
    if loi:
        raise LoiNhapLieu(loi)

    phi = phi_hop_dong(hd)
    # Ngày chưa lập hóa đơn: từ đầu tháng sau kỳ đã lập gần nhất (hoặc ngày bắt đầu hợp đồng) tới ngày trả phòng.
    bd = date.fromisoformat(hd["ngay_bat_dau"])
    if kt["ky_cuoi"]:
        th, nam = map(int, kt["ky_cuoi"].split("/"))
        bd = max(bd, _thang_sau(date(nam, th, 1)))
    dong_phong, tien_phong, so_ngay = [], 0, 0
    try:
        m = bd
        while m <= ngay:
            den = min(_cuoi_thang(m), ngay)
            kq = tinh_phi_ky(ky=_ky(m), dien_cu="0", dien_moi="0", nuoc_cu="0", nuoc_moi="0", don_gia_dien=str(phi["dien"]),
                             don_gia_nuoc=str(phi["nuoc"]), gia_thue=str(hd["gia_thue"]), phi_dich_vu=str(phi["dich_vu"]),
                             tu_ngay=m.isoformat(), den_ngay=den.isoformat())
            tien = kq["khoan"]["TienThue"] + kq["khoan"]["DichVuKhac"]
            dong_phong.append({"ky": kq["ky"], "tu": kq["tu_ngay"], "den": kq["den_ngay"], "so_ngay": kq["so_ngay_thue"],
                               "so_ngay_thang": kq["so_ngay_thang"], "tien_thue": kq["khoan"]["TienThue"],
                               "dich_vu": kq["khoan"]["DichVuKhac"], "tien": tien})
            tien_phong += tien
            so_ngay += kq["so_ngay_thue"]
            m = _thang_sau(m)
        dn = tinh_phi_ky(ky=_ky(ngay), dien_cu=dien_dau, dien_moi=dien_chot, nuoc_cu=nuoc_dau, nuoc_moi=nuoc_chot,
                         don_gia_dien=str(phi["dien"]), don_gia_nuoc=str(phi["nuoc"]), gia_thue=str(hd["gia_thue"]),
                         phi_dich_vu="0", tu_ngay=ngay.isoformat(), den_ngay=ngay.isoformat())
    except LoiTinhPhi as e:
        raise LoiNhapLieu({"chi_so_dien_chot": str(e)})
    tien_dien, tien_nuoc = dn["khoan"]["Dien"], dn["khoan"]["Nuoc"]
    cong_no = sum(h["con_no"] for h in kt["hoa_don_no"])
    khau_tru = sum(h["chi_phi"] for h in hang_muc)
    tien_coc = hd["tien_coc"]
    rong = tien_coc - cong_no - tien_phong - (tien_dien + tien_nuoc) - khau_tru

    # Cấn trừ cọc: trước hết cho các khoản cuối kỳ, phần còn lại cho hóa đơn còn nợ theo hạn thanh toán.
    con_lai = max(0, tien_coc - tien_phong - tien_dien - tien_nuoc - khau_tru)
    can_tru = []
    for h in kt["hoa_don_no"]:
        if con_lai <= 0:
            break
        so = min(con_lai, h["con_no"])
        can_tru.append({"hoa_don_id": h["id"], "ma_hoa_don": h["ma_hoa_don"], "so_tien": so, "con_no": h["con_no"]})
        con_lai -= so
    return {
        "hop_dong": hd, "ngay_tra_phong": ngay.isoformat(), "ky_cuoi": kt["ky_cuoi"],
        "chi_so_dien_dau": dien_dau, "chi_so_dien_chot": dien_chot, "kwh": dn["dien_tieu_thu"], "don_gia_dien": phi["dien"],
        "co_nuoc": kt["co_nuoc"], "chi_so_nuoc_dau": nuoc_dau if kt["co_nuoc"] else None,
        "chi_so_nuoc_chot": nuoc_chot if kt["co_nuoc"] else None, "m3": dn["nuoc_tieu_thu"], "don_gia_nuoc": phi["nuoc"],
        "dong_phong": dong_phong, "so_ngay_chua_tinh": so_ngay, "tien_phong_cuoi": tien_phong,
        "tien_dien": tien_dien, "tien_nuoc": tien_nuoc, "tien_dien_nuoc_cuoi": tien_dien + tien_nuoc,
        "hoa_don_no": kt["hoa_don_no"], "cong_no_hoa_don": cong_no, "can_tru": can_tru,
        "hang_muc": hang_muc, "khau_tru_hu_hong": khau_tru, "tien_coc": tien_coc,
        "tien_hoan": max(rong, 0), "khach_tra_them": max(-rong, 0),
        "can_sua_chua": f.get("can_sua_chua") == "1" or any(h["tinh_trang"] != "Tot" for h in hang_muc),
        "ghi_chu": (f.get("ghi_chu") or "").strip(),
    }


def lap_quyet_toan(conn: sqlite3.Connection, tk, hd_id: int, f) -> dict:
    """Ghi quyết toán + biên bản kiểm tra + cấn trừ cọc vào hóa đơn + kết thúc hợp đồng, trong một giao dịch."""
    qt = tinh_quyet_toan(conn, tk, hd_id, f)
    hd = qt["hop_dong"]
    ly_do = qt["ghi_chu"] or "Trả phòng, quyết toán cọc"
    conn.execute("BEGIN IMMEDIATE")
    try:
        # Đọc lại công nợ trong giao dịch: nếu vừa có thanh toán khác chen vào thì yêu cầu tính lại.
        for c in qt["can_tru"]:
            if tong_hop(conn, c["hoa_don_id"])["cong_no"] != c["con_no"]:
                raise LoiNghiepVu("Công nợ hóa đơn vừa thay đổi – vui lòng tính lại quyết toán", "TP-04")
        conn.execute("""INSERT INTO quyet_toan_tra_phong(hop_dong_id, ngay_tra_phong, chi_so_dien_chot, chi_so_nuoc_chot,
                        so_ngay_chua_tinh, tien_phong_cuoi, tien_dien_nuoc_cuoi, cong_no_hoa_don, khau_tru_hu_hong, tien_coc,
                        tien_hoan, khach_tra_them, ghi_chu, nguoi_lap, thoi_diem) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                     (hd_id, qt["ngay_tra_phong"], float(qt["chi_so_dien_chot"]),
                      float(qt["chi_so_nuoc_chot"]) if qt["co_nuoc"] else None, qt["so_ngay_chua_tinh"],
                      qt["tien_phong_cuoi"], qt["tien_dien_nuoc_cuoi"], qt["cong_no_hoa_don"], qt["khau_tru_hu_hong"],
                      qt["tien_coc"], qt["tien_hoan"], qt["khach_tra_them"], qt["ghi_chu"] or None, tk["id"], now()))
        for h in qt["hang_muc"]:
            conn.execute("INSERT INTO hang_muc_kiem_tra(hop_dong_id, hang_muc, tinh_trang, chi_phi, ghi_chu) VALUES (?,?,?,?,?)",
                         (hd_id, h["hang_muc"], h["tinh_trang"], h["chi_phi"], h["ghi_chu"]))
        for c in qt["can_tru"]:
            conn.execute("""INSERT INTO thanh_toan(hoa_don_id, ngay_thanh_toan, so_tien, phuong_thuc, ghi_chu, nguoi_ghi_nhan,
                            thoi_diem_ghi, nguon_xac_nhan) VALUES (?,?,?, 'CanTruCoc', ?, ?, ?, 'QuyetToanCoc')""",
                         (c["hoa_don_id"], qt["ngay_tra_phong"], c["so_tien"], f"Cấn trừ tiền cọc khi trả phòng {hd['ma_hop_dong']}",
                          tk["id"], now()))
            th = tong_hop(conn, c["hoa_don_id"])
            conn.execute("UPDATE hoa_don SET trang_thai=? WHERE id=?",
                         (trang_thai_theo_so_tien(th["phai_thu"], th["thuc_thu"]), c["hoa_don_id"]))
        ghi_ket_thuc(conn, tk, hd, qt["ngay_tra_phong"], ly_do, qt["can_sua_chua"], qt["tien_hoan"])
        vnd = lambda x: f"{x:,}".replace(",", ".") + " đ"
        if hd.get("khach_thue_id"):
            kh = conn.execute("SELECT ho_ten, email FROM khach_thue WHERE id=?", (hd["khach_thue_id"],)).fetchone()
            thong_bao.tao(conn, loai="HopDong", khach_thue_id=hd["khach_thue_id"], nguoi_nhan=kh["ho_ten"], dia_chi_nhan=kh["email"],
                          tieu_de=f"Quyết toán trả phòng hợp đồng {hd['ma_hop_dong']}",
                          noi_dung=(f"Ngày trả phòng {date.fromisoformat(qt['ngay_tra_phong']):%d/%m/%Y}. Tiền cọc {vnd(qt['tien_coc'])}; "
                                    f"tiền phòng {qt['so_ngay_chua_tinh']} ngày chưa tính {vnd(qt['tien_phong_cuoi'])}; "
                                    f"điện nước cuối {vnd(qt['tien_dien_nuoc_cuoi'])}; công nợ hóa đơn {vnd(qt['cong_no_hoa_don'])}; "
                                    f"khấu trừ hư hỏng {vnd(qt['khau_tru_hu_hong'])}. "
                                    + (f"Số tiền hoàn lại cho bạn: {vnd(qt['tien_hoan'])}." if qt["tien_hoan"] or not qt["khach_tra_them"]
                                       else f"Bạn cần thanh toán thêm: {vnd(qt['khach_tra_them'])}.")))
        conn.execute("COMMIT")
    except sqlite3.IntegrityError as e:
        conn.execute("ROLLBACK")
        raise LoiNghiepVu(f"Không thể lập quyết toán: {e}", "TP-05")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return qt


def xem_quyet_toan(conn: sqlite3.Connection, hd_id: int) -> dict | None:
    qt = conn.execute("""SELECT q.*, t.ten_dang_nhap FROM quyet_toan_tra_phong q JOIN tai_khoan t ON t.id=q.nguoi_lap
                         WHERE q.hop_dong_id=?""", (hd_id,)).fetchone()
    if not qt:
        return None
    d = dict(qt)
    d["hang_muc"] = [dict(r) for r in conn.execute("SELECT * FROM hang_muc_kiem_tra WHERE hop_dong_id=? ORDER BY id", (hd_id,))]
    d["can_tru"] = [dict(r) for r in conn.execute("""SELECT t.so_tien, hd.ma_hoa_don, hd.id AS hoa_don_id FROM thanh_toan t
                                                    JOIN hoa_don hd ON hd.id=t.hoa_don_id
                                                    WHERE hd.hop_dong_id=? AND t.nguon_xac_nhan='QuyetToanCoc' ORDER BY t.id""", (hd_id,))]
    return d
