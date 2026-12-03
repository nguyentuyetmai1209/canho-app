"""Yêu cầu sửa chữa: tạo, chuyển trạng thái, lịch sử (FR-SC-01..13, 15, 16; QT-SC-01..13; EX-SC-xx)."""
import sqlite3

from . import KhongCoQuyen, LoiNghiepVu
from .phan_quyen import kiem_tra_can_ho, la_khach, la_quan_ly, sql_toa, trong_pham_vi, yeu_cau_quan_ly
from ..db import now

TRANG_THAI = {
    "ChoTiepNhan": "Chờ tiếp nhận", "DaTiepNhan": "Đã tiếp nhận", "DangXuLy": "Đang xử lý",
    "ChoXacNhan": "Chờ xác nhận", "HoanThanh": "Hoàn thành", "TuChoi": "Từ chối", "DaHuy": "Đã hủy",
}
KET_THUC = {"HoanThanh", "TuChoi", "DaHuy"}
# Cột bảng Kanban: (tiêu đề, các trạng thái thuộc cột)
COT_KANBAN = [("Mới", ("ChoTiepNhan",)), ("Đang xử lý", ("DaTiepNhan", "DangXuLy")),
              ("Chờ khách xác nhận", ("ChoXacNhan",)), ("Đã đóng", ("HoanThanh", "TuChoi", "DaHuy"))]
NGUON = {"Web": "Website", "DienThoai": "Điện thoại", "TrucTiep": "Trực tiếp", "TinNhan": "Tin nhắn"}
UU_TIEN = {"Thuong": "Thường", "Gap": "Gấp"}
BEN_CHIU = {"ChuNha": "Chủ nhà", "KhachThue": "Khách thuê"}

# Bảng chuyển trạng thái (mục 3.3 tài liệu phân tích): (từ, sang) -> (vai trò, bắt buộc lý do/nội dung)
CHUYEN = {
    ("ChoTiepNhan", "DaTiepNhan"): ("QuanLy", False),
    ("ChoTiepNhan", "TuChoi"): ("QuanLy", True),
    ("ChoTiepNhan", "DaHuy"): ("QuanLy", True),
    ("DaTiepNhan", "DangXuLy"): ("QuanLy", False),
    ("DaTiepNhan", "DaHuy"): ("QuanLy", True),
    ("DangXuLy", "ChoXacNhan"): ("QuanLy", False),      # bắt buộc kết quả xử lý (QT-SC-06)
    ("DangXuLy", "DaHuy"): ("QuanLy", True),
    ("ChoXacNhan", "HoanThanh"): ("KhachThue", False),
    ("ChoXacNhan", "DangXuLy"): ("KhachThue", True),    # phản hồi chưa đạt (QT-SC-07)
}

TOI_DA_ANH = 5
TOI_DA_DUNG_LUONG = 5 * 1024 * 1024
DUOI_ANH = {".jpg", ".jpeg", ".png"}


def _ghi_lich_su(conn, yc_id, cu, moi, noi_dung, tk_id):
    conn.execute("INSERT INTO lich_su_xu_ly(yeu_cau_id, thoi_diem, trang_thai_cu, trang_thai_moi, noi_dung, nguoi_thuc_hien)"
                 " VALUES (?,?,?,?,?,?)", (yc_id, now(), cu, moi, noi_dung, tk_id))


def kiem_tra_anh(anh: list) -> None:
    """anh: danh sách (ten_tep, kich_thuoc_byte)."""
    if len(anh) > TOI_DA_ANH:
        raise LoiNghiepVu(f"Tối đa {TOI_DA_ANH} ảnh", "EX-SC-01")
    for ten, kich_thuoc in anh:
        duoi = "." + ten.rsplit(".", 1)[-1].lower() if "." in ten else ""
        if duoi not in DUOI_ANH:
            raise LoiNghiepVu(f"Tệp {ten} không phải ảnh JPG/PNG", "EX-SC-01")
        if kich_thuoc > TOI_DA_DUNG_LUONG:
            raise LoiNghiepVu(f"Tệp {ten} vượt 5 MB", "EX-SC-01")


CHU_KY_ANH = {".jpg": (b"\xff\xd8\xff",), ".jpeg": (b"\xff\xd8\xff",), ".png": (b"\x89PNG\r\n\x1a\n",)}


def kiem_tra_noi_dung_anh(ten: str, du_lieu: bytes) -> None:
    """Không tin phần mở rộng hay Content-Type do trình duyệt gửi: kiểm tra chữ ký tệp (magic bytes)."""
    duoi = "." + ten.rsplit(".", 1)[-1].lower() if "." in ten else ""
    if not du_lieu:
        raise LoiNghiepVu(f"Tệp {ten} rỗng", "EX-SC-01")
    if not any(du_lieu.startswith(ck) for ck in CHU_KY_ANH.get(duoi, ())):
        raise LoiNghiepVu(f"Nội dung tệp {ten} không phải ảnh JPG/PNG hợp lệ", "EX-SC-01")


def tao_yeu_cau(conn: sqlite3.Connection, tk, can_ho_id: int, tieu_de: str, noi_dung: str, muc_uu_tien: str = "Thuong",
                thoi_gian_co_mat: str = "", nguon: str = "Web", khach_thue_id: int | None = None,
                anh: list | None = None, xac_nhan_trung: bool = False) -> dict:
    """UC-SC-01 (khách thuê gửi) và UC-SC-10 (người quản lý ghi nhận thay). Trạng thái ban đầu: Chờ tiếp nhận (QT-SC-03)."""
    tieu_de, noi_dung = (tieu_de or "").strip(), (noi_dung or "").strip()
    if la_khach(tk):
        kiem_tra_can_ho(conn, tk, can_ho_id, can_hop_dong_hieu_luc=True)   # PQ-05, PQ-06, QT-SC-02
        khach_thue_id, nguon = tk["khach_thue_id"], "Web"
    elif la_quan_ly(tk):
        kiem_tra_can_ho(conn, tk, can_ho_id)                               # QT-SC-12
        if nguon not in ("DienThoai", "TrucTiep", "TinNhan"):
            raise LoiNghiepVu("Phải chọn nguồn tiếp nhận (điện thoại, trực tiếp, tin nhắn)", "FR-SC-16")
        hd = conn.execute("SELECT khach_thue_id FROM hop_dong WHERE can_ho_id=? AND trang_thai='HieuLuc'", (can_ho_id,)).fetchone()
        if hd is None or (khach_thue_id is not None and int(khach_thue_id) != hd["khach_thue_id"]):
            raise LoiNghiepVu("Căn hộ hoặc khách thuê không hợp lệ", "UC-SC-10")
        khach_thue_id = hd["khach_thue_id"]
    else:
        raise KhongCoQuyen("Chưa đăng nhập")
    if not tieu_de or not noi_dung:
        raise LoiNghiepVu("Thiếu tiêu đề hoặc mô tả sự cố", "EX-SC-01")
    if len(tieu_de) > 100 or not (10 <= len(noi_dung) <= 1000):
        raise LoiNghiepVu("Tiêu đề tối đa 100 ký tự; mô tả từ 10 đến 1000 ký tự", "EX-SC-01")
    if muc_uu_tien not in UU_TIEN:
        raise LoiNghiepVu("Mức độ ưu tiên không hợp lệ", "EX-SC-01")
    kiem_tra_anh(anh or [])
    trung = conn.execute("""SELECT ma_yeu_cau FROM yeu_cau_sua_chua WHERE can_ho_id=? AND lower(tieu_de)=lower(?)
                            AND trang_thai NOT IN ('HoanThanh','TuChoi','DaHuy')""", (can_ho_id, tieu_de)).fetchone()
    if trung and not xac_nhan_trung:
        raise LoiNghiepVu(f"Đã có yêu cầu đang mở cùng nội dung ({trung['ma_yeu_cau']}). Xác nhận để vẫn gửi.", "EX-SC-02")
    conn.execute("BEGIN IMMEDIATE")
    try:
        stt = conn.execute("SELECT COUNT(*) FROM yeu_cau_sua_chua").fetchone()[0] + 1
        ma = f"YC-{now()[:7].replace('-', '')}-{stt:04d}"
        cur = conn.execute("""INSERT INTO yeu_cau_sua_chua(ma_yeu_cau, can_ho_id, khach_thue_id, tieu_de, noi_dung, muc_uu_tien,
                              thoi_gian_co_mat, nguon_tiep_nhan, nguoi_tao, ngay_gui) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                           (ma, can_ho_id, khach_thue_id, tieu_de, noi_dung, muc_uu_tien, thoi_gian_co_mat or None, nguon, tk["id"], now()))
        yc_id = cur.lastrowid
        for ten, _ in (anh or []):
            conn.execute("INSERT INTO anh_dinh_kem(yeu_cau_id, ten_tep, loai) VALUES (?,?,'SuCo')", (yc_id, ten))
        _ghi_lich_su(conn, yc_id, None, "ChoTiepNhan",
                     "Khách thuê gửi yêu cầu" if nguon == "Web" else f"Người quản lý ghi nhận thay qua {NGUON[nguon].lower()}", tk["id"])
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return lay_yeu_cau(conn, tk, yc_id)


def lay_yeu_cau(conn: sqlite3.Connection, tk, yc_id: int) -> dict:
    yc = conn.execute("""SELECT y.*, c.ma_can_ho, c.toa_nha, k.ho_ten FROM yeu_cau_sua_chua y JOIN can_ho c ON c.id=y.can_ho_id
                         JOIN khach_thue k ON k.id=y.khach_thue_id WHERE y.id=?""", (yc_id,)).fetchone()
    if yc is None:
        raise KhongCoQuyen("Không tìm thấy yêu cầu")
    if la_quan_ly(tk) and not trong_pham_vi(tk, yc["toa_nha"]):
        raise KhongCoQuyen("Yêu cầu ngoài phạm vi quản lý")
    if la_khach(tk) and yc["khach_thue_id"] != tk["khach_thue_id"]:
        raise KhongCoQuyen("Không có quyền xem yêu cầu này")                     # QT-SC-02
    kq = dict(yc)
    kq["lich_su"] = [dict(r) for r in conn.execute(
        """SELECT l.*, t.ten_dang_nhap FROM lich_su_xu_ly l JOIN tai_khoan t ON t.id=l.nguoi_thuc_hien
           WHERE yeu_cau_id=? ORDER BY l.id""", (yc_id,))]
    kq["anh"] = [dict(r) for r in conn.execute("SELECT * FROM anh_dinh_kem WHERE yeu_cau_id=?", (yc_id,))]
    return kq


def danh_sach(conn: sqlite3.Connection, tk, trang_thai: str = "", can_ho_id: int | None = None, uu_tien: str = "") -> list:
    """FR-SC-04, FR-SC-05, FR-SC-15: danh sách theo phạm vi, lọc theo trạng thái, căn hộ, mức ưu tiên."""
    sql = """SELECT y.*, c.ma_can_ho, k.ho_ten FROM yeu_cau_sua_chua y JOIN can_ho c ON c.id=y.can_ho_id
             JOIN khach_thue k ON k.id=y.khach_thue_id WHERE """
    if la_quan_ly(tk):
        dk, ts = sql_toa(tk)
        sql = sql + dk
    else:
        sql, ts = sql + "y.khach_thue_id=?", [tk["khach_thue_id"]]
    if trang_thai:
        sql += " AND y.trang_thai=?"; ts.append(trang_thai)
    if can_ho_id:
        sql += " AND y.can_ho_id=?"; ts.append(can_ho_id)
    if uu_tien:
        sql += " AND y.muc_uu_tien=?"; ts.append(uu_tien)
    sql += " ORDER BY CASE y.muc_uu_tien WHEN 'Gap' THEN 0 ELSE 1 END, y.ngay_gui"
    return [dict(r) for r in conn.execute(sql, ts)]


def phan_loai(conn: sqlite3.Connection, tk, yc_id: int, muc_uu_tien: str, nguoi_thuc_hien_sua: str = "") -> dict:
    """UC-SC-04 / QT-SC-11: người quản lý xác định mức ưu tiên cuối cùng và người thực hiện."""
    yeu_cau_quan_ly(tk)
    yc = lay_yeu_cau(conn, tk, yc_id)
    if yc["trang_thai"] in KET_THUC:
        raise LoiNghiepVu("Yêu cầu đã kết thúc", "QT-SC-05")
    if muc_uu_tien not in UU_TIEN:
        raise LoiNghiepVu("Mức độ ưu tiên không hợp lệ", "DL")
    conn.execute("UPDATE yeu_cau_sua_chua SET muc_uu_tien=?, nguoi_thuc_hien_sua=? WHERE id=?",
                 (muc_uu_tien, (nguoi_thuc_hien_sua or "").strip() or None, yc_id))
    return lay_yeu_cau(conn, tk, yc_id)


def chuyen_trang_thai(conn: sqlite3.Connection, tk, yc_id: int, trang_thai_moi: str, noi_dung: str = "",
                      phien_ban: int | None = None, ket_qua: str = "", chi_phi=None, ben_chiu: str = "") -> dict:
    """UC-SC-03, 05, 06, 07, 08: chỉ cho phép các chuyển trạng thái trong bảng CHUYEN (QT-SC-05)."""
    yc = lay_yeu_cau(conn, tk, yc_id)
    cu = yc["trang_thai"]
    luat = CHUYEN.get((cu, trang_thai_moi))
    if luat is None:
        raise LoiNghiepVu(f"Không thể chuyển từ {TRANG_THAI[cu]} sang {TRANG_THAI.get(trang_thai_moi, trang_thai_moi)}", "QT-SC-05")
    vai_tro, bat_buoc_noi_dung = luat
    con_hd = con_hop_dong(conn, yc)
    if (cu, trang_thai_moi) == ("ChoXacNhan", "HoanThanh") and tk["vai_tro"] == "QuanLy" and not con_hd:
        vai_tro, bat_buoc_noi_dung = "QuanLy", True            # BUG-05: khách đã trả phòng → quản lý đóng thay, ghi lý do
    if tk["vai_tro"] != vai_tro:
        raise KhongCoQuyen("Vai trò không được thực hiện thao tác này")
    if tk["vai_tro"] == "KhachThue" and not con_hd:            # BUG-05 / QT-SC-02
        raise LoiNghiepVu("Hợp đồng của bạn tại căn này đã kết thúc – không cập nhật yêu cầu sửa chữa được nữa. "
                          "Người quản lý sẽ đóng yêu cầu.", "QT-SC-02")
    noi_dung = (noi_dung or "").strip()
    if bat_buoc_noi_dung and not noi_dung:
        raise LoiNghiepVu("Phải nhập lý do hoặc nội dung phản hồi", "QT-SC-04")
    cap_nhat = {}
    if (cu, trang_thai_moi) == ("DangXuLy", "ChoXacNhan"):
        if not (ket_qua or "").strip():
            raise LoiNghiepVu("Phải nhập kết quả xử lý trước khi chuyển Chờ xác nhận", "QT-SC-06")
        cp = 0
        if chi_phi not in (None, ""):
            try:
                cp = int(str(chi_phi).replace(".", "").strip())
            except ValueError:
                raise LoiNghiepVu("Chi phí phải là số nguyên (đồng)", "DL")
        if cp < 0:
            raise LoiNghiepVu("Chi phí không được âm", "QT-SC-08")
        if cp > 0 and ben_chiu not in BEN_CHIU:
            raise LoiNghiepVu("Chi phí lớn hơn 0 phải chọn bên chịu chi phí", "QT-SC-08")
        cap_nhat = {"ket_qua_xu_ly": ket_qua.strip(), "chi_phi": cp, "ben_chiu_chi_phi": ben_chiu if cp > 0 else None}
    conn.execute("BEGIN IMMEDIATE")
    try:
        cot = ", ".join(f"{k}=?" for k in cap_nhat)
        sql = "UPDATE yeu_cau_sua_chua SET trang_thai=?, phien_ban=phien_ban+1" + (", " + cot if cot else "") + \
              " WHERE id=? AND trang_thai=?" + (" AND phien_ban=?" if phien_ban is not None else "")
        ts = [trang_thai_moi, *cap_nhat.values(), yc_id, cu] + ([int(phien_ban)] if phien_ban is not None else [])
        if conn.execute(sql, ts).rowcount != 1:
            raise LoiNghiepVu("Yêu cầu đã được người khác cập nhật, vui lòng tải lại", "EX-SC-11")
        _ghi_lich_su(conn, yc_id, cu, trang_thai_moi, noi_dung or ket_qua or None, tk["id"])
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return lay_yeu_cau(conn, tk, yc_id)


def con_hop_dong(conn, yc) -> bool:
    """Khách gửi yêu cầu còn hợp đồng hiệu lực tại chính căn hộ của yêu cầu."""
    return conn.execute("SELECT 1 FROM hop_dong WHERE khach_thue_id=? AND can_ho_id=? AND trang_thai='HieuLuc'",
                        (yc["khach_thue_id"], yc["can_ho_id"])).fetchone() is not None


def buoc_tiep(conn, tk, yc) -> list:
    """Các trạng thái người dùng hiện tại được chuyển tới (giao diện chỉ hiện nút hợp lệ)."""
    con_hd = con_hop_dong(conn, yc)
    if tk["vai_tro"] == "KhachThue" and not con_hd:
        return []
    buoc = [moi for (cu, moi), (vt, _) in CHUYEN.items() if cu == yc["trang_thai"] and vt == tk["vai_tro"]]
    if tk["vai_tro"] == "QuanLy" and yc["trang_thai"] == "ChoXacNhan" and not con_hd:
        buoc.append("HoanThanh")
    return buoc


def lich_su_can_ho(conn: sqlite3.Connection, tk, can_ho_id: int) -> list:
    """UC-SC-09 / FR-SC-15: lịch sử sửa chữa theo căn hộ – chỉ người quản lý trong phạm vi."""
    yeu_cau_quan_ly(tk)
    kiem_tra_can_ho(conn, tk, can_ho_id)
    return danh_sach(conn, tk, can_ho_id=can_ho_id)
