"""Nạp bộ dữ liệu demo CNPM-PSE.G202 từ `data/Bo_du_lieu_quan_ly_can_ho.xlsx` (592 phòng, 3 quản lý, 8 khách,
8 lịch xem, 4 hồ sơ, 4 hợp đồng) và tạo thêm 3 hóa đơn demo (đã thanh toán, chưa thanh toán, quá hạn).

Chạy lại được nhiều lần: mỗi bản ghi tìm theo mã nguồn (mã tòa, mã loại, mã phòng, mã khách, mã lịch, mã hồ sơ,
mã hợp đồng, mã hóa đơn); đã có thì cập nhật thuộc tính mô tả, chưa có mới thêm – không sinh trùng.
Lệnh: flask --app app seed-demo   (hoặc flask --app app init-db để tạo lại CSDL từ đầu với bộ dữ liệu này)
"""
import hashlib
import secrets
import sqlite3
from .services.chinh_sach import SO_THANG_COC   # chính sách: cọc 1 tháng cho mọi phòng (hợp đồng cũ giữ số liệu gốc)
from datetime import date, datetime
from pathlib import Path

from werkzeug.security import generate_password_hash

from .db import MAT_KHAU_MAU
from .migrate import BEN_A_MAC_DINH
from .services import thong_bao
from .services.hop_dong_pdf import tao_pdf_bytes
from .services.ho_so_thue import DON_GIA_DIEN_MAC_DINH, ngay_ket_thuc

TEP_MAC_DINH = Path(__file__).resolve().parent.parent / "data" / "Bo_du_lieu_quan_ly_can_ho.xlsx"
TT_PHONG = {"Trống": "Trong", "Đã cho thuê": "DangThue", "Chờ ký": "DangGiu", "Chờ ký hợp đồng": "DangGiu", "Bảo trì": "DangSuaChua"}
TT_KHACH = {"Chưa thuê": "ChuaThue", "Đang thuê": "DangThue", "Đã thuê": "DaThue"}
TT_LICH = {"Chờ xác nhận": "ChoXacNhan", "Đã xác nhận": "DaHenLich", "Đã xem - không thuê": "KhongThue",
           "Đã xem – không thuê": "KhongThue", "Đã hủy": "DaHuy", "Đã xem": "DongYThue"}
TT_HO_SO = {"Đã xác nhận ký": "DaXacNhanKy", "Đã đồng ý điều khoản": "DaDongY", "Chờ điền": "ChoDien", "Đã điền": "DaDien"}
TT_HD = {"Đã ký": "HieuLuc", "Chờ ký": "ChoKy"}
TT_COC = {"Đã thu": "DaThu", "Chưa thu": "ChuaThu"}
TIEN_NGHI = {"cơ bản": "Điều hòa; Nóng lạnh; Giường, tủ; Bếp nhỏ; Wifi",
             "ban công": "Điều hòa; Nóng lạnh; Giường, tủ; Bếp; Wifi; Ban công",
             "đầy đủ nội thất": "Điều hòa; Nóng lạnh; Sofa; Giường, tủ; Bếp; Máy giặt riêng; Wifi",
             "dịch vụ": "Điều hòa; Nóng lạnh; Giường, tủ; Bếp; Dọn phòng hằng tuần; Wifi"}


def doc_excel(duong_dan: Path) -> dict:
    """Đọc mọi trang tính thành danh sách dict theo dòng tiêu đề."""
    import openpyxl
    wb = openpyxl.load_workbook(duong_dan, read_only=True, data_only=True)
    kq = {}
    for ws in wb.worksheets:
        dong = list(ws.iter_rows(values_only=True))
        if not dong:
            continue
        tieu_de = [str(c).strip() if c is not None else "" for c in dong[0]]
        kq[ws.title] = [dict(zip(tieu_de, r)) for r in dong[1:] if any(c is not None for c in r)]
    wb.close()
    return kq


def _iso(gio: str) -> str:
    return datetime.strptime(str(gio).strip(), "%Y-%m-%d %H:%M").isoformat(timespec="minutes")


def _tien_nghi(ten_loai: str) -> str:
    for k, v in TIEN_NGHI.items():
        if k in ten_loai:
            return v
    return TIEN_NGHI["cơ bản"]


def seed_pse(conn: sqlite3.Connection, duong_dan: Path | str | None = None) -> dict:
    """Trả về số bản ghi mới thêm theo từng loại (lần chạy lại: toàn 0)."""
    du = doc_excel(Path(duong_dan or TEP_MAC_DINH))
    them = {k: 0 for k in ("toa", "quan_ly", "loai", "phong", "khach", "lich", "ho_so", "hop_dong", "tai_khoan", "hoa_don", "thong_bao")}
    pw = generate_password_hash(MAT_KHAU_MAU)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("BEGIN IMMEDIATE")
    try:
        # ---------------- Tòa nhà và quản lý
        for t in du["ToaNha"]:
            if conn.execute("SELECT 1 FROM toa_nha WHERE ma=?", (t["Mã tòa"],)).fetchone():
                conn.execute("UPDATE toa_nha SET ten=?, dia_chi=?, so_tang=?, phong_moi_tang=?, ma_quan_ly=? WHERE ma=?",
                             (t["Tên tòa"], t["Địa chỉ điểm hẹn mẫu"], t["Số tầng"], t["Phòng mỗi tầng"], t["Mã quản lý"], t["Mã tòa"]))
            else:
                conn.execute("INSERT INTO toa_nha(ma, ten, dia_chi, so_tang, phong_moi_tang, ma_quan_ly) VALUES (?,?,?,?,?,?)",
                             (t["Mã tòa"], t["Tên tòa"], t["Địa chỉ điểm hẹn mẫu"], t["Số tầng"], t["Phòng mỗi tầng"], t["Mã quản lý"]))
                them["toa"] += 1
        ql = {}
        for q in du["QuanLy"]:
            ten = q["Mã quản lý"].lower()
            r = conn.execute("SELECT id FROM tai_khoan WHERE ten_dang_nhap=?", (ten,)).fetchone()
            if r:
                conn.execute("UPDATE tai_khoan SET pham_vi=?, ho_ten=?, email=?, ma_nhan_vien=? WHERE id=?",
                             (q["Mã tòa"], q["Tên mẫu"], q["Email demo"], q["Mã quản lý"], r[0]))
                ql[q["Mã quản lý"]] = r[0]
            else:
                ql[q["Mã quản lý"]] = conn.execute("""INSERT INTO tai_khoan(ten_dang_nhap, mat_khau_ma_hoa, vai_tro, pham_vi, ho_ten, email,
                                                      ma_nhan_vien) VALUES (?,?, 'QuanLy', ?,?,?,?)""",
                                                   (ten, pw, q["Mã tòa"], q["Tên mẫu"], q["Email demo"], q["Mã quản lý"])).lastrowid
                them["quan_ly"] += 1
        conn.execute("UPDATE tai_khoan SET chuc_vu='QuanLyToa' WHERE id IN (%s)" % ",".join("?" * len(ql)), list(ql.values()))

        # ---------------- Tài khoản quản trị (mọi tòa) và nhân viên vận hành (tòa A) – không có trong tệp Excel
        moi_toa = ",".join(sorted(t["Mã tòa"] for t in du["ToaNha"]))
        for ten, cv, pv, ho_ten, ma_nv in (("admin", "QuanTri", moi_toa, "Quản trị hệ thống (demo)", "AD01"),
                                           ("nv01", "NhanVien", "A", "Nhân viên vận hành tòa A (demo)", "NV01")):
            r = conn.execute("SELECT id FROM tai_khoan WHERE ten_dang_nhap=?", (ten,)).fetchone()
            if r:
                conn.execute("UPDATE tai_khoan SET chuc_vu=?, pham_vi=? WHERE id=?", (cv, pv, r[0]))
            else:
                conn.execute("""INSERT INTO tai_khoan(ten_dang_nhap, mat_khau_ma_hoa, vai_tro, pham_vi, ho_ten, ma_nhan_vien, chuc_vu)
                                VALUES (?,?, 'QuanLy', ?,?,?,?)""", (ten, pw, pv, ho_ten, ma_nv, cv))
                them["tai_khoan"] += 1

        # ---------------- Loại phòng và 592 phòng
        loai = {}
        for lp in du["LoaiPhong"]:
            loai[lp["Mã loại"]] = lp
            gia_tri = (lp["Mã tòa"], lp["Loại phòng"], lp["Diện tích (m²)"], int(lp["Giá tháng (VND)"]), SO_THANG_COC,
                       int(lp["Phòng từ số"]), int(lp["Đến số"]))
            if conn.execute("SELECT 1 FROM loai_phong WHERE ma=?", (lp["Mã loại"],)).fetchone():
                conn.execute("UPDATE loai_phong SET toa_nha=?, ten=?, dien_tich=?, gia_thue=?, so_thang_coc=?, tu_so=?, den_so=? WHERE ma=?",
                             (*gia_tri, lp["Mã loại"]))
            else:
                conn.execute("INSERT INTO loai_phong(toa_nha, ten, dien_tich, gia_thue, so_thang_coc, tu_so, den_so, ma) VALUES (?,?,?,?,?,?,?,?)",
                             (*gia_tri, lp["Mã loại"]))
                them["loai"] += 1
        co_san = {r[0] for r in conn.execute("SELECT ma_can_ho FROM can_ho")}
        for p in du["Phong"]:
            lp = loai[p["Mã loại"]]
            if p["Mã phòng"] in co_san:
                conn.execute("""UPDATE can_ho SET dien_tich=?, gia_niem_yet=?, loai=?, ma_loai=?, so_thang_coc=? WHERE ma_can_ho=?""",
                             (p["Diện tích (m²)"], int(p["Giá tháng (VND)"]), lp["Loại phòng"], p["Mã loại"], SO_THANG_COC,
                              p["Mã phòng"]))
                continue
            conn.execute("""INSERT INTO can_ho(ma_can_ho, so_can_ho, toa_nha, tang, dien_tich, gia_niem_yet, trang_thai, loai, tien_nghi,
                            mo_ta, ma_loai, so_thang_coc) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                         (p["Mã phòng"], p["Mã phòng"].split("-", 1)[1], p["Mã tòa"], int(p["Tầng"]), p["Diện tích (m²)"],
                          int(p["Giá tháng (VND)"]), TT_PHONG[p["Trạng thái"]], lp["Loại phòng"], _tien_nghi(lp["Loại phòng"]),
                          f"{lp['Loại phòng']} {p['Diện tích (m²)']} m², tầng {int(p['Tầng'])}, phòng số {int(p['Số phòng trên tầng'])}.",
                          p["Mã loại"], SO_THANG_COC))
            them["phong"] += 1
        phong = {r["ma_can_ho"]: dict(r) for r in conn.execute(
            "SELECT c.*, t.ten AS ten_toa, t.dia_chi AS dia_chi_toa FROM can_ho c JOIN toa_nha t ON t.ma=c.toa_nha")}

        # ---------------- Khách hàng
        khach = {}
        ho_so_theo_khach = {h["Mã khách"]: h for h in du.get("HoSoThue", [])}
        hd_theo_khach = {h["Mã khách"]: h for h in du.get("HopDong", [])}
        for k in du["KhachHang"]:
            r = conn.execute("SELECT id FROM khach_thue WHERE ma_khach=?", (k["Mã khách"],)).fetchone()
            if r:
                conn.execute("UPDATE khach_thue SET ho_ten=?, email=?, so_dien_thoai=? WHERE id=?",
                             (k["Tên demo"], k["Email demo"], k["Điện thoại demo"], r[0]))
                khach[k["Mã khách"]] = r[0]
                continue
            hs = ho_so_theo_khach.get(k["Mã khách"])
            da_ky = hd_theo_khach.get(k["Mã khách"], {}).get("Trạng thái ký") == "Đã ký"
            khach[k["Mã khách"]] = conn.execute(
                """INSERT INTO khach_thue(ma_khach, ho_ten, so_giay_to, so_dien_thoai, email, dia_chi, trang_thai) VALUES (?,?,?,?,?,?,?)""",
                (k["Mã khách"], k["Tên demo"], hs["Giấy tờ demo"] if hs and da_ky else None, k["Điện thoại demo"], k["Email demo"],
                 hs["Địa chỉ thường trú demo"] if hs else None, TT_KHACH.get(k["Trạng thái"], "ChuaThue"))).lastrowid
            them["khach"] += 1
        kh_info = {k["Mã khách"]: k for k in du["KhachHang"]}

        # ---------------- Lịch xem
        lich = {}
        ket_qua_hd = {h["Mã hồ sơ"]: h for h in du.get("HopDong", [])}
        hs_theo_lich = {h["Mã lịch"]: h for h in du.get("HoSoThue", [])}
        for lx in du["LichXem"]:
            k = kh_info[lx["Mã khách"]]
            tt = TT_LICH[lx["Trạng thái"]]
            hs = hs_theo_lich.get(lx["Mã lịch"])
            if hs:
                hdx = ket_qua_hd.get(hs["Mã hồ sơ"])
                tt = {"HieuLuc": "DaKy", "ChoKy": "ChoKy"}.get(TT_HD.get(hdx["Trạng thái ký"]) if hdx else None, "DongYThue")
            gio = _iso(lx["Giờ hẹn"])
            r = conn.execute("SELECT id FROM yeu_cau_thue WHERE ma_lich=?", (lx["Mã lịch"],)).fetchone()
            if r:
                lich[lx["Mã lịch"]] = r[0]
                continue
            ql_id = ql[lx["Mã quản lý"]]
            yc_id = conn.execute("""INSERT INTO yeu_cau_thue(ma_tra_cuu, ma_lich, can_ho_id, khach_thue_id, ho_ten, so_dien_thoai, email,
                                    thoi_gian_muon, lich_hen, trang_thai, ly_do_huy, nguoi_xac_nhan_lich, thoi_diem_ket_qua,
                                    nguoi_ghi_ket_qua, ngay_tao) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                                 (_ma_tra_cuu(conn), lx["Mã lịch"], phong[lx["Mã phòng"]]["id"], khach[lx["Mã khách"]], k["Tên demo"],
                                  k["Điện thoại demo"], k["Email demo"], gio, None if tt in ("ChoXacNhan", "DaHuy") else gio, tt,
                                  {"DaHuy": "Khách hủy lịch (dữ liệu mẫu)", "KhongThue": "Khách không thuê sau khi xem (dữ liệu mẫu)"}.get(tt),
                                  None if tt == "ChoXacNhan" else ql_id,
                                  gio if tt in ("KhongThue", "DongYThue", "ChoKy", "DaKy") else None,
                                  ql_id if tt in ("KhongThue", "DongYThue", "ChoKy", "DaKy") else None, gio)).lastrowid
            lich[lx["Mã lịch"]] = yc_id
            them["lich"] += 1
            if lx.get("Tin nhắn xác nhận mẫu"):
                thong_bao.tao(conn, loai="LichXem", yeu_cau_thue_id=yc_id, khach_thue_id=khach[lx["Mã khách"]], nguoi_nhan=k["Tên demo"],
                              dia_chi_nhan=k["Email demo"], tieu_de=f"Xác nhận lịch xem phòng {lx['Mã phòng']}",
                              noi_dung=lx["Tin nhắn xác nhận mẫu"], lien_ket=lx["Google Maps"], nguoi_tao=ql_id, thoi_diem=gio)
                them["thong_bao"] += 1

        # ---------------- Hồ sơ thuê và hợp đồng
        for hs in du.get("HoSoThue", []):
            k = kh_info[hs["Mã khách"]]
            ph = phong[hs["Mã phòng"]]
            dong_y = _iso(hs["Thời điểm đồng ý"]).replace("T", " ") + ":00"
            r = conn.execute("SELECT id, hop_dong_id FROM ho_so_thue WHERE ma_ho_so=?", (hs["Mã hồ sơ"],)).fetchone()
            if r is None:
                hs_id = conn.execute("""INSERT INTO ho_so_thue(ma_ho_so, yeu_cau_thue_id, khach_thue_id, can_ho_id, ma_truy_cap, ho_ten,
                                        so_giay_to, dia_chi, so_dien_thoai, email, so_nguoi_o, ngay_bat_dau, thoi_han_thang,
                                        dieu_khoan_phien_ban, thoi_diem_dong_y, trang_thai, nguoi_cho_phep, ngay_tao)
                                        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                                     (hs["Mã hồ sơ"], lich[hs["Mã lịch"]], khach[hs["Mã khách"]], ph["id"], secrets.token_urlsafe(24),
                                      k["Tên demo"], hs["Giấy tờ demo"], hs["Địa chỉ thường trú demo"], k["Điện thoại demo"],
                                      k["Email demo"], int(hs["Số người ở"]), str(hs["Ngày bắt đầu thuê"])[:10], int(hs["Thời hạn (tháng)"]),
                                      hs["Phiên bản điều khoản"], dong_y, TT_HO_SO[hs["Trạng thái hồ sơ"]],
                                      ql[_ql_toa(du, ph["toa_nha"])], dong_y)).lastrowid
                them["ho_so"] += 1
            else:
                hs_id = r[0]
            hdx = ket_qua_hd.get(hs["Mã hồ sơ"])
            if hdx is None or conn.execute("SELECT 1 FROM hop_dong WHERE ma_hop_dong=?", (hdx["Mã hợp đồng"],)).fetchone():
                continue
            tt = TT_HD[hdx["Trạng thái ký"]]
            bd = date.fromisoformat(str(hs["Ngày bắt đầu thuê"])[:10])
            kt = ngay_ket_thuc(bd, int(hs["Thời hạn (tháng)"]))
            xac_nhan = _iso(hdx["Thời điểm xác nhận"]).replace("T", " ") + ":00" if hdx.get("Thời điểm xác nhận") else None
            ql_ky = ql.get(hdx.get("Quản lý xác nhận")) if hdx.get("Quản lý xác nhận") else None
            hd_id = conn.execute("""INSERT INTO hop_dong(ma_hop_dong, can_ho_id, khach_thue_id, ngay_lap, ngay_bat_dau, ngay_ket_thuc, gia_thue,
                                    tien_coc, so_thang_coc, han_thanh_toan, trang_thai, ngay_ky, ben_a_ten, ben_a_so_giay_to, ben_a_dia_chi,
                                    ben_a_dien_thoai, dia_chi_can_ho, ben_b_ho_ten, ben_b_so_giay_to, ben_b_dia_chi, ben_b_dien_thoai,
                                    ben_b_email, so_nguoi_o, yeu_cau_thue_id, ho_so_thue_id, dieu_khoan_phien_ban, thoi_diem_dong_y,
                                    trang_thai_coc, ten_pdf, nguoi_xac_nhan_ky, thoi_diem_xac_nhan_ky)
                                    VALUES (?,?,?,?,?,?,?,?,?,5,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                                 (hdx["Mã hợp đồng"], ph["id"], khach[hs["Mã khách"]], dong_y[:10], bd.isoformat(), kt.isoformat(),
                                  int(hdx["Giá tháng (VND)"]), int(hdx["Tiền cọc (VND)"]), int(hdx["Số tháng cọc"]), tt,
                                  xac_nhan[:10] if xac_nhan else None, *BEN_A_MAC_DINH,
                                  f"Phòng {ph['ma_can_ho']}, {ph['ten_toa']}, {ph['dia_chi_toa']}", k["Tên demo"], hs["Giấy tờ demo"],
                                  hs["Địa chỉ thường trú demo"], k["Điện thoại demo"], k["Email demo"], int(hs["Số người ở"]),
                                  lich[hs["Mã lịch"]], hs_id, hs["Phiên bản điều khoản"], dong_y, TT_COC[hdx["Trạng thái thu cọc"]],
                                  hdx["Tên PDF dự kiến"], ql_ky, xac_nhan)).lastrowid
            them["hop_dong"] += 1
            conn.execute("INSERT INTO phi_hop_dong(hop_dong_id, loai, ten, don_gia, don_vi) VALUES (?, 'Dien', 'Tiền điện', ?, 'kWh')",
                         (hd_id, DON_GIA_DIEN_MAC_DINH))
            conn.execute("UPDATE ho_so_thue SET hop_dong_id=? WHERE id=?", (hd_id, hs_id))
            conn.execute("UPDATE yeu_cau_thue SET hop_dong_id=? WHERE id=?", (hd_id, lich[hs["Mã lịch"]]))
            conn.execute("""INSERT INTO lich_su_hop_dong(hop_dong_id, su_kien, ngay_ket_thuc_moi, trang_thai_moi, ly_do, thoi_diem)
                            VALUES (?, 'Tao', ?, 'ChoKy', ?, ?)""",
                         (hd_id, kt.isoformat(), f"Khách đồng ý điều khoản {hs['Phiên bản điều khoản']} qua hồ sơ {hs['Mã hồ sơ']} (dữ liệu mẫu)", dong_y))
            if tt == "HieuLuc":
                conn.execute("""INSERT INTO lich_su_hop_dong(hop_dong_id, su_kien, trang_thai_cu, trang_thai_moi, ly_do, nguoi_thuc_hien, thoi_diem)
                                VALUES (?, 'KichHoat', 'ChoKy', 'HieuLuc', 'Quản lý xác nhận hai bên đã ký (dữ liệu mẫu)', ?, ?)""",
                             (hd_id, ql_ky, xac_nhan))
                if not conn.execute("SELECT 1 FROM tai_khoan WHERE khach_thue_id=?", (khach[hs["Mã khách"]],)).fetchone():
                    conn.execute("INSERT INTO tai_khoan(ten_dang_nhap, mat_khau_ma_hoa, vai_tro, khach_thue_id, ho_ten, email) VALUES (?,?, 'KhachThue', ?,?,?)",
                                 (hs["Mã khách"].lower(), pw, khach[hs["Mã khách"]], k["Tên demo"], k["Email demo"]))
                    them["tai_khoan"] += 1
            hd = conn.execute("""SELECT h.*, c.ma_can_ho, c.dien_tich, c.loai FROM hop_dong h JOIN can_ho c ON c.id=h.can_ho_id
                                 WHERE h.id=?""", (hd_id,)).fetchone()
            sha = hashlib.sha256(tao_pdf_bytes(dict(hd))).hexdigest()    # tệp PDF tạo khi tải lần đầu, khớp mã này
            conn.execute("UPDATE hop_dong SET sha256_pdf=?, thoi_diem_tao_pdf=? WHERE id=?", (sha, dong_y, hd_id))

        them["hoa_don"], tb = _hoa_don_demo(conn, ql)
        them["thong_bao"] += tb
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return them


def _ql_toa(du, toa):
    return next(t["Mã quản lý"] for t in du["ToaNha"] if t["Mã tòa"] == toa)


def _ma_tra_cuu(conn) -> str:
    from .services.cho_thue import _sinh_ma
    return _sinh_ma(conn)


# Ba hóa đơn demo kỳ 12/2026 (cùng công thức hoa_don_thang.tinh: tiền phòng theo ngày thuê + điện) cho ba hợp đồng đã ký trong bộ dữ liệu:
# (hợp đồng, ngày lập/phát hành, hạn thanh toán, chỉ số đầu, chỉ số cuối, thanh toán (ngày, mã giao dịch) hoặc None)
HOA_DON_DEMO = [
    ("HD01", "2026-12-01", "2026-12-05", 1250, 1310, ("2026-12-02", "DEMO-HDN-202612-A-0101")),   # đã thanh toán
    ("HD04", "2026-12-01", "2026-12-02", 2100, 2145, None),                                       # quá hạn
    ("HD07", "2026-12-03", "2026-12-10", 3000, 3000, None),                                       # chưa thanh toán (kỳ đầu, 0 kWh)
]


def _hoa_don_demo(conn, ql) -> tuple[int, int]:
    them = tb = 0
    for ma_hd, ngay, han, dau, cuoi, tt in HOA_DON_DEMO:
        hd = conn.execute("""SELECT h.*, c.ma_can_ho, c.toa_nha, k.ho_ten, k.email FROM hop_dong h JOIN can_ho c ON c.id=h.can_ho_id
                             JOIN khach_thue k ON k.id=h.khach_thue_id WHERE h.ma_hop_dong=? AND h.trang_thai='HieuLuc'""", (ma_hd,)).fetchone()
        if hd is None:
            continue
        ma = f"HDN-202612-{hd['ma_can_ho']}"
        if conn.execute("SELECT 1 FROM hoa_don WHERE ma_hoa_don=? OR (hop_dong_id=? AND ky='12/2026')", (ma, hd["id"])).fetchone():
            continue
        from .services import hoa_don_thang
        hd = dict(hd, phi=[dict(r) for r in conn.execute("SELECT loai, ten, don_gia FROM phi_hop_dong WHERE hop_dong_id=?", (hd["id"],))])
        bt = hoa_don_thang.tinh(conn, hd, "12/2026", {"chi_so_dau": str(dau), "chi_so_cuoi": str(cuoi),
                                                       "don_gia_dien": str(DON_GIA_DIEN_MAC_DINH)})
        tong = bt["tong"]
        ql_id = next(v for k, v in ql.items() if conn.execute("SELECT pham_vi FROM tai_khoan WHERE id=?", (v,)).fetchone()[0] == hd["toa_nha"])
        hid = conn.execute("""INSERT INTO hoa_don(ma_hoa_don, hop_dong_id, ky, ngay_lap, han_thanh_toan, tong_tien, trang_thai_phat_hanh,
                              chi_so_dien_dau, chi_so_dien_cuoi, don_gia_dien, gia_thue_ap_dung, noi_dung_ck)
                              VALUES (?,?, '12/2026', ?,?,?, 'Nhap', ?,?,?,?,?)""",
                           (ma, hd["id"], ngay, han, tong, dau, cuoi, DON_GIA_DIEN_MAC_DINH, hd["gia_thue"],
                            f"PSE 202612 {hd['ma_can_ho'].replace('-', '')}")).lastrowid
        hoa_don_thang._ghi_dong(conn, hid, bt)
        conn.execute("UPDATE hoa_don SET trang_thai_phat_hanh='DaPhatHanh', ngay_phat_hanh=?, nguoi_phat_hanh=? WHERE id=?", (ngay, ql_id, hid))
        thong_bao.tao(conn, loai="HoaDon", khach_thue_id=hd["khach_thue_id"], hoa_don_id=hid, nguoi_nhan=hd["ho_ten"], dia_chi_nhan=hd["email"],
                      tieu_de=f"Hóa đơn {ma} kỳ 12/2026",
                      noi_dung=f"Hóa đơn kỳ 12/2026: tổng phải trả {tong:,} đ, hạn thanh toán "
                               f"{date.fromisoformat(han):%d/%m/%Y}. Mở mục Hóa đơn và bấm “Thanh toán” để lấy mã QR.".replace(",", "."),
                      nguoi_tao=ql_id, thoi_diem=ngay + " 08:00:00")
        them += 1
        tb += 1
        if tt:
            conn.execute("""INSERT INTO thanh_toan(hoa_don_id, ngay_thanh_toan, so_tien, phuong_thuc, ghi_chu, nguoi_ghi_nhan, thoi_diem_ghi,
                            ma_giao_dich, nguon_xac_nhan) VALUES (?,?,?, 'ChuyenKhoan', 'Ghi nhận mẫu (QR demo) – dữ liệu demo', ?, ?, ?, 'MoPhongDemo')""",
                         (hid, tt[0], tong, ql_id, tt[0] + " 09:30:00", tt[1]))
            conn.execute("UPDATE hoa_don SET trang_thai='DaThanhToan' WHERE id=?", (hid,))
    return them, tb
