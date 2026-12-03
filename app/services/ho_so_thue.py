"""Luồng thuê của bộ dữ liệu CNPM-PSE.G202: kết quả xem phòng → hồ sơ thuê (mã truy cập riêng) → đồng ý điều khoản
→ PDF hợp đồng (Chờ ký) → quản lý xác nhận đã ký (cho_thue.xac_nhan_da_ky) → khách Đang thuê, phòng Đã cho thuê.

Quy tắc:
- Chỉ kết quả “Đã xem – đồng ý thuê” mới mở hồ sơ. Lịch chưa xem, đã hủy hoặc khách không thuê không lập hợp đồng.
- Form hồ sơ chỉ mở được bằng mã truy cập ngẫu nhiên (~190 bit) gắn với đúng hồ sơ quản lý đã cho phép.
- Giá thuê, số tháng cọc, tiền cọc lấy từ dữ liệu phòng tại thời điểm lập hợp đồng và lưu trên hợp đồng.
- Gửi đồng ý nhiều lần không tạo trùng hợp đồng (ràng buộc duy nhất hop_dong.ho_so_thue_id).
- Trạng thái thu cọc tách riêng: đồng ý điều khoản hay xác nhận ký đều không tự ghi “đã thu cọc”.
"""
import calendar
import re
import secrets
import sqlite3
from datetime import date, timedelta

from . import KhongCoQuyen, LoiNghiepVu, LoiNhapLieu
from . import thong_bao
from .chinh_sach import SO_THANG_COC, THOI_HAN_TOI_DA_THANG, THOI_HAN_TOI_THIEU_THANG, dieu_kien_van_ban
from .cho_thue import SDT, SO_GIAY_TO, _ngay, _so, ghi_lich_su, kiem_tra_trung_thoi_gian, lay_hop_dong, xem_hop_dong
from .hop_dong_pdf import PHIEN_BAN_DIEU_KHOAN, ghi_pdf
from .phan_quyen import trong_pham_vi, yeu_cau_quan_ly
from ..db import now
from ..migrate import BEN_A_MAC_DINH

TRANG_THAI_HO_SO = {"ChoDien": "Chờ khách điền", "DaDien": "Đã điền – chờ đồng ý điều khoản", "DaDongY": "Đã đồng ý điều khoản",
                    "DaXacNhanKy": "Đã xác nhận ký", "DaHuy": "Đã hủy"}
TRANG_THAI_COC = {"ChuaThu": "Chưa thu cọc", "DaThu": "Đã thu cọc", None: "Chưa theo dõi"}
TRANG_THAI_DAT_COC = {"ChoChuyen": "Chờ khách chuyển cọc", "DaBaoChuyen": "Khách báo đã chuyển – chờ đối soát",
                      "DaNhan": "Đã nhận cọc", None: "—"}
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
DON_GIA_DIEN_MAC_DINH = 3_800


HAN_LINK_NGAY = 14            # BUG-04: link hồ sơ dùng được 14 ngày kể từ khi cấp
HAN_SAU_KY_NGAY = 7           # sau khi ký: còn xem trang kết quả 7 ngày, rồi khách dùng tài khoản riêng


def _sau(ngay: int) -> str:
    from datetime import datetime
    return (datetime.now() + timedelta(days=ngay)).isoformat(timespec="seconds")


def tinh_trang_link(hs) -> str:
    """'HopLe' | 'HetHan' | 'ThuHoi' cho một dòng ho_so_thue (BUG-04)."""
    from datetime import datetime
    if hs["thu_hoi_luc"] or hs["trang_thai"] == "DaHuy":
        return "ThuHoi"
    het = hs["het_han_truy_cap"]
    if not het:                                   # dữ liệu trước migration 6: tính từ ngày tạo
        het = (datetime.fromisoformat(hs["ngay_tao"].replace(" ", "T")) + timedelta(days=HAN_LINK_NGAY)).isoformat()
    return "HetHan" if datetime.now().isoformat(timespec="seconds") > het.replace(" ", "T") else "HopLe"


def han_link(hs) -> str:
    from datetime import datetime
    return hs["het_han_truy_cap"] or (datetime.fromisoformat(hs["ngay_tao"].replace(" ", "T"))
                                      + timedelta(days=HAN_LINK_NGAY)).isoformat(timespec="seconds")


def ma_tiep_theo(conn, bang: str, cot: str, tien_to: str, do_dai: int = 2) -> str:
    """KH09, LX09, HS09, HD09… – lấy số lớn nhất theo mẫu tiền tố + chữ số."""
    so = [int(r[0][len(tien_to):]) for r in conn.execute(f"SELECT {cot} FROM {bang} WHERE {cot} LIKE ?", (tien_to + "%",))
          if r[0] and r[0][len(tien_to):].isdigit()]
    return f"{tien_to}{(max(so) if so else 0) + 1:0{do_dai}d}"


def cong_thang(d: date, so_thang: int) -> date:
    thang = d.month - 1 + so_thang
    nam, thang = d.year + thang // 12, thang % 12 + 1
    return date(nam, thang, min(d.day, calendar.monthrange(nam, thang)[1]))


def ngay_ket_thuc(bat_dau: date, so_thang: int) -> date:
    return cong_thang(bat_dau, so_thang) - timedelta(days=1)


def thong_tin_phong(conn, can_ho_id: int) -> dict:
    ch = conn.execute("""SELECT c.*, t.ten AS ten_toa, t.dia_chi AS dia_chi_toa, lp.ten AS ten_loai
                         FROM can_ho c JOIN toa_nha t ON t.ma=c.toa_nha LEFT JOIN loai_phong lp ON lp.ma=c.ma_loai
                         WHERE c.id=?""", (can_ho_id,)).fetchone()
    kq = dict(ch)
    kq["so_thang_coc"] = kq["so_thang_coc"] or 1
    kq["tien_coc"] = kq["gia_niem_yet"] * kq["so_thang_coc"]
    kq["link_maps"] = thong_bao.link_maps(kq["dia_chi_toa"])
    return kq


# ----------------------------------------------------------------- Quản lý ghi kết quả xem phòng
KET_QUA_XEM = {"DaXem": "Đã xem – chờ khách trả lời", "DongYThue": "Đã xem – đồng ý thuê (chờ đặt cọc)", "KhongThue": "Đã xem – không thuê", "DaHuy": "Đã hủy"}


def ghi_ket_qua_xem(conn: sqlite3.Connection, tk, yc_id: int, ket_qua: str, ly_do: str = "", duong_dan_ho_so=None,
                    duong_dan_tra_cuu=None, ngan_hang: dict | None = None) -> int | None:
    """Quản lý ghi kết quả buổi xem.

    - "DaXem" (mặc định của luồng mới): đánh dấu đã xem → gửi khách thông báo hỏi có đồng ý thuê không; khách tự trả lời.
    - "DongYThue" / "KhongThue": quản lý ghi thay khi khách trả lời trực tiếp tại buổi xem.
    - "DaHuy": hủy lịch.
    Trả về id hồ sơ khi mở hồ sơ. `duong_dan_ho_so(ma_truy_cap)`, `duong_dan_tra_cuu(ma_tra_cuu)` tạo link trong thông báo.
    """
    from .cho_thue import _yeu_cau_trong_pham_vi, huy_yeu_cau
    yc = _yeu_cau_trong_pham_vi(conn, tk, yc_id)
    if ket_qua not in KET_QUA_XEM:
        raise LoiNhapLieu({"ket_qua": "Chọn kết quả xem phòng"})
    if ket_qua == "DaHuy":
        huy_yeu_cau(conn, tk, yc_id, ly_do or "Khách hủy lịch xem")
        return None
    if yc["trang_thai"] in ("ChoCoc", "DongYThue") and ket_qua == "DongYThue":
        return None                                                        # bấm lặp lại
    if ket_qua == "DaXem":
        if yc["trang_thai"] == "DaXem":
            return None                                                    # bấm lặp lại
        if yc["trang_thai"] != "DaHenLich":
            raise LoiNghiepVu("Chỉ đánh dấu đã xem cho lịch đã xác nhận", "CT-02")
        if yc["lich_hen"] and yc["lich_hen"][:16] > now()[:16]:
            raise LoiNghiepVu("Chưa tới giờ hẹn xem – đánh dấu đã xem sau buổi xem", "CT-02")
    elif yc["trang_thai"] not in ("DaHenLich", "DaXem"):
        raise LoiNghiepVu("Chỉ ghi kết quả cho lịch xem đã được xác nhận và chưa có kết quả", "CT-02")
    conn.execute("BEGIN IMMEDIATE")
    try:
        if conn.execute("SELECT trang_thai FROM yeu_cau_thue WHERE id=?", (yc_id,)).fetchone()[0] != yc["trang_thai"]:
            raise LoiNghiepVu("Lịch xem vừa được cập nhật bởi người khác", "CT-02")
        hs_id = None
        if ket_qua == "DaXem":
            conn.execute("UPDATE yeu_cau_thue SET trang_thai='DaXem', thoi_diem_da_xem=? WHERE id=?", (now(), yc_id))
            lien_ket = duong_dan_tra_cuu(yc["ma_tra_cuu"]) if duong_dan_tra_cuu else f"/tra-cuu/{yc['ma_tra_cuu']}"
            thong_bao.tao(conn, loai="LichXem", yeu_cau_thue_id=yc_id, khach_thue_id=yc["khach_thue_id"], nguoi_nhan=yc["ho_ten"],
                          dia_chi_nhan=yc["email"] or yc["so_dien_thoai"],
                          tieu_de=f"Bạn có đồng ý thuê phòng {yc['ma_can_ho']} không?",
                          noi_dung=(f"Cảm ơn bạn đã đến xem phòng {yc['ma_can_ho']}. Bạn có muốn thuê phòng này không?\n\n"
                                    f"{dieu_kien_van_ban(_gia(conn, yc))}\n\n"
                                    f"Bấm vào đường dẫn để xem lại phòng, điều kiện thuê và chọn “Đồng ý thuê” hoặc “Không thuê”: "
                                    f"{lien_ket} . Nếu đồng ý, trang sẽ hiện mã QR chuyển khoản tiền cọc; sau khi hệ thống ghi "
                                    "nhận tiền cọc, bạn nhận email mời điền thông tin làm hợp đồng."),
                          lien_ket=lien_ket, nguoi_tao=tk["id"])
        elif ket_qua == "KhongThue":
            _khong_thue(conn, yc_id, ly_do, tk["id"], khach_tu_tra_loi=False)
        else:
            _cho_coc(conn, yc, nguoi_ghi=tk["id"], khach_tu_tra_loi=False, duong_dan_tra_cuu=duong_dan_tra_cuu, ngan_hang=ngan_hang)
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return hs_id


def khach_tra_loi(conn: sqlite3.Connection, ma_tra_cuu: str, dong_y: bool, ly_do: str = "", dong_y_dieu_kien: bool = False,
                  duong_dan_tra_cuu=None, ngan_hang: dict | None = None) -> None:
    """Khách (không cần đăng nhập, xác thực bằng mã tra cứu) trả lời sau buổi xem.
    Đồng ý (phải tích đồng ý điều kiện thuê) → chờ đặt cọc: trang tra cứu hiện mã QR số tiền cọc + email hướng dẫn."""
    yc = conn.execute("""SELECT y.*, c.ma_can_ho FROM yeu_cau_thue y JOIN can_ho c ON c.id=y.can_ho_id
                         WHERE y.ma_tra_cuu=?""", (ma_tra_cuu,)).fetchone()
    if yc is None:
        raise LoiNghiepVu("Mã tra cứu không đúng", "CT-02")
    if yc["trang_thai"] in ("ChoCoc", "DongYThue") and dong_y:
        return None                                                        # bấm lặp lại
    if yc["trang_thai"] != "DaXem":
        raise LoiNghiepVu("Yêu cầu này không ở bước chờ bạn trả lời", "CT-02")
    if dong_y and not dong_y_dieu_kien:
        raise LoiNhapLieu({"dong_y_dieu_kien": "Hãy tích “Tôi đã đọc và đồng ý điều kiện thuê” trước khi bấm Đồng ý thuê"})
    conn.execute("BEGIN IMMEDIATE")
    try:
        if conn.execute("SELECT trang_thai FROM yeu_cau_thue WHERE id=?", (yc["id"],)).fetchone()[0] != "DaXem":
            raise LoiNghiepVu("Yêu cầu vừa được cập nhật – vui lòng tải lại trang", "CT-02")
        if dong_y:
            _cho_coc(conn, yc, nguoi_ghi=None, khach_tu_tra_loi=True, duong_dan_tra_cuu=duong_dan_tra_cuu, ngan_hang=ngan_hang)
        else:
            _khong_thue(conn, yc["id"], ly_do, None, khach_tu_tra_loi=True)
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise


def _gia(conn, yc) -> int:
    return conn.execute("SELECT gia_niem_yet FROM can_ho WHERE id=?", (yc["can_ho_id"],)).fetchone()[0]


def noi_dung_ck_coc(yc) -> str:
    """Nội dung chuyển khoản không dấu, ≤ 25 ký tự (giới hạn VietQR), đủ để đối soát sao kê."""
    return f"COC {yc['ma_lich'] or ('YC' + str(yc['id']))} {yc['ma_can_ho'].replace('-', '')}"[:25]


def _cho_coc(conn, yc, *, nguoi_ghi, khach_tu_tra_loi: bool, duong_dan_tra_cuu=None, ngan_hang: dict | None = None) -> None:
    """Khách đồng ý thuê + điều kiện thuê → chờ chuyển cọc. Gọi bên trong giao dịch đã mở."""
    if conn.execute("SELECT trang_thai FROM can_ho WHERE id=?", (yc["can_ho_id"],)).fetchone()[0] != "Trong":
        raise LoiNghiepVu("Phòng không còn trống – vui lòng liên hệ quản lý tòa để chọn phòng khác.", "CT-03")
    coc = _gia(conn, yc) * SO_THANG_COC
    nd = noi_dung_ck_coc(yc)
    conn.execute("""UPDATE yeu_cau_thue SET trang_thai='ChoCoc', thoi_diem_ket_qua=?, nguoi_ghi_ket_qua=?, khach_tu_tra_loi=?,
                    thoi_diem_dong_y_dieu_kien=?, tien_coc_dat=?, noi_dung_ck_coc=?, trang_thai_coc='ChoChuyen' WHERE id=?""",
                 (now(), nguoi_ghi, int(khach_tu_tra_loi), now(), coc, nd, yc["id"]))
    lien_ket = duong_dan_tra_cuu(yc["ma_tra_cuu"]) if duong_dan_tra_cuu else f"/tra-cuu/{yc['ma_tra_cuu']}"
    vnd = lambda x: f"{x:,}".replace(",", ".") + " đ"
    nh = ngan_hang or {}
    tk_nhan = (f"Ngân hàng {nh['ngan_hang']} · số tài khoản {nh['so_tai_khoan']} · chủ tài khoản {nh['chu_tai_khoan']}\n"
               if nh.get("so_tai_khoan") and not nh.get("demo") else "")
    thong_bao.tao(conn, loai="ThanhToan", yeu_cau_thue_id=yc["id"], khach_thue_id=yc["khach_thue_id"], nguoi_nhan=yc["ho_ten"],
                  dia_chi_nhan=yc["email"] or yc["so_dien_thoai"], tieu_de=f"Đặt cọc giữ phòng {yc['ma_can_ho']}",
                  noi_dung=(f"Cảm ơn bạn đã đồng ý thuê phòng {yc['ma_can_ho']}. Vui lòng chuyển tiền cọc {vnd(coc)} "
                            f"({SO_THANG_COC} tháng tiền thuê) để giữ phòng.\n{tk_nhan}Nội dung chuyển khoản: {nd}\n"
                            f"Mã QR có sẵn số tiền tại: {lien_ket}\n"
                            "Khi hệ thống ghi nhận tiền cọc, bạn sẽ nhận email mời điền thông tin làm hợp đồng."),
                  lien_ket=lien_ket, nguoi_tao=nguoi_ghi)


def khach_bao_chuyen_coc(conn: sqlite3.Connection, ma_tra_cuu: str) -> None:
    """Khách bấm “Tôi đã chuyển khoản” – chỉ là báo, quản lý đối soát sao kê rồi mới xác nhận."""
    n = conn.execute("""UPDATE yeu_cau_thue SET trang_thai_coc='DaBaoChuyen', thoi_diem_bao_coc=?
                        WHERE ma_tra_cuu=? AND trang_thai='ChoCoc' AND trang_thai_coc='ChoChuyen'""", (now(), ma_tra_cuu)).rowcount
    if n != 1:
        yc = conn.execute("SELECT trang_thai, trang_thai_coc FROM yeu_cau_thue WHERE ma_tra_cuu=?", (ma_tra_cuu,)).fetchone()
        if yc is None or yc["trang_thai"] != "ChoCoc":
            raise LoiNghiepVu("Yêu cầu này không ở bước đặt cọc", "COC-02")


def xac_nhan_nhan_coc(conn: sqlite3.Connection, tk, yc_id: int, ma_gd: str = "", duong_dan_ho_so=None) -> int:
    """Quản lý đối soát và xác nhận đã nhận tiền cọc → giữ phòng, mở hồ sơ, gửi email mời điền thông tin làm hợp đồng."""
    from .cho_thue import _yeu_cau_trong_pham_vi
    yeu_cau_quan_ly(tk)
    yc = _yeu_cau_trong_pham_vi(conn, tk, yc_id)
    if yc["trang_thai"] == "DongYThue" and yc["trang_thai_coc"] == "DaNhan":
        return conn.execute("SELECT id FROM ho_so_thue WHERE yeu_cau_thue_id=?", (yc_id,)).fetchone()[0]   # bấm lặp lại
    if yc["trang_thai"] != "ChoCoc":
        raise LoiNghiepVu("Yêu cầu không ở bước chờ đặt cọc", "COC-02")
    return _ghi_nhan_coc(conn, yc_id, tk["id"], ma_gd, duong_dan_ho_so)


def _ghi_nhan_coc(conn, yc_id: int, nguoi_id, ma_gd, duong_dan_ho_so) -> int:
    """Phần chung của quản lý xác nhận tay và ngân hàng báo tự động (nguoi_id=None)."""
    ma_gd = (ma_gd or "").strip()[:64] or None
    conn.execute("BEGIN IMMEDIATE")
    try:
        yc = _yeu_cau_day_du(conn, yc_id)
        if yc["trang_thai"] != "ChoCoc":
            raise LoiNghiepVu("Yêu cầu vừa được cập nhật bởi người khác", "COC-02")
        if conn.execute("UPDATE can_ho SET trang_thai='DangGiu' WHERE id=? AND trang_thai='Trong'", (yc["can_ho_id"],)).rowcount != 1:
            raise LoiNghiepVu("Phòng không còn trống (đã có khách khác giữ) – liên hệ khách để hoàn cọc hoặc đổi phòng", "CT-03")
        conn.execute("""UPDATE yeu_cau_thue SET trang_thai_coc='DaNhan', thoi_diem_nhan_coc=?, nguoi_nhan_coc=?, ma_gd_coc=COALESCE(?, ma_gd_coc)
                        WHERE id=?""", (now(), nguoi_id, ma_gd, yc_id))
        yc = _yeu_cau_day_du(conn, yc_id)
        hs_id = _mo_ho_so(conn, yc, nguoi_cho_phep=nguoi_id, nguoi_ghi=yc["nguoi_ghi_ket_qua"], duong_dan_ho_so=duong_dan_ho_so,
                          khach_tu_tra_loi=bool(yc["khach_tu_tra_loi"]), da_nhan_coc=True)
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return hs_id


def _yeu_cau_day_du(conn, yc_id: int):
    return conn.execute("""SELECT y.*, c.toa_nha, c.ma_can_ho, c.trang_thai AS trang_thai_can FROM yeu_cau_thue y
                           JOIN can_ho c ON c.id=y.can_ho_id WHERE y.id=?""", (yc_id,)).fetchone()


def _chuan_hoa_nd(s: str) -> str:
    """Ngân hàng hay bỏ dấu cách/đổi chữ hoa trong nội dung chuyển khoản → so khớp trên chữ và số."""
    return re.sub(r"[^A-Z0-9]", "", (s or "").upper())


def tu_dong_nhan_coc(conn: sqlite3.Connection, ma_gd: str, so_tien: int, noi_dung: str, duong_dan_ho_so=None) -> dict:
    """Ngân hàng báo có tiền vào (webhook). Khớp nội dung "COC LXnn Pxxxx" với yêu cầu đang chờ cọc:
    đủ tiền và phòng còn trống → ghi nhận cọc + mở hồ sơ + email mời điền hợp đồng, không cần quản lý bấm.
    Thiếu tiền / phòng đã có người giữ → chỉ đánh dấu "khách đã chuyển" để quản lý xử lý tay."""
    ma_gd = (ma_gd or "").strip()[:64]
    if not ma_gd:
        return {"ket_qua": "bo_qua", "ly_do": "Thiếu mã giao dịch"}
    cu = conn.execute("SELECT id, trang_thai_coc FROM yeu_cau_thue WHERE ma_gd_coc=?", (ma_gd,)).fetchone()
    if cu is not None:
        return {"ket_qua": "da_xu_ly", "yeu_cau_id": cu["id"]}            # ngân hàng gửi lặp lại cùng giao dịch
    nd = _chuan_hoa_nd(noi_dung)
    khop = [r for r in conn.execute("SELECT id, noi_dung_ck_coc, tien_coc_dat FROM yeu_cau_thue WHERE trang_thai='ChoCoc'")
            if r["noi_dung_ck_coc"] and _chuan_hoa_nd(r["noi_dung_ck_coc"]) in nd]
    if len(khop) != 1:
        return {"ket_qua": "khong_khop", "ly_do": "Không tìm thấy yêu cầu chờ cọc khớp nội dung" if not khop else "Khớp nhiều yêu cầu"}
    yc = khop[0]
    if so_tien < (yc["tien_coc_dat"] or 0):
        conn.execute("""UPDATE yeu_cau_thue SET trang_thai_coc='DaBaoChuyen', thoi_diem_bao_coc=COALESCE(thoi_diem_bao_coc, ?), ma_gd_coc=?
                        WHERE id=?""", (now(), ma_gd, yc["id"]))
        return {"ket_qua": "thieu_tien", "yeu_cau_id": yc["id"], "can": yc["tien_coc_dat"], "nhan": so_tien}
    try:
        hs_id = _ghi_nhan_coc(conn, yc["id"], None, ma_gd, duong_dan_ho_so)
    except LoiNghiepVu as e:
        conn.execute("""UPDATE yeu_cau_thue SET trang_thai_coc='DaBaoChuyen', thoi_diem_bao_coc=COALESCE(thoi_diem_bao_coc, ?), ma_gd_coc=?
                        WHERE id=? AND trang_thai='ChoCoc'""", (now(), ma_gd, yc["id"]))
        return {"ket_qua": "can_xu_ly_tay", "yeu_cau_id": yc["id"], "ly_do": e.thong_diep}
    return {"ket_qua": "da_nhan_coc", "yeu_cau_id": yc["id"], "ho_so_id": hs_id}


def _khong_thue(conn, yc_id, ly_do, nguoi_ghi, khach_tu_tra_loi: bool) -> None:
    conn.execute("""UPDATE yeu_cau_thue SET trang_thai='KhongThue', ly_do_huy=?, thoi_diem_ket_qua=?, nguoi_ghi_ket_qua=?,
                    khach_tu_tra_loi=? WHERE id=?""", ((ly_do or "").strip() or None, now(), nguoi_ghi, int(khach_tu_tra_loi), yc_id))


def _mo_ho_so(conn, yc, *, nguoi_cho_phep: int, nguoi_ghi, duong_dan_ho_so=None, khach_tu_tra_loi: bool = False,
              da_nhan_coc: bool = False) -> int:
    """Mở hồ sơ thuê + gửi link điền hồ sơ cho khách. Gọi bên trong giao dịch đã mở.
    da_nhan_coc=True: phòng vừa được giữ cho khách này (DangGiu) sau khi nhận cọc."""
    if conn.execute("SELECT trang_thai FROM can_ho WHERE id=?", (yc["can_ho_id"],)).fetchone()[0] != ("DangGiu" if da_nhan_coc else "Trong"):
        raise LoiNghiepVu("Phòng không còn trống – không mở hồ sơ thuê được. Vui lòng liên hệ quản lý tòa.", "CT-03")
    khach_id = yc["khach_thue_id"] or _tao_khach(conn, yc["ho_ten"], yc["so_dien_thoai"], yc["email"])
    ma_truy_cap = secrets.token_urlsafe(24)
    hs_id = conn.execute("""INSERT INTO ho_so_thue(ma_ho_so, yeu_cau_thue_id, khach_thue_id, can_ho_id, ma_truy_cap, ho_ten,
                            so_dien_thoai, email, nguoi_cho_phep, ngay_tao, het_han_truy_cap) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                         (ma_tiep_theo(conn, "ho_so_thue", "ma_ho_so", "HS"), yc["id"], khach_id, yc["can_ho_id"], ma_truy_cap,
                          yc["ho_ten"], yc["so_dien_thoai"], yc["email"], nguoi_cho_phep, now(), _sau(HAN_LINK_NGAY))).lastrowid
    conn.execute("""UPDATE yeu_cau_thue SET trang_thai='DongYThue', khach_thue_id=?, thoi_diem_ket_qua=?, nguoi_ghi_ket_qua=?,
                    khach_tu_tra_loi=? WHERE id=?""", (khach_id, now(), nguoi_ghi, int(khach_tu_tra_loi), yc["id"]))
    lien_ket = duong_dan_ho_so(ma_truy_cap) if duong_dan_ho_so else f"/ho-so/{ma_truy_cap}"
    thong_bao.tao(conn, loai="HoSo", yeu_cau_thue_id=yc["id"], khach_thue_id=khach_id, nguoi_nhan=yc["ho_ten"],
                  dia_chi_nhan=yc["email"] or yc["so_dien_thoai"], tieu_de=f"Mời điền hồ sơ thuê phòng {yc['ma_can_ho']}",
                  noi_dung=((f"Hệ thống đã ghi nhận tiền cọc {yc['tien_coc_dat']:,} đ giữ phòng {yc['ma_can_ho']}.".replace(",", ".")
                             if da_nhan_coc and yc["tien_coc_dat"] else f"Cảm ơn bạn đã đồng ý thuê phòng {yc['ma_can_ho']}.")
                            + f" Mời bạn điền thông tin làm hợp đồng (Bên B), đọc điều khoản và xác nhận tại đường dẫn riêng "
                              f"(hiệu lực {HAN_LINK_NGAY} ngày): {lien_ket}\nThời hạn thuê tối thiểu {THOI_HAN_TOI_THIEU_THANG} tháng."),
                  lien_ket=lien_ket, nguoi_tao=nguoi_ghi)
    return hs_id


def _tao_khach(conn, ho_ten, sdt, email) -> int:
    return conn.execute("INSERT INTO khach_thue(ma_khach, ho_ten, so_dien_thoai, email, trang_thai) VALUES (?,?,?,?, 'ChuaThue')",
                        (ma_tiep_theo(conn, "khach_thue", "ma_khach", "KH"), ho_ten, sdt, email)).lastrowid


class LinkHetHieuLuc(Exception):
    """Link hồ sơ hợp lệ về định dạng nhưng đã hết hạn hoặc bị thu hồi."""


def _ho_so_quan_ly(conn, tk, yc_id: int):
    from .cho_thue import _yeu_cau_trong_pham_vi
    _yeu_cau_trong_pham_vi(conn, tk, yc_id)                    # phạm vi tòa ở backend
    hs = conn.execute("SELECT * FROM ho_so_thue WHERE yeu_cau_thue_id=?", (yc_id,)).fetchone()
    if hs is None:
        raise LoiNghiepVu("Yêu cầu này chưa có hồ sơ thuê", "HS-01")
    if hs["trang_thai"] in ("DaXacNhanKy", "DaHuy"):
        raise LoiNghiepVu("Hồ sơ đã ký hoặc đã hủy – không cấp/thu hồi link nữa", "HS-04")
    return hs


def thu_hoi_link(conn: sqlite3.Connection, tk, yc_id: int) -> None:
    """Quản lý thu hồi link ngay (ví dụ gửi nhầm người). Khách không mở được nữa cho tới khi cấp lại."""
    hs = _ho_so_quan_ly(conn, tk, yc_id)
    conn.execute("UPDATE ho_so_thue SET thu_hoi_luc=?, nguoi_thu_hoi=? WHERE id=?", (now(), tk["id"], hs["id"]))


def cap_lai_link(conn: sqlite3.Connection, tk, yc_id: int, duong_dan_ho_so=None) -> str:
    """Cấp mã truy cập MỚI (mã cũ mất hiệu lực ngay), hạn mới, gửi thông báo kèm link. Trả về mã mới."""
    hs = _ho_so_quan_ly(conn, tk, yc_id)
    ma = secrets.token_urlsafe(24)
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute("""UPDATE ho_so_thue SET ma_truy_cap=?, het_han_truy_cap=?, thu_hoi_luc=NULL, nguoi_thu_hoi=NULL
                        WHERE id=?""", (ma, _sau(HAN_LINK_NGAY), hs["id"]))
        lien_ket = duong_dan_ho_so(ma) if duong_dan_ho_so else f"/ho-so/{ma}"
        phong = conn.execute("SELECT ma_can_ho FROM can_ho WHERE id=?", (hs["can_ho_id"],)).fetchone()[0]
        thong_bao.tao(conn, loai="HoSo", yeu_cau_thue_id=yc_id, khach_thue_id=hs["khach_thue_id"], nguoi_nhan=hs["ho_ten"],
                      dia_chi_nhan=hs["email"] or hs["so_dien_thoai"], tieu_de=f"Link hồ sơ thuê phòng {phong} (cấp lại)",
                      noi_dung=f"Link cũ đã hết hiệu lực. Link mới để điền hồ sơ thuê phòng {phong}, dùng trong "
                               f"{HAN_LINK_NGAY} ngày: {lien_ket}", lien_ket=lien_ket, nguoi_tao=tk["id"])
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return ma


# ----------------------------------------------------------------- Khách điền hồ sơ qua mã truy cập
def lay_ho_so(conn: sqlite3.Connection, ma_truy_cap: str, kiem_tra_han: bool = True) -> dict | None:
    """Hồ sơ theo mã truy cập. Link đã thu hồi/hết hạn → LinkHetHieuLuc (BUG-04); mã sai → None."""
    if not ma_truy_cap or not re.fullmatch(r"[A-Za-z0-9_-]{24,64}", ma_truy_cap):
        return None
    hs = conn.execute("""SELECT hs.*, y.ma_lich, y.ma_tra_cuu, y.lich_hen, k.ma_khach FROM ho_so_thue hs
                         JOIN yeu_cau_thue y ON y.id=hs.yeu_cau_thue_id JOIN khach_thue k ON k.id=hs.khach_thue_id
                         WHERE hs.ma_truy_cap=?""", (ma_truy_cap,)).fetchone()
    if hs is None:
        return None
    if kiem_tra_han and (tt := tinh_trang_link(hs)) != "HopLe":
        raise LinkHetHieuLuc("Đường dẫn hồ sơ đã bị thu hồi. Vui lòng liên hệ người quản lý để được cấp link mới."
                             if tt == "ThuHoi" else
                             "Đường dẫn hồ sơ đã hết hạn. Vui lòng liên hệ người quản lý để được cấp link mới.")
    kq = dict(hs)
    kq["phong"] = thong_tin_phong(conn, hs["can_ho_id"])
    kq["hop_dong"] = lay_hop_dong(conn, hs["hop_dong_id"]) if hs["hop_dong_id"] else None
    if kq["hop_dong"]:                       # đã lập hợp đồng: hiển thị giá/cọc đã chốt trên hợp đồng
        kq["phong"].update(gia_niem_yet=kq["hop_dong"]["gia_thue"], so_thang_coc=kq["hop_dong"]["so_thang_coc"],
                           tien_coc=kq["hop_dong"]["tien_coc"])
    return kq


def kiem_tra_ho_so(f: dict) -> tuple[dict, dict]:
    g = {k: ("" if f.get(k) is None else str(f.get(k))).strip() for k in ("ho_ten", "ngay_sinh", "so_giay_to", "ngay_cap", "noi_cap", "dia_chi",
                                                "so_dien_thoai", "email", "so_nguoi_o", "ngay_bat_dau", "thoi_han_thang")}
    g["so_dien_thoai"] = re.sub(r"[\s.]", "", g["so_dien_thoai"])
    loi, hom_nay = {}, date.today()
    if len(g["ho_ten"]) < 2:
        loi["ho_ten"] = "Nhập họ tên đầy đủ"
    ns = _ngay(g["ngay_sinh"])
    if not ns:
        loi["ngay_sinh"] = "Chọn ngày sinh"
    elif cong_thang(ns, 18 * 12) > hom_nay:
        loi["ngay_sinh"] = "Người đứng tên hợp đồng phải đủ 18 tuổi"
    if not SO_GIAY_TO.match(g["so_giay_to"]):
        loi["so_giay_to"] = "CMND 9 chữ số hoặc CCCD 12 chữ số (giữ nguyên số 0 ở đầu)"
    nc = _ngay(g["ngay_cap"])
    if not nc:
        loi["ngay_cap"] = "Chọn ngày cấp"
    elif nc > hom_nay or (ns and nc < ns):
        loi["ngay_cap"] = "Ngày cấp không hợp lệ"
    if not g["noi_cap"]:
        loi["noi_cap"] = "Nhập nơi cấp"
    if len(g["dia_chi"]) < 5:
        loi["dia_chi"] = "Nhập địa chỉ thường trú"
    if not SDT.match(g["so_dien_thoai"]):
        loi["so_dien_thoai"] = "Số điện thoại gồm 10 chữ số, bắt đầu bằng 0"
    if not EMAIL.match(g["email"]):
        loi["email"] = "Email không hợp lệ"
    so_nguoi = _so(g["so_nguoi_o"])
    if not so_nguoi or not 1 <= so_nguoi <= 10:
        loi["so_nguoi_o"] = "Số người ở từ 1 đến 10"
    bd = _ngay(g["ngay_bat_dau"])
    if not bd:
        loi["ngay_bat_dau"] = "Chọn ngày bắt đầu thuê"
    elif bd < hom_nay:
        loi["ngay_bat_dau"] = "Ngày bắt đầu không được trước hôm nay"
    th = _so(g["thoi_han_thang"])
    if not th or not THOI_HAN_TOI_THIEU_THANG <= th <= THOI_HAN_TOI_DA_THANG:
        loi["thoi_han_thang"] = f"Thời hạn thuê tối thiểu {THOI_HAN_TOI_THIEU_THANG} tháng (tối đa {THOI_HAN_TOI_DA_THANG} tháng)"
    g.update(so_nguoi_o=so_nguoi, thoi_han_thang=th)
    return g, loi


def luu_ho_so(conn: sqlite3.Connection, ma_truy_cap: str, f: dict) -> dict:
    hs = lay_ho_so(conn, ma_truy_cap)
    if hs is None:
        raise LoiNghiepVu("Đường dẫn hồ sơ không đúng hoặc đã hết hiệu lực", "HS-01")
    if hs["trang_thai"] not in ("ChoDien", "DaDien"):
        raise LoiNghiepVu("Hồ sơ đã đồng ý điều khoản – không sửa được nữa", "HS-02")
    g, loi = kiem_tra_ho_so(f)
    if loi:
        raise LoiNhapLieu(loi)
    conn.execute("""UPDATE ho_so_thue SET ho_ten=?, ngay_sinh=?, so_giay_to=?, ngay_cap=?, noi_cap=?, dia_chi=?, so_dien_thoai=?,
                    email=?, so_nguoi_o=?, ngay_bat_dau=?, thoi_han_thang=?, trang_thai='DaDien'
                    WHERE id=? AND trang_thai IN ('ChoDien','DaDien')""",
                 (g["ho_ten"], g["ngay_sinh"], g["so_giay_to"], g["ngay_cap"], g["noi_cap"], g["dia_chi"], g["so_dien_thoai"],
                  g["email"], g["so_nguoi_o"], g["ngay_bat_dau"], g["thoi_han_thang"], hs["id"]))
    return lay_ho_so(conn, ma_truy_cap)


def dong_y_dieu_khoan(conn: sqlite3.Connection, ma_truy_cap: str, dong_y: bool, phien_ban: str, instance_path: str) -> int:
    """Khách tích “Tôi đồng ý…” và gửi: kiểm tra lại dữ liệu, lưu phiên bản điều khoản + thời điểm đồng ý,
    lập hợp đồng Chờ ký, tạo PDF. Gửi lặp lại trả về hợp đồng đã lập. Trả về id hợp đồng."""
    hs = lay_ho_so(conn, ma_truy_cap)
    if hs is None:
        raise LoiNghiepVu("Đường dẫn hồ sơ không đúng hoặc đã hết hiệu lực", "HS-01")
    if hs["hop_dong_id"]:
        return hs["hop_dong_id"]
    if hs["trang_thai"] != "DaDien":
        raise LoiNghiepVu("Hãy điền và lưu hồ sơ trước khi xác nhận điều khoản", "HS-03")
    if not dong_y:
        raise LoiNhapLieu({"dong_y": "Bạn cần tích chọn “Tôi đồng ý với các điều khoản của hợp đồng”"})
    if phien_ban != PHIEN_BAN_DIEU_KHOAN:
        raise LoiNghiepVu("Điều khoản đã được cập nhật – vui lòng tải lại trang và đọc bản mới", "HS-04")
    g, loi = kiem_tra_ho_so(hs)                       # kiểm tra lại ở máy chủ, không tin dữ liệu đã lưu từ trước
    if loi:
        raise LoiNhapLieu(loi)
    ph = hs["phong"]
    bd = date.fromisoformat(g["ngay_bat_dau"])
    kt = ngay_ket_thuc(bd, g["thoi_han_thang"])
    thoi_diem = now()
    conn.execute("BEGIN IMMEDIATE")
    try:
        hien = conn.execute("SELECT trang_thai, hop_dong_id FROM ho_so_thue WHERE id=?", (hs["id"],)).fetchone()
        if hien["hop_dong_id"]:
            conn.execute("COMMIT")
            return hien["hop_dong_id"]
        yc = conn.execute("SELECT * FROM yeu_cau_thue WHERE id=?", (hs["yeu_cau_thue_id"],)).fetchone()
        da_coc = yc is not None and yc["trang_thai_coc"] == "DaNhan"
        if conn.execute("SELECT trang_thai FROM can_ho WHERE id=?", (ph["id"],)).fetchone()[0] != ("DangGiu" if da_coc else "Trong"):
            raise LoiNghiepVu("Phòng vừa được giữ hoặc cho thuê – vui lòng liên hệ người quản lý", "CT-03")
        tien_coc, so_thang_coc = (yc["tien_coc_dat"], SO_THANG_COC) if da_coc else (ph["tien_coc"], ph["so_thang_coc"])
        kiem_tra_trung_thoi_gian(conn, ph["id"], bd.isoformat(), kt.isoformat())
        ma = ma_tiep_theo(conn, "hop_dong", "ma_hop_dong", "HD")
        hd_id = conn.execute("""INSERT INTO hop_dong(ma_hop_dong, can_ho_id, khach_thue_id, ngay_lap, ngay_bat_dau, ngay_ket_thuc,
                                gia_thue, tien_coc, so_thang_coc, han_thanh_toan, trang_thai, ben_a_ten, ben_a_so_giay_to, ben_a_dia_chi,
                                ben_a_dien_thoai, dia_chi_can_ho, ben_b_ho_ten, ben_b_so_giay_to, ben_b_ngay_cap, ben_b_noi_cap,
                                ben_b_dia_chi, ben_b_dien_thoai, ben_b_ngay_sinh, ben_b_email, so_nguoi_o, yeu_cau_thue_id,
                                ho_so_thue_id, dieu_khoan_phien_ban, thoi_diem_dong_y, trang_thai_coc, ten_pdf,
                                ngay_thu_coc, nguoi_ghi_coc)
                                VALUES (?,?,?,?,?,?,?,?,?,5,'ChoKy',?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                             (ma, ph["id"], hs["khach_thue_id"], date.today().isoformat(), bd.isoformat(), kt.isoformat(),
                              ph["gia_niem_yet"], tien_coc, so_thang_coc, *BEN_A_MAC_DINH,
                              f"Phòng {ph['ma_can_ho']}, {ph['ten_toa']}, {ph['dia_chi_toa']}", g["ho_ten"], g["so_giay_to"],
                              g["ngay_cap"], g["noi_cap"], g["dia_chi"], g["so_dien_thoai"], g["ngay_sinh"], g["email"],
                              g["so_nguoi_o"], hs["yeu_cau_thue_id"], hs["id"], phien_ban, thoi_diem,
                              "DaThu" if da_coc else "ChuaThu", f"HopDong_{ma}_{ph['ma_can_ho']}.pdf",
                              yc["thoi_diem_nhan_coc"][:10] if da_coc else None,
                              yc["nguoi_nhan_coc"] if da_coc else None)).lastrowid
        conn.execute("INSERT INTO phi_hop_dong(hop_dong_id, loai, ten, don_gia, don_vi) VALUES (?, 'Dien', 'Tiền điện', ?, 'kWh')",
                     (hd_id, DON_GIA_DIEN_MAC_DINH))
        conn.execute("UPDATE can_ho SET trang_thai='DangGiu' WHERE id=?", (ph["id"],))
        conn.execute("UPDATE yeu_cau_thue SET trang_thai='ChoKy', hop_dong_id=? WHERE id=?", (hd_id, hs["yeu_cau_thue_id"]))
        conn.execute("""UPDATE ho_so_thue SET trang_thai='DaDongY', dieu_khoan_phien_ban=?, thoi_diem_dong_y=?, hop_dong_id=?
                        WHERE id=?""", (phien_ban, thoi_diem, hd_id, hs["id"]))
        conn.execute("UPDATE khach_thue SET ho_ten=?, so_dien_thoai=?, email=? WHERE id=?",
                     (g["ho_ten"], g["so_dien_thoai"], g["email"], hs["khach_thue_id"]))
        ghi_lich_su(conn, hd_id, "Tao", None, "ChoKy", f"Khách đồng ý điều khoản {phien_ban} qua hồ sơ {hs['ma_ho_so']}",
                    kt_moi=kt.isoformat())
        ten, sha = ghi_pdf(lay_hop_dong(conn, hd_id), instance_path)
        conn.execute("UPDATE hop_dong SET sha256_pdf=?, thoi_diem_tao_pdf=? WHERE id=?", (sha, now(), hd_id))
        conn.execute("COMMIT")
    except sqlite3.IntegrityError as e:
        conn.execute("ROLLBACK")
        raise LoiNghiepVu(f"Không lập được hợp đồng: {e}", "CT-04")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return hd_id


# ----------------------------------------------------------------- Ký xong → gửi tài khoản khách thuê qua email
def thong_bao_tai_khoan(conn: sqlite3.Connection, hd_id: int, ten_dang_nhap: str, co_mat_khau_moi: bool, duong_dan_dang_nhap: str,
                        nguoi_tao=None) -> int | None:
    """Tạo thông báo (và email) gửi tài khoản đăng nhập cho khách sau khi ký hợp đồng. Mật khẩu tạm KHÔNG lưu trong thông báo:
    nơi gọi đưa mật khẩu vào phần “bổ sung” chỉ có trong email. Trả về id thông báo (None nếu khách không có email)."""
    hd = conn.execute("""SELECT h.*, c.ma_can_ho, k.email AS email_khach FROM hop_dong h JOIN can_ho c ON c.id=h.can_ho_id
                         JOIN khach_thue k ON k.id=h.khach_thue_id WHERE h.id=?""", (hd_id,)).fetchone()
    email = hd["ben_b_email"] or hd["email_khach"]
    if not email:
        return None
    return thong_bao.tao(conn, loai="HopDong", yeu_cau_thue_id=hd["yeu_cau_thue_id"], khach_thue_id=hd["khach_thue_id"],
                         nguoi_nhan=hd["ben_b_ho_ten"], dia_chi_nhan=email,
                         tieu_de=f"Ký hợp đồng thành công – tài khoản khách thuê phòng {hd['ma_can_ho']}",
                         noi_dung=(f"Hợp đồng {hd['ma_hop_dong']} thuê phòng {hd['ma_can_ho']} đã ký thành công và có hiệu lực từ "
                                   f"{date.fromisoformat(hd['ngay_bat_dau']):%d/%m/%Y}.\n"
                                   f"Tài khoản khách thuê – tên đăng nhập: {ten_dang_nhap}\n"
                                   + ("Mật khẩu tạm được gửi kèm trong email này (hệ thống không lưu mật khẩu dạng chữ); "
                                      "bạn phải đổi mật khẩu ở lần đăng nhập đầu tiên.\n" if co_mat_khau_moi
                                      else "Bạn đã có tài khoản – đăng nhập bằng mật khẩu hiện tại.\n")
                                   + f"Đăng nhập tại: {duong_dan_dang_nhap} để xem hợp đồng, hóa đơn hằng tháng (tiền thuê, điện, nước) "
                                     "và gửi yêu cầu sửa chữa."),
                         lien_ket=duong_dan_dang_nhap, nguoi_tao=nguoi_tao)


# ----------------------------------------------------------------- Tiền cọc (tách khỏi trạng thái ký và hóa đơn)
def ghi_nhan_thu_coc(conn: sqlite3.Connection, tk, hd_id: int, ngay: str) -> None:
    yeu_cau_quan_ly(tk)
    hd = xem_hop_dong(conn, tk, hd_id)
    if hd["trang_thai"] not in ("ChoKy", "HieuLuc"):
        raise LoiNghiepVu("Chỉ ghi nhận cọc cho hợp đồng chờ ký hoặc đang hiệu lực", "COC-01")
    if hd["trang_thai_coc"] == "DaThu":
        return
    d = _ngay(ngay)
    if not d or d > date.today():
        raise LoiNhapLieu({"ngay_thu_coc": "Ngày thu cọc không hợp lệ"})
    conn.execute("UPDATE hop_dong SET trang_thai_coc='DaThu', ngay_thu_coc=?, nguoi_ghi_coc=? WHERE id=? AND COALESCE(trang_thai_coc,'ChuaThu')='ChuaThu'",
                 (d.isoformat(), tk["id"], hd_id))


def kiem_tra_tai_pdf(conn, tk, hd_id: int) -> dict:
    """Quyền tải PDF cho người đã đăng nhập: quản lý đúng tòa hoặc khách của hợp đồng."""
    hd = lay_hop_dong(conn, hd_id)
    if hd is None or not hd.get("ten_pdf"):
        raise KhongCoQuyen("Không có PDF hợp đồng")
    if tk is not None and tk["vai_tro"] == "QuanLy" and trong_pham_vi(tk, hd["toa_nha"]):
        return hd
    if tk is not None and tk["vai_tro"] == "KhachThue" and hd["khach_thue_id"] == tk["khach_thue_id"]:
        return hd
    raise KhongCoQuyen("Không có quyền tải hợp đồng này")
