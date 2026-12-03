"""UC-DN-01/UC-HDA-01 theo QD-01..QD-08; dùng trên DB đã MIG-001.

Không gọi init_db() để nâng cấp DB có dữ liệu. Các hàm ghi luôn dùng
BEGIN IMMEDIATE / COMMIT / ROLLBACK và kiểm tra quyền ở tầng service.
"""
import calendar
import re
import sqlite3
from datetime import date, timedelta
from decimal import Decimal

from . import LoiNghiepVu
from .phan_quyen import kiem_tra_can_ho, yeu_cau_quan_ly
from .tinh_phi import LoiTinhPhi, _chi_so, _tien, tinh_phi_ky


def _ky(ky):
    if not isinstance(ky, str) or not re.fullmatch(r"(?:0[1-9]|1[0-2])/\d{4}", ky):
        raise LoiNghiepVu("Kỳ phải ở dạng MM/YYYY", "DN-01")
    thang, nam = map(int, ky.split("/"))
    if not 1 <= nam <= 9999:
        raise LoiNghiepVu("Năm không hợp lệ", "DN-01")
    dau = date(nam, thang, 1)
    cuoi = date(nam, thang, calendar.monthrange(nam, thang)[1])
    return dau, cuoi


def _ngay(ngay, ten):
    if not isinstance(ngay, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", ngay):
        raise LoiNghiepVu(f"{ten} phải theo YYYY-MM-DD", "DL")
    try:
        return date.fromisoformat(ngay)
    except ValueError as e:
        raise LoiNghiepVu(f"{ten} không hợp lệ", "DL") from e


def _so(gia_tri, ten, *, duong=False):
    try:
        return int(_tien(gia_tri, ten, duong=duong))
    except LoiTinhPhi as e:
        raise LoiNghiepVu(str(e), "DL") from e


def _chiso(gia_tri, ten):
    try:
        return _chi_so(gia_tri, ten)
    except LoiTinhPhi as e:
        raise LoiNghiepVu(str(e), "DN-02") from e


def _bat_dau(conn):
    if conn.in_transaction:
        raise RuntimeError("Kết nối phải ở chế độ autocommit (isolation_level=None)")
    conn.execute("BEGIN IMMEDIATE")


def _phai_co_migration(conn):
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='chi_so_dien_nuoc'").fetchone() is None:
        raise LoiNghiepVu("CSDL chưa được áp dụng MIG-001 trên bản sao", "MIG-001")


def ghi_chi_so(conn, tk, *, can_ho_id, ky, dien_cu, dien_moi, nuoc_cu, nuoc_moi,
                ngay_ghi, ghi_chu="", xac_nhan_cung_cong_to=False):
    """Ghi một cặp điện+nước duy nhất/căn hộ/kỳ; kiểm tra lịch sử kỳ trước."""
    yeu_cau_quan_ly(tk)
    dau, cuoi = _ky(ky)
    if _ngay(ngay_ghi, "Ngày chốt chỉ số") != cuoi:
        raise LoiNghiepVu("Theo QD-01, ngày chốt chỉ số phải là ngày cuối kỳ", "QD-01")
    if not xac_nhan_cung_cong_to:
        raise LoiNghiepVu("Cần xác nhận chỉ số trên cùng công tơ; nếu thay công tơ phải đối chiếu thủ công", "QD-02")
    dc, dm, nc, nm = (_chiso(dien_cu, "Điện cũ"), _chiso(dien_moi, "Điện mới"),
                      _chiso(nuoc_cu, "Nước cũ"), _chiso(nuoc_moi, "Nước mới"))
    if dm < dc or nm < nc:
        raise LoiNghiepVu("Chỉ số mới không được nhỏ hơn chỉ số cũ", "DN-02")
    _phai_co_migration(conn)
    _bat_dau(conn)
    try:
        kiem_tra_can_ho(conn, tk, int(can_ho_id))
        if conn.execute("SELECT 1 FROM chi_so_dien_nuoc WHERE can_ho_id=? AND ky=?", (can_ho_id, ky)).fetchone():
            raise LoiNghiepVu("Đã có chỉ số cho căn hộ và kỳ này", "DN-02")
        truoc = dau - timedelta(days=1)
        ky_truoc = truoc.strftime("%m/%Y")
        hang_truoc = conn.execute("SELECT dien_moi,nuoc_moi FROM chi_so_dien_nuoc WHERE can_ho_id=? AND ky=?",
                                 (can_ho_id, ky_truoc)).fetchone()
        lich_su = conn.execute("SELECT ky FROM chi_so_dien_nuoc WHERE can_ho_id=?", (can_ho_id,)).fetchall()
        if hang_truoc is not None:
            if (dc != Decimal(str(hang_truoc["dien_moi"])) or nc != Decimal(str(hang_truoc["nuoc_moi"]))):
                raise LoiNghiepVu("Chỉ số cũ phải bằng chỉ số mới của kỳ trước; không tự suy đoán thay công tơ", "QD-02")
        elif lich_su:
            raise LoiNghiepVu("Thiếu chỉ số kỳ liền trước hoặc đang nhập ngược kỳ; cần đối chiếu trước", "QD-02")
        elif not ghi_chu.strip():
            raise LoiNghiepVu("Kỳ đầu phải ghi chú căn cứ chỉ số bàn giao", "QD-02")
        cur = conn.execute("""INSERT INTO chi_so_dien_nuoc
            (can_ho_id,ky,dien_cu,dien_moi,nuoc_cu,nuoc_moi,ngay_ghi,nguoi_ghi,ghi_chu)
            VALUES (?,?,?,?,?,?,?,?,?)""", (can_ho_id, ky, float(dc), float(dm), float(nc), float(nm),
                                          ngay_ghi, tk["id"], ghi_chu.strip() or None))
        conn.execute("COMMIT")
        return cur.lastrowid
    except Exception:
        conn.execute("ROLLBACK")
        raise


def ghi_cau_hinh_phi(conn, tk, *, hop_dong_id, ky, don_gia_dien, don_gia_nuoc, phi_dich_vu):
    """Tạo cấu hình giá riêng cho từng hợp đồng/kỳ; không tự gán giá demo."""
    yeu_cau_quan_ly(tk)
    _ky(ky)
    d = _so(don_gia_dien, "Đơn giá điện")
    n = _so(don_gia_nuoc, "Đơn giá nước")
    p = _so(phi_dich_vu, "Phí dịch vụ")
    _phai_co_migration(conn)
    _bat_dau(conn)
    try:
        hop = conn.execute("SELECT can_ho_id FROM hop_dong WHERE id=?", (hop_dong_id,)).fetchone()
        if hop is None:
            raise LoiNghiepVu("Không tìm thấy hợp đồng", "HD-01")
        kiem_tra_can_ho(conn, tk, hop["can_ho_id"])
        if conn.execute("SELECT 1 FROM cau_hinh_phi_ky WHERE hop_dong_id=? AND ky=?", (hop_dong_id, ky)).fetchone():
            raise LoiNghiepVu("Đã có cấu hình phí của hợp đồng/kỳ; không tự ghi đè", "QD-03")
        cur = conn.execute("""INSERT INTO cau_hinh_phi_ky
             (hop_dong_id,ky,don_gia_dien,don_gia_nuoc,phi_dich_vu,nguoi_xac_nhan)
             VALUES (?,?,?,?,?,?)""", (hop_dong_id, ky, d, n, p, tk["id"]))
        conn.execute("COMMIT")
        return cur.lastrowid
    except Exception:
        conn.execute("ROLLBACK")
        raise


def lap_hoa_don(conn, tk, *, hop_dong_id, ky, ngay_lap):
    """Phát hành hóa đơn và nguồn bất biến trong 1 transaction; không sửa hóa đơn cũ."""
    yeu_cau_quan_ly(tk)
    dau, cuoi = _ky(ky)
    ngay = _ngay(ngay_lap, "Ngày lập")
    thang_sau = cuoi + timedelta(days=1)
    if ngay < thang_sau:
        raise LoiNghiepVu("Chỉ được lập hóa đơn từ ngày 01 tháng sau kỳ", "QD-01")
    if ngay > date.today():
        raise LoiNghiepVu("Ngày lập hóa đơn không được ở tương lai", "QD-01")
    _phai_co_migration(conn)
    _bat_dau(conn)
    try:
        hop = conn.execute("""SELECT h.*, c.ma_can_ho FROM hop_dong h
            JOIN can_ho c ON c.id=h.can_ho_id WHERE h.id=?""", (hop_dong_id,)).fetchone()
        if hop is None or hop["trang_thai"] == "Nhap":
            raise LoiNghiepVu("Hợp đồng chưa tồn tại hoặc chưa được kích hoạt", "HDA-01")
        kiem_tra_can_ho(conn, tk, hop["can_ho_id"])
        bd = max(dau, _ngay(hop["ngay_bat_dau"], "Ngày bắt đầu hợp đồng"))
        kt = min(cuoi, _ngay(hop["ngay_ket_thuc"], "Ngày kết thúc hợp đồng"))
        if bd > kt:
            raise LoiNghiepVu("Hợp đồng không phát sinh thuê trong kỳ", "QD-06")
        other = conn.execute("""SELECT COUNT(*) FROM hop_dong
            WHERE can_ho_id=? AND id!=? AND trang_thai!='Nhap'
              AND ngay_bat_dau<=? AND ngay_ket_thuc>=?""",
            (hop["can_ho_id"], hop_dong_id, cuoi.isoformat(), dau.isoformat())).fetchone()[0]
        if other:
            raise LoiNghiepVu("Có nhiều hợp đồng phát sinh trên cùng căn hộ/kỳ; chặn phân bổ tự động", "QD-06")
        if conn.execute("""SELECT 1 FROM hoa_don hd JOIN hop_dong h ON h.id=hd.hop_dong_id
            WHERE h.can_ho_id=? AND hd.ky=?""", (hop["can_ho_id"], ky)).fetchone():
            raise LoiNghiepVu("Căn hộ đã có hóa đơn trong kỳ", "HDA-01")
        chi_so = conn.execute("SELECT * FROM chi_so_dien_nuoc WHERE can_ho_id=? AND ky=?",
                              (hop["can_ho_id"], ky)).fetchone()
        gia = conn.execute("SELECT * FROM cau_hinh_phi_ky WHERE hop_dong_id=? AND ky=?",
                           (hop_dong_id, ky)).fetchone()
        if chi_so is None or gia is None:
            raise LoiNghiepVu("Chưa đủ chỉ số điện nước hoặc cấu hình phí của kỳ", "HDA-01")
        try:
            so = tinh_phi_ky(ky=ky, dien_cu=str(chi_so["dien_cu"]), dien_moi=str(chi_so["dien_moi"]),
                nuoc_cu=str(chi_so["nuoc_cu"]), nuoc_moi=str(chi_so["nuoc_moi"]),
                don_gia_dien=gia["don_gia_dien"], don_gia_nuoc=gia["don_gia_nuoc"],
                gia_thue=hop["gia_thue"], phi_dich_vu=gia["phi_dich_vu"],
                tu_ngay=bd.isoformat(), den_ngay=kt.isoformat())
        except LoiTinhPhi as e:
            raise LoiNghiepVu(str(e), "HDA-01") from e
        if so["tong_tien"] <= 0:
            raise LoiNghiepVu("Hóa đơn phải có số tiền dương", "HDA-01")
        han_ngay = min(int(hop["han_thanh_toan"]), calendar.monthrange(thang_sau.year, thang_sau.month)[1])
        han = date(thang_sau.year, thang_sau.month, han_ngay).isoformat()
        ma = f"HDN-{dau:%Y%m}-{hop['can_ho_id']}-{hop_dong_id}"
        cur = conn.execute("""INSERT INTO hoa_don
            (ma_hoa_don,hop_dong_id,ky,ngay_lap,han_thanh_toan,tong_tien,trang_thai)
            VALUES (?,?,?,?,?,?,'ChuaThanhToan')""",
            (ma, hop_dong_id, ky, ngay.isoformat(), han, so["tong_tien"]))
        hoa_don_id = cur.lastrowid
        ty_le = so["so_ngay_thue"] / so["so_ngay_thang"]
        for ten, luong, don_gia in (
            ("TienThue", ty_le, hop["gia_thue"]),
            ("Dien", float(Decimal(so["dien_tieu_thu"])), gia["don_gia_dien"]),
            ("Nuoc", float(Decimal(so["nuoc_tieu_thu"])), gia["don_gia_nuoc"]),
            ("DichVuKhac", ty_le, gia["phi_dich_vu"]),
        ):
            conn.execute("""INSERT INTO chi_tiet_hoa_don
                (hoa_don_id,khoan_muc,so_luong,don_gia,thanh_tien) VALUES (?,?,?,?,?)""",
                (hoa_don_id, ten, luong, don_gia, so["khoan"][ten]))
        conn.execute("""INSERT INTO nguon_lap_hoa_don
            (hoa_don_id,chi_so_id,cau_hinh_phi_id,tu_ngay,den_ngay,so_ngay_thue,so_ngay_thang)
            VALUES (?,?,?,?,?,?,?)""", (hoa_don_id, chi_so["id"], gia["id"], so["tu_ngay"],
                                           so["den_ngay"], so["so_ngay_thue"], so["so_ngay_thang"]))
        conn.execute("COMMIT")
        return {"id": hoa_don_id, "ma_hoa_don": ma, "ky": ky, **so}
    except Exception:
        conn.execute("ROLLBACK")
        raise
