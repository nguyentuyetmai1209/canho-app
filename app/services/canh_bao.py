"""Cảnh báo tự động cho người quản lý và nhắc hạn thanh toán cho khách thuê.

Cảnh báo được tính trực tiếp từ dữ liệu (không lưu), xếp theo mức độ:
  - NghiemTrong: hóa đơn quá hạn, hợp đồng hết hạn trong 7 ngày, sửa chữa GẤP tồn đọng.
  - ChuY:        hóa đơn sắp đến hạn (≤ 3 ngày), hợp đồng hết hạn trong 30 ngày, sửa chữa tồn đọng,
                 lịch xem chưa xác nhận đã tới giờ, chuyển khoản chờ đối chiếu quá 1 ngày.
  - ThongTin:    lịch xem trong 48 giờ tới.
Nhắc khách (`nhac_hoa_don`) tạo thông báo loại HoaDon – mỗi hóa đơn một lần cho mốc "sắp đến hạn" và một lần
cho mốc "quá hạn"; chạy lại không sinh trùng. Chạy khi người quản lý mở trang Tổng quan và trong lệnh `nhac-han`.
"""
import sqlite3
from datetime import date, datetime, timedelta

from . import thong_bao
from .phan_quyen import sql_toa, yeu_cau_quan_ly

SAP_DEN_HAN_NGAY = 3
TON_DONG_NGAY = 3          # sửa chữa thường không cập nhật quá 3 ngày
TON_DONG_GAP_NGAY = 1      # sửa chữa gấp không cập nhật quá 1 ngày
LICH_XEM_GIO = 48
MUC = {"NghiemTrong": "Nghiêm trọng", "ChuY": "Cần chú ý", "ThongTin": "Thông tin"}
_THU_TU = {"NghiemTrong": 0, "ChuY": 1, "ThongTin": 2}
_CON_NO = "hd.tong_tien - COALESCE((SELECT SUM(t.so_tien) FROM thanh_toan t WHERE t.hoa_don_id=hd.id), 0)"


def _nhom(muc, ma, tieu_de, ds, link, mo_ta):
    return {"muc": muc, "ma": ma, "tieu_de": tieu_de, "so": len(ds), "ds": ds[:5], "link": link, "mo_ta": mo_ta}


def canh_bao(conn: sqlite3.Connection, tk, bay_gio: datetime | None = None) -> list:
    """Danh sách nhóm cảnh báo (chỉ nhóm có mục) trong phạm vi tòa, nghiêm trọng trước."""
    yeu_cau_quan_ly(tk)
    bay_gio = bay_gio or datetime.now()
    hom_nay = bay_gio.date()
    dk, ts = sql_toa(tk)
    q = lambda sql, *a: [dict(r) for r in conn.execute(sql.format(dk=dk), (*ts, *a))]

    hoa_don = q(f"""SELECT hd.id, hd.ma_hoa_don, hd.han_thanh_toan, c.ma_can_ho, k.ho_ten, {_CON_NO} AS con_no
                    FROM hoa_don hd JOIN hop_dong h ON h.id=hd.hop_dong_id JOIN can_ho c ON c.id=h.can_ho_id
                    JOIN khach_thue k ON k.id=h.khach_thue_id
                    WHERE {{dk}} AND hd.trang_thai_phat_hanh='DaPhatHanh' AND hd.trang_thai!='DaThanhToan'
                    AND hd.han_thanh_toan <= ? ORDER BY hd.han_thanh_toan""",
                (hom_nay + timedelta(days=SAP_DEN_HAN_NGAY)).isoformat())
    for h in hoa_don:
        h["con_ngay"] = (date.fromisoformat(h["han_thanh_toan"]) - hom_nay).days
        h["chu"] = (f"{h['ma_hoa_don']} · {h['ma_can_ho']} · {h['ho_ten']}",
                    f"quá hạn {-h['con_ngay']} ngày" if h["con_ngay"] < 0 else
                    ("đến hạn hôm nay" if h["con_ngay"] == 0 else f"còn {h['con_ngay']} ngày"))
        h["url"] = ("finance.chi_tiet", {"hd_id": h["id"]})
    qua_han = [h for h in hoa_don if h["con_ngay"] < 0]
    sap_han = [h for h in hoa_don if h["con_ngay"] >= 0]

    hop_dong = q("""SELECT h.id, h.ma_hop_dong, h.ngay_ket_thuc, c.ma_can_ho, k.ho_ten FROM hop_dong h
                    JOIN can_ho c ON c.id=h.can_ho_id JOIN khach_thue k ON k.id=h.khach_thue_id
                    WHERE {dk} AND h.trang_thai='HieuLuc' AND h.ngay_ket_thuc <= ? ORDER BY h.ngay_ket_thuc""",
                 (hom_nay + timedelta(days=30)).isoformat())
    for h in hop_dong:
        h["con_ngay"] = (date.fromisoformat(h["ngay_ket_thuc"]) - hom_nay).days
        h["chu"] = (f"{h['ma_hop_dong']} · {h['ma_can_ho']} · {h['ho_ten']}",
                    "đã quá ngày kết thúc" if h["con_ngay"] < 0 else f"còn {h['con_ngay']} ngày")
        h["url"] = ("quan_ly.chi_tiet_hop_dong", {"hd_id": h["id"]})

    sua_chua = q("""SELECT y.id, y.ma_yeu_cau, y.tieu_de, y.muc_uu_tien, y.trang_thai, c.ma_can_ho,
                           COALESCE((SELECT MAX(l.thoi_diem) FROM lich_su_xu_ly l WHERE l.yeu_cau_id=y.id), y.ngay_gui) AS cap_nhat
                    FROM yeu_cau_sua_chua y JOIN can_ho c ON c.id=y.can_ho_id
                    WHERE {dk} AND y.trang_thai IN ('ChoTiepNhan','DaTiepNhan','DangXuLy')""")
    ton_dong = []
    for y in sua_chua:
        cu = datetime.fromisoformat(y["cap_nhat"][:19])
        y["so_ngay"] = (bay_gio - cu).days
        nguong = TON_DONG_GAP_NGAY if y["muc_uu_tien"] == "Gap" else TON_DONG_NGAY
        if y["so_ngay"] >= nguong:
            y["chu"] = (f"{y['ma_can_ho']} · {y['tieu_de']}" + (" (GẤP)" if y["muc_uu_tien"] == "Gap" else ""),
                        f"{y['so_ngay']} ngày chưa cập nhật")
            y["url"] = ("repair.chi_tiet", {"yc_id": y["id"]})
            ton_dong.append(y)
    ton_dong.sort(key=lambda y: (y["muc_uu_tien"] != "Gap", -y["so_ngay"]))

    lich = q("""SELECT y.id, y.ho_ten, y.trang_thai, COALESCE(y.lich_hen, y.thoi_gian_muon) AS luc, c.ma_can_ho
                FROM yeu_cau_thue y JOIN can_ho c ON c.id=y.can_ho_id
                WHERE {dk} AND y.trang_thai IN ('ChoXacNhan','DaHenLich') AND COALESCE(y.lich_hen, y.thoi_gian_muon) IS NOT NULL
                ORDER BY luc""")
    sap_xem, lich_tre = [], []
    for y in lich:
        luc = datetime.fromisoformat(y["luc"][:16])
        y["url"] = ("quan_ly.chi_tiet_yeu_cau", {"yc_id": y["id"]})
        y["chu"] = (f"{y['ma_can_ho']} · {y['ho_ten']}", luc.strftime("%H:%M %d/%m"))
        if y["trang_thai"] == "ChoXacNhan" and luc <= bay_gio:
            lich_tre.append(y)
        elif bay_gio < luc <= bay_gio + timedelta(hours=LICH_XEM_GIO):
            if y["trang_thai"] == "ChoXacNhan":
                y["chu"] = (y["chu"][0], y["chu"][1] + " · chưa xác nhận")
            sap_xem.append(y)

    ck = q("""SELECT b.id, b.hoa_don_id, b.so_tien, b.thoi_diem_bao, hd.ma_hoa_don, c.ma_can_ho FROM bao_chuyen_khoan b
              JOIN hoa_don hd ON hd.id=b.hoa_don_id JOIN hop_dong h ON h.id=hd.hop_dong_id JOIN can_ho c ON c.id=h.can_ho_id
              WHERE {dk} AND b.trang_thai='ChoXacNhan' AND b.thoi_diem_bao < ? ORDER BY b.thoi_diem_bao""",
           (bay_gio - timedelta(days=1)).isoformat(timespec="seconds"))
    for b in ck:
        b["chu"] = (f"{b['ma_hoa_don']} · {b['ma_can_ho']}", f"báo lúc {b['thoi_diem_bao'][11:16]} {b['thoi_diem_bao'][8:10]}/{b['thoi_diem_bao'][5:7]}")
        b["url"] = ("finance.chi_tiet", {"hd_id": b["hoa_don_id"]})

    nhom = [
        _nhom("NghiemTrong", "qua_han", "Hóa đơn quá hạn", qua_han, ("finance.danh_sach", {"loc": "qua_han"}),
              "Đã nhắc khách tự động; cân nhắc gọi điện."),
        _nhom("NghiemTrong", "hd_7", "Hợp đồng hết hạn trong 7 ngày", [h for h in hop_dong if h["con_ngay"] <= 7],
              ("quan_ly.hop_dong", {"trang_thai": "HieuLuc"}), "Chốt gia hạn hoặc lịch trả phòng."),
        _nhom("NghiemTrong", "sc_gap", "Sửa chữa GẤP tồn đọng", [y for y in ton_dong if y["muc_uu_tien"] == "Gap"],
              ("repair.danh_sach", {}), f"Không cập nhật quá {TON_DONG_GAP_NGAY} ngày."),
        _nhom("ChuY", "sap_han", f"Hóa đơn sắp đến hạn ({SAP_DEN_HAN_NGAY} ngày)", sap_han,
              ("finance.danh_sach", {}), "Khách đã được nhắc qua thông báo."),
        _nhom("ChuY", "hd_30", "Hợp đồng hết hạn trong 30 ngày", [h for h in hop_dong if h["con_ngay"] > 7],
              ("quan_ly.hop_dong", {"trang_thai": "HieuLuc"}), "Hỏi ý định gia hạn của khách."),
        _nhom("ChuY", "sc_ton", "Sửa chữa tồn đọng", [y for y in ton_dong if y["muc_uu_tien"] != "Gap"],
              ("repair.danh_sach", {}), f"Không cập nhật quá {TON_DONG_NGAY} ngày."),
        _nhom("ChuY", "lich_tre", "Lịch xem chưa xác nhận đã tới giờ", lich_tre,
              ("quan_ly.yeu_cau_thue", {}), "Liên hệ khách để hẹn lại hoặc từ chối."),
        _nhom("ChuY", "ck_cho", "Chuyển khoản chờ đối chiếu quá 1 ngày", ck, ("finance.danh_sach", {}),
              "Đối chiếu sao kê và xác nhận."),
        _nhom("ThongTin", "sap_xem", f"Lịch xem trong {LICH_XEM_GIO} giờ tới", sap_xem,
              ("quan_ly.yeu_cau_thue", {}), "Chuẩn bị chìa khóa và người dẫn xem."),
    ]
    return sorted((n for n in nhom if n["so"]), key=lambda n: _THU_TU[n["muc"]])


def tieu_de_nhac(ma_hoa_don: str, moc: str) -> str:
    return f"Hóa đơn {ma_hoa_don} " + ("đã quá hạn thanh toán" if moc == "qua_han" else "sắp đến hạn thanh toán")


def nhac_hoa_don(conn: sqlite3.Connection, hom_nay: date | None = None, dk_toa: tuple = ("1", [])) -> list:
    """Tạo thông báo nhắc khách cho hóa đơn sắp đến hạn / đã quá hạn (mỗi mốc một lần). Trả [(mã, mốc, id)]."""
    hom_nay = hom_nay or date.today()
    dk, ts = dk_toa
    da_tao = []
    for h in conn.execute(f"""SELECT hd.id, hd.ma_hoa_don, hd.ky, hd.han_thanh_toan, {_CON_NO} AS con_no,
                                     h.khach_thue_id, k.ho_ten, k.email, c.ma_can_ho
                              FROM hoa_don hd JOIN hop_dong h ON h.id=hd.hop_dong_id JOIN can_ho c ON c.id=h.can_ho_id
                              JOIN khach_thue k ON k.id=h.khach_thue_id
                              WHERE {dk} AND hd.trang_thai_phat_hanh='DaPhatHanh' AND hd.trang_thai!='DaThanhToan'
                              AND hd.han_thanh_toan <= ?""",
                          (*ts, (hom_nay + timedelta(days=SAP_DEN_HAN_NGAY)).isoformat())).fetchall():
        if h["con_no"] <= 0:
            continue
        han = date.fromisoformat(h["han_thanh_toan"])
        moc = "qua_han" if han < hom_nay else "sap_han"
        td = tieu_de_nhac(h["ma_hoa_don"], moc)
        if conn.execute("SELECT 1 FROM thong_bao WHERE loai='HoaDon' AND hoa_don_id=? AND tieu_de=?",
                        (h["id"], td)).fetchone():
            continue
        con_no = f"{h['con_no']:,}".replace(",", ".")
        noi_dung = (f"Hóa đơn {h['ma_hoa_don']} kỳ {h['ky']} phòng {h['ma_can_ho']} còn {con_no} đ, "
                    + (f"đã quá hạn {(hom_nay - han).days} ngày (hạn {han.strftime('%d/%m/%Y')}). "
                       "Vui lòng thanh toán sớm hoặc liên hệ quản lý tòa nếu đã chuyển khoản."
                       if moc == "qua_han" else
                       f"hạn thanh toán {han.strftime('%d/%m/%Y')}. Bạn có thể quét mã QR trong trang hóa đơn để thanh toán."))
        tb_id = thong_bao.tao(conn, loai="HoaDon", hoa_don_id=h["id"], khach_thue_id=h["khach_thue_id"],
                              nguoi_nhan=h["ho_ten"], dia_chi_nhan=h["email"], tieu_de=td, noi_dung=noi_dung)
        da_tao.append((h["ma_hoa_don"], moc, tb_id))
    return da_tao
