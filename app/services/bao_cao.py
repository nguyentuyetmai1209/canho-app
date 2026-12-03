"""Tổng quan việc cần làm và dashboard báo cáo – tính trực tiếp từ dữ liệu, trong phạm vi tòa nhà của người quản lý."""
import sqlite3
from datetime import date, timedelta

from .dien_nuoc import ky_so
from .phan_quyen import ds_toa, sql_toa, yeu_cau_quan_ly

SAP_HET_HAN_NGAY = 60


def viec_can_lam(conn: sqlite3.Connection, tk) -> dict:
    yeu_cau_quan_ly(tk)
    hom_nay = date.today()
    dk, ts = sql_toa(tk)
    q = lambda sql, *a: [dict(r) for r in conn.execute(sql.format(dk=dk), (*ts, *a))]
    return {
        "hen_xem": q("""SELECT y.*, c.ma_can_ho FROM yeu_cau_thue y JOIN can_ho c ON c.id=y.can_ho_id
                        WHERE {dk} AND y.trang_thai IN ('ChoXacNhan','DaHenLich','DaXem','ChoCoc') ORDER BY COALESCE(y.lich_hen, y.thoi_gian_muon)"""),
        "cho_ky": q("""SELECT h.*, c.ma_can_ho FROM hop_dong h JOIN can_ho c ON c.id=h.can_ho_id
                       WHERE {dk} AND h.trang_thai IN ('Nhap','ChoKy') ORDER BY h.trang_thai DESC, h.id"""),
        "sap_het_han": q("""SELECT h.*, c.ma_can_ho, k.ho_ten FROM hop_dong h JOIN can_ho c ON c.id=h.can_ho_id
                            JOIN khach_thue k ON k.id=h.khach_thue_id
                            WHERE {dk} AND h.trang_thai='HieuLuc' AND h.ngay_ket_thuc <= ? ORDER BY h.ngay_ket_thuc""",
                         (hom_nay + timedelta(days=SAP_HET_HAN_NGAY)).isoformat()),
        "qua_han": q("""SELECT hd.*, c.ma_can_ho, hd.tong_tien - COALESCE((SELECT SUM(so_tien) FROM thanh_toan t WHERE t.hoa_don_id=hd.id),0) AS cong_no
                        FROM hoa_don hd JOIN hop_dong h ON h.id=hd.hop_dong_id JOIN can_ho c ON c.id=h.can_ho_id
                        WHERE {dk} AND hd.trang_thai!='DaThanhToan' AND hd.han_thanh_toan < ? ORDER BY hd.han_thanh_toan""",
                     hom_nay.isoformat()),
        "chuyen_khoan": q("""SELECT b.*, hd.ma_hoa_don, c.ma_can_ho FROM bao_chuyen_khoan b JOIN hoa_don hd ON hd.id=b.hoa_don_id
                             JOIN hop_dong h ON h.id=hd.hop_dong_id JOIN can_ho c ON c.id=h.can_ho_id
                             WHERE {dk} AND b.trang_thai='ChoXacNhan' ORDER BY b.id"""),
        "sua_chua": q("""SELECT y.*, c.ma_can_ho FROM yeu_cau_sua_chua y JOIN can_ho c ON c.id=y.can_ho_id
                         WHERE {dk} AND y.trang_thai NOT IN ('HoanThanh','TuChoi','DaHuy')
                         ORDER BY CASE y.muc_uu_tien WHEN 'Gap' THEN 0 ELSE 1 END, y.ngay_gui"""),
    }


def _thang(ky_s: int, lui: int) -> int:
    nam, thang = divmod(ky_s, 100)
    t = nam * 12 + thang - 1 - lui
    return (t // 12) * 100 + t % 12 + 1


def dashboard(conn: sqlite3.Connection, tk, toa: str = "", ky: str = "") -> dict:
    yeu_cau_quan_ly(tk)
    if toa and toa not in ds_toa(tk):
        toa = ""
    dk, ts = sql_toa(tk, toa=toa)
    if not ky:
        r = conn.execute(f"""SELECT MAX(substr(hd.ky,4)||substr(hd.ky,1,2)) FROM hoa_don hd JOIN hop_dong h ON h.id=hd.hop_dong_id
                             JOIN can_ho c ON c.id=h.can_ho_id WHERE {dk}""", ts).fetchone()[0]
        ky = f"{r[4:]}/{r[:4]}" if r else f"{date.today().month:02d}/{date.today().year}"
    s = ky_so(ky)
    thang_iso = f"{s // 100}-{s % 100:02d}"

    # Căn hộ: số liệu hiện tại (không phụ thuộc kỳ)
    dem = {k: 0 for k in ("Trong", "DangThue", "DangGiu", "DangSuaChua")}
    for r in conn.execute(f"SELECT c.trang_thai, COUNT(*) FROM can_ho c WHERE {dk} GROUP BY c.trang_thai", ts):
        dem[r[0]] = r[1]
    tong_can = sum(dem.values())

    # Tài chính theo kỳ
    hd_ky = conn.execute(f"""SELECT COALESCE(SUM(hd.tong_tien),0),
                             COALESCE(SUM((SELECT COALESCE(SUM(so_tien),0) FROM thanh_toan t WHERE t.hoa_don_id=hd.id)),0)
                             FROM hoa_don hd JOIN hop_dong h ON h.id=hd.hop_dong_id JOIN can_ho c ON c.id=h.can_ho_id
                             WHERE {dk} AND hd.ky=?""", (*ts, ky)).fetchone()
    thu_trong_thang = conn.execute(f"""SELECT COALESCE(SUM(t.so_tien),0) FROM thanh_toan t JOIN hoa_don hd ON hd.id=t.hoa_don_id
                                      JOIN hop_dong h ON h.id=hd.hop_dong_id JOIN can_ho c ON c.id=h.can_ho_id
                                      WHERE {dk} AND substr(t.ngay_thanh_toan,1,7)=?""", (*ts, thang_iso)).fetchone()[0]

    # Biểu đồ 6 tháng: hóa đơn theo kỳ và tiền thu theo tháng thanh toán. Kéo tới tháng có thanh toán gần nhất
    # (không quá hôm nay) để thấy tiền thu của hóa đơn kỳ đã chọn, vì hóa đơn kỳ N thường được thu ở tháng N+1.
    tt_cuoi = conn.execute(f"""SELECT MAX(substr(t.ngay_thanh_toan,1,4)||substr(t.ngay_thanh_toan,6,2)) FROM thanh_toan t
                               JOIN hoa_don hd ON hd.id=t.hoa_don_id JOIN hop_dong h ON h.id=hd.hop_dong_id
                               JOIN can_ho c ON c.id=h.can_ho_id WHERE {dk}""", ts).fetchone()[0]
    cuoi = max(s, min(int(tt_cuoi or 0), _thang(s, -1)))
    chuoi = []
    for lui in range(5, -1, -1):
        m = _thang(cuoi, lui)
        k = f"{m % 100:02d}/{m // 100}"
        p = conn.execute(f"""SELECT COALESCE(SUM(hd.tong_tien),0) FROM hoa_don hd JOIN hop_dong h ON h.id=hd.hop_dong_id
                             JOIN can_ho c ON c.id=h.can_ho_id WHERE {dk} AND hd.ky=?""", (*ts, k)).fetchone()[0]
        t = conn.execute(f"""SELECT COALESCE(SUM(t.so_tien),0) FROM thanh_toan t JOIN hoa_don hd ON hd.id=t.hoa_don_id
                             JOIN hop_dong h ON h.id=hd.hop_dong_id JOIN can_ho c ON c.id=h.can_ho_id
                             WHERE {dk} AND substr(t.ngay_thanh_toan,1,7)=?""", (*ts, f"{m // 100}-{m % 100:02d}")).fetchone()[0]
        chuoi.append({"ky": k, "hoa_don": p, "thuc_thu": t})

    cong_no = [dict(r) for r in conn.execute(f"""
        SELECT hd.id, hd.ma_hoa_don, hd.ky, hd.han_thanh_toan, hd.tong_tien, c.ma_can_ho, c.toa_nha, k.ho_ten,
               hd.tong_tien - COALESCE((SELECT SUM(so_tien) FROM thanh_toan t WHERE t.hoa_don_id=hd.id),0) AS cong_no
        FROM hoa_don hd JOIN hop_dong h ON h.id=hd.hop_dong_id JOIN can_ho c ON c.id=h.can_ho_id JOIN khach_thue k ON k.id=h.khach_thue_id
        WHERE {dk} AND hd.trang_thai!='DaThanhToan' ORDER BY hd.han_thanh_toan, c.ma_can_ho""", ts)]
    hom_nay = date.today().isoformat()
    for r in cong_no:
        r["qua_han"] = r["han_thanh_toan"] < hom_nay
    return {
        "toa": toa, "ky": ky, "ds_toa": ds_toa(tk), "hom_nay": date.today(),
        "dem": dem, "tong_can": tong_can,
        "lap_day": round(dem["DangThue"] * 100 / tong_can, 1) if tong_can else 0,
        "hoa_don_ky": hd_ky[0], "da_thu_ky": hd_ky[1], "cong_no_ky": hd_ky[0] - hd_ky[1],
        "thu_trong_thang": thu_trong_thang,
        "cong_no_tong": sum(r["cong_no"] for r in cong_no),
        "chuoi": chuoi, "bang_cong_no": cong_no,
        "pt": phan_tich(conn, tk, ky, toa),
    }


def tong_quan(conn: sqlite3.Connection, tk, thang: str = "") -> dict:
    """Trang tổng quan theo vai trò: thẻ số liệu, thực thu 12 tháng (năm nay so với năm trước), lịch hẹn trong tháng."""
    import calendar
    yeu_cau_quan_ly(tk)
    hom_nay = date.today()
    try:
        nam, th = (int(x) for x in thang.split("-")) if thang else (hom_nay.year, hom_nay.month)
        date(nam, th, 1)
    except ValueError:
        nam, th = hom_nay.year, hom_nay.month
    dk, ts = sql_toa(tk)
    mot = lambda sql, *a: conn.execute(sql.format(dk=dk), (*ts, *a)).fetchone()[0]

    tong_can = mot("SELECT COUNT(*) FROM can_ho c WHERE {dk}")
    dang_thue = mot("SELECT COUNT(*) FROM can_ho c WHERE {dk} AND c.trang_thai='DangThue'")
    the = {
        "tong_can": tong_can, "trong": mot("SELECT COUNT(*) FROM can_ho c WHERE {dk} AND c.trang_thai='Trong'"),
        "dang_thue": dang_thue, "lap_day": round(dang_thue * 100 / tong_can, 1) if tong_can else 0,
        "lich_cho": mot("""SELECT COUNT(*) FROM yeu_cau_thue y JOIN can_ho c ON c.id=y.can_ho_id
                           WHERE {dk} AND y.trang_thai IN ('ChoXacNhan','DaHenLich')"""),
        "sua_chua_mo": mot("""SELECT COUNT(*) FROM yeu_cau_sua_chua y JOIN can_ho c ON c.id=y.can_ho_id
                              WHERE {dk} AND y.trang_thai NOT IN ('HoanThanh','TuChoi','DaHuy')"""),
        "cong_no": mot("""SELECT COALESCE(SUM(hd.tong_tien - COALESCE((SELECT SUM(so_tien) FROM thanh_toan t WHERE t.hoa_don_id=hd.id),0)),0)
                          FROM hoa_don hd JOIN hop_dong h ON h.id=hd.hop_dong_id JOIN can_ho c ON c.id=h.can_ho_id
                          WHERE {dk} AND hd.trang_thai!='DaThanhToan' AND hd.trang_thai_phat_hanh='DaPhatHanh'"""),
        "qua_han": mot("""SELECT COUNT(*) FROM hoa_don hd JOIN hop_dong h ON h.id=hd.hop_dong_id JOIN can_ho c ON c.id=h.can_ho_id
                          WHERE {dk} AND hd.trang_thai!='DaThanhToan' AND hd.trang_thai_phat_hanh='DaPhatHanh'
                          AND hd.han_thanh_toan < ?""", hom_nay.isoformat()),
    }

    # Thực thu theo tháng thanh toán – năm nay và năm trước (12 điểm mỗi đường)
    thu = {}
    for r in conn.execute(f"""SELECT substr(t.ngay_thanh_toan,1,7), SUM(t.so_tien) FROM thanh_toan t
                              JOIN hoa_don hd ON hd.id=t.hoa_don_id JOIN hop_dong h ON h.id=hd.hop_dong_id
                              JOIN can_ho c ON c.id=h.can_ho_id
                              WHERE {dk} AND substr(t.ngay_thanh_toan,1,4) IN (?,?) GROUP BY 1""",
                          (*ts, str(hom_nay.year), str(hom_nay.year - 1))):
        thu[r[0]] = r[1]
    nam_nay = [thu.get(f"{hom_nay.year}-{m:02d}", 0) for m in range(1, 13)]
    nam_truoc = [thu.get(f"{hom_nay.year - 1}-{m:02d}", 0) for m in range(1, 13)]

    # Lịch tháng: lịch xem đã hẹn/đề xuất và hạn thanh toán hóa đơn
    su_kien = {}
    tien_to = f"{nam}-{th:02d}"
    for r in conn.execute(f"""SELECT y.id, COALESCE(y.lich_hen, y.thoi_gian_muon) AS luc, c.ma_can_ho, y.ho_ten, y.trang_thai
                              FROM yeu_cau_thue y JOIN can_ho c ON c.id=y.can_ho_id
                              WHERE {dk} AND y.trang_thai IN ('ChoXacNhan','DaHenLich')
                              AND substr(COALESCE(y.lich_hen, y.thoi_gian_muon),1,7)=?""", (*ts, tien_to)):
        su_kien.setdefault(int(r["luc"][8:10]), []).append(
            {"loai": "xem", "id": r["id"], "chu": f"{r['luc'][11:16]} xem {r['ma_can_ho']} · {r['ho_ten']}"})
    for r in conn.execute(f"""SELECT hd.id, hd.han_thanh_toan, hd.ma_hoa_don FROM hoa_don hd JOIN hop_dong h ON h.id=hd.hop_dong_id
                              JOIN can_ho c ON c.id=h.can_ho_id WHERE {dk} AND hd.trang_thai!='DaThanhToan'
                              AND hd.trang_thai_phat_hanh='DaPhatHanh' AND substr(hd.han_thanh_toan,1,7)=?""", (*ts, tien_to)):
        su_kien.setdefault(int(r["han_thanh_toan"][8:10]), []).append(
            {"loai": "han", "id": r["id"], "chu": f"Hạn {r['ma_hoa_don']}"})
    tuan = calendar.Calendar(firstweekday=0).monthdayscalendar(nam, th)
    truoc = date(nam - (th == 1), 12 if th == 1 else th - 1, 1)
    sau = date(nam + (th == 12), 1 if th == 12 else th + 1, 1)
    from . import thong_bao
    return {"the": the, "nam": hom_nay.year, "nam_nay": nam_nay, "nam_truoc": nam_truoc,
            "thang_nay": hom_nay.month, "lich": {"nam": nam, "thang": th, "tuan": tuan, "su_kien": su_kien,
            "la_hom_nay": (nam, th) == (hom_nay.year, hom_nay.month), "ngay": hom_nay.day,
            "truoc": truoc.strftime("%Y-%m"), "sau": sau.strftime("%Y-%m")},
            "thong_bao": thong_bao.cua_quan_ly(conn, tk)[:4]}


# ---------------------------------------------------------------- Phân tích kinh doanh (dashboard mở rộng)
def _ngay_thang(m: int) -> tuple[date, date]:
    import calendar
    nam, thang = divmod(m, 100)
    return date(nam, thang, 1), date(nam, thang, calendar.monthrange(nam, thang)[1])


def _du_kien(hop_dong: list, m: int, toa: str | None = None) -> int:
    """Doanh thu dự kiến tháng m = tiền thuê × số ngày hợp đồng có hiệu lực trong tháng / số ngày tháng."""
    dau, cuoi = _ngay_thang(m)
    so_ngay = (cuoi - dau).days + 1
    tong = 0
    for h in hop_dong:
        if toa and h["toa_nha"] != toa:
            continue
        tu = max(dau, date.fromisoformat(h["ngay_bat_dau"]))
        den = min(cuoi, date.fromisoformat(h["het"]))
        if tu <= den:
            tong += round(h["gia_thue"] * ((den - tu).days + 1) / so_ngay)
    return tong


def phan_tich(conn: sqlite3.Connection, tk, ky: str, toa: str = "") -> dict:
    """Dự kiến vs thực tế, dòng tiền thu – chi và so sánh giữa các tòa cho 6 tháng đến kỳ `ky` (MM/YYYY)."""
    yeu_cau_quan_ly(tk)
    if toa and toa not in ds_toa(tk):
        toa = ""
    dk, ts = sql_toa(tk, toa=toa)
    s = ky_so(ky)
    thang = [_thang(s, lui) for lui in range(5, -1, -1)]
    hop_dong = [dict(r) for r in conn.execute(f"""
        SELECT h.gia_thue, h.ngay_bat_dau, c.toa_nha,
               MIN(h.ngay_ket_thuc, COALESCE((SELECT k.ngay_thuc_te FROM ket_thuc_hop_dong k WHERE k.hop_dong_id=h.id), h.ngay_ket_thuc)) AS het
        FROM hop_dong h JOIN can_ho c ON c.id=h.can_ho_id WHERE {dk} AND h.trang_thai IN ('HieuLuc','DaKetThuc')""", ts)]

    def tong(sql, *a):
        return conn.execute(sql.format(dk=dk), (*ts, *a)).fetchone()[0] or 0

    THU = """SELECT SUM(t.so_tien) FROM thanh_toan t JOIN hoa_don hd ON hd.id=t.hoa_don_id JOIN hop_dong h ON h.id=hd.hop_dong_id
             JOIN can_ho c ON c.id=h.can_ho_id WHERE {dk} AND t.phuong_thuc!='CanTruCoc' AND substr(t.ngay_thanh_toan,1,7)=?"""
    HOA_DON = """SELECT SUM(hd.tong_tien) FROM hoa_don hd JOIN hop_dong h ON h.id=hd.hop_dong_id JOIN can_ho c ON c.id=h.can_ho_id
                 WHERE {dk} AND hd.trang_thai_phat_hanh='DaPhatHanh' AND hd.ky=?"""
    THU_COC = """SELECT SUM(h.tien_coc) FROM hop_dong h JOIN can_ho c ON c.id=h.can_ho_id
                 WHERE {dk} AND h.trang_thai_coc='DaThu' AND substr(h.ngay_thu_coc,1,7)=?"""
    CHI_SC = """SELECT SUM(y.chi_phi) FROM yeu_cau_sua_chua y JOIN can_ho c ON c.id=y.can_ho_id
                WHERE {dk} AND y.ben_chiu_chi_phi='ChuNha' AND y.chi_phi>0
                AND substr((SELECT MAX(l.thoi_diem) FROM lich_su_xu_ly l WHERE l.yeu_cau_id=y.id AND l.trang_thai_moi='ChoXacNhan'),1,7)=?"""
    HOAN_COC = """SELECT SUM(k.tien_coc_hoan) FROM ket_thuc_hop_dong k JOIN hop_dong h ON h.id=k.hop_dong_id
                  JOIN can_ho c ON c.id=h.can_ho_id WHERE {dk} AND substr(k.ngay_thuc_te,1,7)=?"""
    chuoi = []
    for m in thang:
        iso, k = f"{m // 100}-{m % 100:02d}", f"{m % 100:02d}/{m // 100}"
        thu, thu_coc = tong(THU, iso), tong(THU_COC, iso)
        chi_sc, hoan = tong(CHI_SC, iso), tong(HOAN_COC, iso)
        chuoi.append({"ky": k, "du_kien": _du_kien(hop_dong, m), "hoa_don": tong(HOA_DON, k), "thuc_thu": thu,
                      "thu_coc": thu_coc, "chi_sua_chua": chi_sc, "hoan_coc": hoan,
                      "dong_tien": thu + thu_coc - chi_sc - hoan})

    # So sánh giữa các tòa (kỳ đang xem + công nợ hiện tại)
    iso = f"{s // 100}-{s % 100:02d}"
    hom_nay = date.today().isoformat()
    so_sanh = []
    for t in ([toa] if toa else ds_toa(tk)):
        d1, t1 = sql_toa(tk, toa=t)
        q = lambda sql, *a: conn.execute(sql.format(dk=d1), (*t1, *a)).fetchone()[0] or 0
        tong_can = q("SELECT COUNT(*) FROM can_ho c WHERE {dk}")
        dang_thue = q("SELECT COUNT(*) FROM can_ho c WHERE {dk} AND c.trang_thai='DangThue'")
        thu = q(THU, iso)
        no = q("""SELECT SUM(hd.tong_tien - COALESCE((SELECT SUM(so_tien) FROM thanh_toan x WHERE x.hoa_don_id=hd.id),0))
                  FROM hoa_don hd JOIN hop_dong h ON h.id=hd.hop_dong_id JOIN can_ho c ON c.id=h.can_ho_id
                  WHERE {dk} AND hd.trang_thai_phat_hanh='DaPhatHanh' AND hd.trang_thai!='DaThanhToan'""")
        qua_han = q("""SELECT COUNT(*) FROM hoa_don hd JOIN hop_dong h ON h.id=hd.hop_dong_id JOIN can_ho c ON c.id=h.can_ho_id
                       WHERE {dk} AND hd.trang_thai_phat_hanh='DaPhatHanh' AND hd.trang_thai!='DaThanhToan' AND hd.han_thanh_toan<?""",
                    hom_nay)
        du_kien = _du_kien(hop_dong, s, t)
        so_sanh.append({"toa": t, "tong_can": tong_can, "dang_thue": dang_thue,
                        "lap_day": round(dang_thue * 100 / tong_can, 1) if tong_can else 0,
                        "du_kien": du_kien, "hoa_don": q(HOA_DON, ky), "thuc_thu": thu,
                        "ty_le_thu": round(thu * 100 / du_kien) if du_kien else None,
                        "cong_no": no, "qua_han": qua_han, "chi_sua_chua": q(CHI_SC, iso),
                        "thu_moi_can": round(thu / dang_thue) if dang_thue else 0})
    return {"chuoi": chuoi, "so_sanh": so_sanh,
            "tong": {k: sum(p[k] for p in chuoi) for k in ("du_kien", "hoa_don", "thuc_thu", "thu_coc", "chi_sua_chua",
                                                          "hoan_coc", "dong_tien")}}
