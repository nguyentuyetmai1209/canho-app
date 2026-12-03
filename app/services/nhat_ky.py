"""Nhật ký thao tác (audit log): ai làm gì, với đối tượng nào, lúc nào, kết quả ra sao.

Ghi tự động cho mọi yêu cầu POST của người đã đăng nhập (sau khi xử lý xong) và cho sự kiện đăng nhập.
Bảng `nhat_ky_thao_tac` có trigger chặn UPDATE/DELETE – nhật ký chỉ thêm, không sửa, không xóa.
"""
import sqlite3

from flask import g, has_request_context

from .phan_quyen import sql_toa, yeu_cau_quan_tri
from ..db import now

# endpoint → (nhãn hành động, đối tượng, tên tham số mã đối tượng)
HANH_DONG = {
    "auth.dang_nhap": ("Đăng nhập", "Tài khoản", None),
    "auth.dang_xuat": ("Đăng xuất", "Tài khoản", None),
    "auth.doi_mat_khau": ("Đổi mật khẩu", "Tài khoản", None),
    "quan_ly.hen_lich": ("Xác nhận / đổi lịch xem", "Yêu cầu thuê", "yc_id"),
    "quan_ly.ket_qua_xem": ("Ghi kết quả xem phòng", "Yêu cầu thuê", "yc_id"),
    "quan_ly.chot_can": ("Chốt căn", "Yêu cầu thuê", "yc_id"),
    "quan_ly.huy_yeu_cau": ("Hủy yêu cầu thuê", "Yêu cầu thuê", "yc_id"),
    "quan_ly.thu_hoi_link_ho_so": ("Thu hồi link hồ sơ", "Yêu cầu thuê", "yc_id"),
    "quan_ly.cap_lai_link_ho_so": ("Cấp lại link hồ sơ", "Yêu cầu thuê", "yc_id"),
    "quan_ly.them_can_ho": ("Thêm căn hộ", "Căn hộ", None),
    "quan_ly.sua_can_ho": ("Sửa căn hộ", "Căn hộ", "can_ho_id"),
    "quan_ly.xoa_can_ho": ("Xóa căn hộ", "Căn hộ", "can_ho_id"),
    "quan_ly.doi_trang_thai_can": ("Đổi trạng thái căn hộ", "Căn hộ", "can_ho_id"),
    "quan_ly.sua_khach": ("Sửa hồ sơ khách thuê", "Khách thuê", "kh_id"),
    "quan_ly.xac_nhan_ky": ("Xác nhận hợp đồng đã ký", "Hợp đồng", "hd_id"),
    "quan_ly.ket_thuc": ("Thanh lý hợp đồng", "Hợp đồng", "hd_id"),
    "quan_ly.tra_phong_form": ("Trả phòng – tính thử / lập quyết toán cọc", "Hợp đồng", "hd_id"),
    "quan_ly.gia_han": ("Gia hạn hợp đồng", "Hợp đồng", "hd_id"),
    "quan_ly.thu_coc": ("Ghi nhận thu cọc", "Hợp đồng", "hd_id"),
    "quan_ly.ghi_chi_so": ("Ghi chỉ số điện nước", "Căn hộ", None),
    "quan_ly.lap_hoa_don": ("Lập hóa đơn điện nước", "Hóa đơn", None),
    "quan_ly.don_gia_ky": ("Cấu hình đơn giá", "Đơn giá", None),
    "quan_ly.hoa_don_thang_form": ("Lập / sửa hóa đơn tháng", "Hóa đơn", "hoa_don_id"),
    "quan_ly.phat_hanh_hoa_don": ("Phát hành hóa đơn", "Hóa đơn", "hoa_don_id"),
    "quan_ly.xoa_hoa_don_nhap": ("Xóa hóa đơn nháp", "Hóa đơn", "hoa_don_id"),
    "quan_ly.xu_ly_chuyen_khoan": ("Xử lý báo chuyển khoản", "Chuyển khoản", "bao_id"),
    "quan_ly.gui_lai_thong_bao": ("Gửi lại email thông báo", "Thông báo", "tb_id"),
    "finance.doi_soat": ("Đối soát giao dịch", "Hóa đơn", "hd_id"),
    "finance.thanh_toan": ("Ghi nhận thanh toán", "Hóa đơn", "hd_id"),
    "finance.bao_chuyen_khoan": ("Báo đã chuyển khoản", "Hóa đơn", "hd_id"),
    "repair.tao_moi": ("Tạo yêu cầu sửa chữa", "Sửa chữa", None),
    "repair.cap_nhat": ("Cập nhật yêu cầu sửa chữa", "Sửa chữa", "yc_id"),
    "repair.phan_loai": ("Phân loại / giao việc sửa chữa", "Sửa chữa", "yc_id"),
    "quan_tri.tao_tai_khoan": ("Tạo tài khoản nội bộ", "Tài khoản", None),
    "quan_tri.khoa_mo": ("Khóa / mở tài khoản", "Tài khoản", "tk_id"),
    "quan_tri.dat_lai_mat_khau": ("Đặt lại mật khẩu", "Tài khoản", "tk_id"),
}
KET_QUA = {"ThanhCong": "Thành công", "TuChoi": "Bị từ chối", "Loi": "Lỗi"}


def ghi(conn: sqlite3.Connection, tk, hanh_dong: str, doi_tuong: str | None = None, doi_tuong_id=None,
        chi_tiet: str | None = None, ket_qua: str = "ThanhCong", ip: str | None = None, ten_dang_nhap: str | None = None) -> None:
    cot, ts = "", ()
    if has_request_context() and g.get("ma_yeu_cau") and any(r[1] == "ma_yeu_cau" for r in conn.execute("PRAGMA table_info(nhat_ky_thao_tac)")):
        cot, ts = ", ma_yeu_cau", (g.ma_yeu_cau,)        # liên kết với lịch sử dữ liệu trước/sau của cùng request
    conn.execute(f"""INSERT INTO nhat_ky_thao_tac(tai_khoan_id, ten_dang_nhap, vai_tro, hanh_dong, doi_tuong, doi_tuong_id,
                    chi_tiet, ket_qua, dia_chi_ip, thoi_diem{cot}) VALUES (?,?,?,?,?,?,?,?,?,?{',?' if cot else ''})""",
                 (tk["id"] if tk else None, tk["ten_dang_nhap"] if tk else ten_dang_nhap,
                  ((tk["chuc_vu"] if "chuc_vu" in tk.keys() and tk["chuc_vu"] else tk["vai_tro"]) if tk else None),
                  hanh_dong, doi_tuong, None if doi_tuong_id is None else str(doi_tuong_id), chi_tiet, ket_qua, ip, now(), *ts))


def ghi_theo_request(conn, tk, endpoint: str, view_args: dict, ma_trang_thai: int, ip: str | None) -> None:
    nhan, doi_tuong, tham_so = HANH_DONG.get(endpoint, (endpoint or "Thao tác", None, None))
    ma = (view_args or {}).get(tham_so) if tham_so else None
    ket_qua = "ThanhCong" if ma_trang_thai < 400 else ("TuChoi" if ma_trang_thai in (401, 403) else "Loi")
    ghi(conn, tk, nhan, doi_tuong, ma, f"{endpoint} · HTTP {ma_trang_thai}", ket_qua, ip)


def danh_sach(conn, tk, ten: str = "", hanh_dong: str = "", tu_ngay: str = "", den_ngay: str = "", ket_qua: str = "",
              trang: int = 1, moi_trang: int = 50) -> dict:
    yeu_cau_quan_tri(tk)
    dk, ts = ["1"], []
    if ten:
        dk.append("ten_dang_nhap = ?"); ts.append(ten)
    if hanh_dong:
        dk.append("hanh_dong = ?"); ts.append(hanh_dong)
    if ket_qua:
        dk.append("ket_qua = ?"); ts.append(ket_qua)
    if tu_ngay:
        dk.append("substr(thoi_diem,1,10) >= ?"); ts.append(tu_ngay)
    if den_ngay:
        dk.append("substr(thoi_diem,1,10) <= ?"); ts.append(den_ngay)
    where = " AND ".join(dk)
    tong = conn.execute(f"SELECT COUNT(*) FROM nhat_ky_thao_tac WHERE {where}", ts).fetchone()[0]
    trang = max(1, trang)
    ds = [dict(r) for r in conn.execute(f"SELECT * FROM nhat_ky_thao_tac WHERE {where} ORDER BY id DESC LIMIT ? OFFSET ?",
                                         (*ts, moi_trang, (trang - 1) * moi_trang))]
    ma = [r["ma_yeu_cau"] for r in ds if r.get("ma_yeu_cau")]
    dem = dict(conn.execute(f"SELECT ma_yeu_cau, COUNT(*) FROM lich_su_du_lieu WHERE ma_yeu_cau IN ({','.join('?' * len(ma))}) "
                            "GROUP BY ma_yeu_cau", ma).fetchall()) if ma else {}
    for r in ds:
        r["so_thay_doi"] = dem.get(r.get("ma_yeu_cau"), 0)
    return {"ds": ds, "tong": tong, "trang": trang, "so_trang": max(1, -(-tong // moi_trang)),
            "ds_ten": [r[0] for r in conn.execute("SELECT DISTINCT ten_dang_nhap FROM nhat_ky_thao_tac WHERE ten_dang_nhap IS NOT NULL ORDER BY 1")],
            "ds_hanh_dong": [r[0] for r in conn.execute("SELECT DISTINCT hanh_dong FROM nhat_ky_thao_tac ORDER BY 1")]}


# ---------------------------------------------------------------- Lịch sử dữ liệu trước/sau
TEN_BANG = {"hoa_don": "Hóa đơn", "hop_dong": "Hợp đồng", "thanh_toan": "Thanh toán", "can_ho": "Căn hộ", "khach_thue": "Khách thuê",
            "tai_khoan": "Tài khoản", "bao_chuyen_khoan": "Báo chuyển khoản", "yeu_cau_sua_chua": "Sửa chữa",
            "ho_so_thue": "Hồ sơ thuê", "quyet_toan_tra_phong": "Quyết toán trả phòng", "phi_hop_dong": "Phí hợp đồng",
            "yeu_cau_thue": "Yêu cầu thuê", "toa_nha": "Tòa nhà"}
THAO_TAC = {"Them": "Thêm", "Sua": "Sửa", "Xoa": "Xóa"}


def lich_su_du_lieu(conn, tk, ma_yeu_cau: str = "", bang: str = "", ban_ghi_id: str = "", trang: int = 1, moi_trang: int = 30) -> dict:
    """Các thay đổi dữ liệu (trước → sau) – chỉ quản trị hệ thống xem. Với thao tác Sửa chỉ liệt kê trường đổi giá trị."""
    import json
    yeu_cau_quan_tri(tk)
    dk, ts = ["1"], []
    if ma_yeu_cau:
        dk.append("l.ma_yeu_cau = ?"); ts.append(ma_yeu_cau)
    if bang in TEN_BANG:
        dk.append("l.bang = ?"); ts.append(bang)
    if str(ban_ghi_id).isdigit():
        dk.append("l.ban_ghi_id = ?"); ts.append(int(ban_ghi_id))
    where = " AND ".join(dk)
    tong = conn.execute(f"SELECT COUNT(*) FROM lich_su_du_lieu l WHERE {where}", ts).fetchone()[0]
    trang = max(1, trang)
    ds = []
    for r in conn.execute(f"""SELECT l.*, t.ten_dang_nhap FROM lich_su_du_lieu l LEFT JOIN tai_khoan t ON t.id=l.tai_khoan_id
                              WHERE {where} ORDER BY l.id DESC LIMIT ? OFFSET ?""", (*ts, moi_trang, (trang - 1) * moi_trang)):
        d = dict(r)
        truoc = json.loads(d["du_lieu_truoc"]) if d["du_lieu_truoc"] else {}
        sau = json.loads(d["du_lieu_sau"]) if d["du_lieu_sau"] else {}
        khoa = list(dict.fromkeys([*truoc, *sau]))
        d["truong"] = [(k, truoc.get(k), sau.get(k)) for k in khoa
                       if d["thao_tac"] != "Sua" or truoc.get(k) != sau.get(k)]
        if d["thao_tac"] != "Sua":
            d["truong"] = [t for t in d["truong"] if t[1] is not None or t[2] is not None]
        ds.append(d)
    nk = conn.execute("SELECT * FROM nhat_ky_thao_tac WHERE ma_yeu_cau=? ORDER BY id LIMIT 1", (ma_yeu_cau,)).fetchone() if ma_yeu_cau else None
    return {"ds": ds, "tong": tong, "trang": trang, "so_trang": max(1, -(-tong // moi_trang)), "nhat_ky": dict(nk) if nk else None}
