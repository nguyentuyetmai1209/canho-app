"""Thanh toán bằng mã QR và ghi nhận giao dịch có đối soát.

Chế độ:
- **Thật**: khi có cấu hình CANHO_BANK_BIN, CANHO_BANK_ACCOUNT, CANHO_BANK_ACCOUNT_NAME (biến môi trường), QR là chuỗi
  VietQR/EMVCo (chuyển khoản liên ngân hàng Napas 247) có số tiền và nội dung chuyển khoản theo mã hóa đơn.
- **Demo** (mặc định): chưa có tài khoản nhận thật nên QR chỉ chứa văn bản “QR DEMO – KHÔNG CHUYỂN KHOẢN”, giao diện gắn
  nhãn “QR demo”. Người quản lý dùng thao tác “Ghi nhận thanh toán mẫu” để trình bày trọn luồng.

Mở QR không đổi trạng thái hóa đơn. Chỉ người quản lý có quyền (đối soát sao kê) hoặc xác nhận của nhà cung cấp mới tạo
bản ghi thanh toán; mỗi mã giao dịch chỉ ghi nhận một lần (chỉ mục duy nhất ux_thanh_toan_ma_gd).
"""
import io
import re
import sqlite3
from datetime import date

import segno

from . import LoiNghiepVu, LoiNhapLieu, thong_bao
from .finance import _chen_thanh_toan, tong_hop
from .phan_quyen import kiem_tra_hoa_don, yeu_cau_quan_ly

NGUON_XAC_NHAN = {"QuanLyGhiNhan": "Quản lý ghi nhận", "QuanLyDoiSoat": "Quản lý đối soát sao kê",
                  "NhaCungCap": "Nhà cung cấp thanh toán", "MoPhongDemo": "Ghi nhận mẫu (QR demo)"}
MA_GD = re.compile(r"^[A-Za-z0-9._-]{4,64}$")


def cau_hinh(config) -> dict:
    """Đọc cấu hình ngân hàng từ app.config (nạp từ biến môi trường). Không có khóa bí mật trong mã nguồn."""
    bin_, stk, ten = config.get("BANK_BIN"), config.get("BANK_ACCOUNT"), config.get("BANK_ACCOUNT_NAME")
    that = bool(bin_ and stk and ten)
    return {"demo": not that, "bin": bin_, "so_tai_khoan": stk, "chu_tai_khoan": ten,
            "ngan_hang": config.get("BANK_NAME") or ("Ngân hàng theo mã BIN " + bin_ if that else "Tài khoản demo (chưa cấu hình)")}


def _tlv(tag: str, gia_tri: str) -> str:
    return f"{tag}{len(gia_tri):02d}{gia_tri}"


def _crc16(du_lieu: str) -> str:
    crc = 0xFFFF
    for b in du_lieu.encode("utf-8"):
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else (crc << 1)
            crc &= 0xFFFF
    return f"{crc:04X}"


def payload_vietqr(bin_: str, so_tai_khoan: str, so_tien: int, noi_dung: str) -> str:
    """Chuỗi EMVCo theo chuẩn VietQR (dịch vụ QRIBFTTA – chuyển tới tài khoản)."""
    tai_khoan = _tlv("00", bin_) + _tlv("01", so_tai_khoan)
    tt38 = _tlv("00", "A000000727") + _tlv("01", tai_khoan) + _tlv("02", "QRIBFTTA")
    s = (_tlv("00", "01") + _tlv("01", "12") + _tlv("38", tt38) + _tlv("53", "704") + _tlv("54", str(so_tien))
         + _tlv("58", "VN") + _tlv("62", _tlv("08", noi_dung[:25])) + "6304")
    return s + _crc16(s)


def thong_tin_qr(conn: sqlite3.Connection, tk, hoa_don_id: int, config) -> dict:
    """Thông tin hộp thoại Thanh toán. Không ghi gì vào CSDL."""
    h = kiem_tra_hoa_don(conn, tk, hoa_don_id)
    if h["trang_thai_phat_hanh"] != "DaPhatHanh":
        raise LoiNghiepVu("Hóa đơn chưa phát hành", "TT-QR")
    th = tong_hop(conn, hoa_don_id)
    if th["cong_no"] <= 0:
        raise LoiNghiepVu("Hóa đơn đã thanh toán đủ", "LT-06")
    ch = cau_hinh(config)
    noi_dung = h["noi_dung_ck"] or h["ma_hoa_don"].replace("-", " ")
    if ch["demo"]:
        payload = (f"QR DEMO - KHONG CHUYEN KHOAN | Hoa don {h['ma_hoa_don']} | So tien {th['cong_no']} VND | "
                   f"Noi dung {noi_dung}")
    else:
        payload = payload_vietqr(ch["bin"], ch["so_tai_khoan"], th["cong_no"], noi_dung)
    return {**ch, "so_tien": th["cong_no"], "noi_dung": noi_dung, "payload": payload, "ma_hoa_don": h["ma_hoa_don"]}


def svg_qr(payload: str) -> str:
    buf = io.BytesIO()
    segno.make(payload, error="m", micro=False).save(buf, kind="svg", scale=6, border=2, xmldecl=False, svgns=True,
                                                      title="Mã QR thanh toán")
    return buf.getvalue().decode("utf-8")


def ghi_nhan_giao_dich(conn: sqlite3.Connection, tk, hoa_don_id: int, ma_giao_dich: str, so_tien, ngay: str, nguon: str,
                       ghi_chu: str = "") -> dict:
    """Ghi nhận giao dịch đã đối soát. Gửi lại cùng mã giao dịch cho cùng hóa đơn: không ghi thêm (trả về kết quả cũ);
    mã giao dịch đã dùng cho hóa đơn khác: từ chối."""
    yeu_cau_quan_ly(tk)
    h = kiem_tra_hoa_don(conn, tk, hoa_don_id)
    ma = (ma_giao_dich or "").strip()
    loi = {}
    if not MA_GD.match(ma):
        loi["ma_giao_dich"] = "Mã giao dịch / tham chiếu đối soát 4–64 ký tự (chữ, số, . _ -)"
    if nguon not in NGUON_XAC_NHAN:
        loi["nguon"] = "Nguồn xác nhận không hợp lệ"
    try:
        d = date.fromisoformat(ngay or "")
        if d > date.today():
            loi["ngay"] = "Ngày giao dịch không được sau hôm nay"
    except ValueError:
        loi["ngay"] = "Ngày giao dịch không hợp lệ"
    try:
        so = int(str(so_tien).replace(".", "").replace(",", "").strip())
        if so <= 0:
            raise ValueError
    except ValueError:
        loi["so_tien"] = "Số tiền phải là số nguyên dương"
    if loi:
        raise LoiNhapLieu(loi)
    if h["trang_thai_phat_hanh"] != "DaPhatHanh":
        raise LoiNghiepVu("Hóa đơn nháp chưa thu tiền", "TT-QR")
    conn.execute("BEGIN IMMEDIATE")
    try:
        cu = conn.execute("SELECT * FROM thanh_toan WHERE ma_giao_dich=?", (ma,)).fetchone()
        if cu is not None:
            if cu["hoa_don_id"] != hoa_don_id:
                raise LoiNghiepVu(f"Mã giao dịch {ma} đã được ghi nhận cho hóa đơn khác", "QD-09")
            if cu["so_tien"] != so or cu["ngay_thanh_toan"] != d.isoformat():
                # BUG-06: cùng mã nhưng khác số tiền/ngày → dữ liệu sao kê không khớp, không coi là gửi lặp
                raise LoiNghiepVu(f"Mã giao dịch {ma} đã ghi nhận cho hóa đơn này với số tiền {cu['so_tien']:,} đ ngày "
                                  f"{date.fromisoformat(cu['ngay_thanh_toan']):%d/%m/%Y}, khác dữ liệu vừa nhập "
                                  f"({so:,} đ, {d:%d/%m/%Y}). Kiểm tra lại sao kê – không ghi thêm.".replace(",", "."), "QD-09")
            th = tong_hop(conn, hoa_don_id)
            conn.execute("COMMIT")
            return {**th, "da_ghi_truoc": True}
        th = _chen_thanh_toan(conn, tk, hoa_don_id, so, d.isoformat(), "ChuyenKhoan",
                              (ghi_chu or "").strip() or f"{NGUON_XAC_NHAN[nguon]} – mã {ma}")
        conn.execute("UPDATE thanh_toan SET ma_giao_dich=?, nguon_xac_nhan=? WHERE id=?", (ma, nguon, th.pop("thanh_toan_id")))
        if th["cong_no"] == 0:
            kh = conn.execute("""SELECT k.id, k.ho_ten, k.email FROM khach_thue k JOIN hop_dong hd ON hd.khach_thue_id=k.id
                                 WHERE hd.id=?""", (h["hop_dong_id"],)).fetchone()
            thong_bao.tao(conn, loai="ThanhToan", khach_thue_id=kh["id"], hoa_don_id=hoa_don_id, nguoi_nhan=kh["ho_ten"],
                          dia_chi_nhan=kh["email"], tieu_de=f"Đã nhận thanh toán hóa đơn {h['ma_hoa_don']}",
                          noi_dung=f"Hóa đơn {h['ma_hoa_don']} đã thanh toán đủ. Mã giao dịch {ma}.", nguoi_tao=tk["id"])
        conn.execute("COMMIT")
    except sqlite3.IntegrityError:
        conn.execute("ROLLBACK")
        raise LoiNghiepVu(f"Mã giao dịch {ma} đã được ghi nhận", "QD-09")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return {**th, "da_ghi_truoc": False}
