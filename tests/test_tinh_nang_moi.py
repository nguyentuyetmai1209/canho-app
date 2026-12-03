"""TC-TN: kiểm thử các tính năng nâng cấp – cảnh báo tự động, sơ đồ căn hộ, dashboard phân tích, trả phòng & quyết toán cọc."""
from datetime import date, datetime, timedelta

from app.services import canh_bao, tra_phong
from app.services.tinh_phi import tinh_phi_ky
from tests.test_pse import app, mot  # noqa: F401  (fixture bộ dữ liệu CNPM-PSE.G202)


def _tk(conn, ten):
    return dict(mot(conn, "SELECT * FROM tai_khoan WHERE ten_dang_nhap=?", ten))


def _hd(conn, ma):
    return mot(conn, "SELECT id FROM hop_dong WHERE ma_hop_dong=?", ma)[0]


# ---------------------------------------------------------------- Cảnh báo tự động
def test_TC_TN_01_canh_bao_theo_muc_do_va_pham_vi(conn):
    han = date.fromisoformat(mot(conn, "SELECT han_thanh_toan FROM hoa_don WHERE hop_dong_id=?", _hd(conn, "HD04"))[0])  # C-0105 chưa thu
    bay_gio = datetime.combine(han + timedelta(days=2), datetime.min.time()).replace(hour=9)
    yc = mot(conn, "SELECT id FROM yeu_cau_sua_chua LIMIT 1")[0]
    conn.execute("UPDATE yeu_cau_sua_chua SET trang_thai='DaTiepNhan', muc_uu_tien='Gap', ngay_gui=? WHERE id=?",
                 ((datetime.now() - timedelta(days=5)).isoformat(timespec="seconds"), yc))
    conn.execute("DELETE FROM lich_su_xu_ly WHERE yeu_cau_id=?", (yc,))
    ds = canh_bao.canh_bao(conn, _tk(conn, "admin"), bay_gio)
    ma = [n["ma"] for n in ds]
    assert "qua_han" in ma and "sc_gap" in ma
    muc = [n["muc"] for n in ds]
    assert muc == sorted(muc, key=lambda m: ("NghiemTrong", "ChuY", "ThongTin").index(m))   # nghiêm trọng trước
    qh = next(n for n in ds if n["ma"] == "qua_han")
    assert qh["ds"][0]["chu"][1] == "quá hạn 2 ngày"
    # ql01 chỉ quản lý tòa A → không thấy hóa đơn quá hạn của tòa C
    assert "qua_han" not in [n["ma"] for n in canh_bao.canh_bao(conn, _tk(conn, "ql01"), bay_gio)]


def test_TC_TN_02_nhac_hoa_don_khong_trung(conn):
    conn.execute("DELETE FROM thong_bao WHERE loai='HoaDon'")
    han = date.fromisoformat(mot(conn, "SELECT han_thanh_toan FROM hoa_don WHERE hop_dong_id=?", _hd(conn, "HD04"))[0])
    lan1 = canh_bao.nhac_hoa_don(conn, han - timedelta(days=2))
    assert [m for _, m, _ in lan1] == ["sap_han"]
    assert canh_bao.nhac_hoa_don(conn, han - timedelta(days=1)) == []      # chạy lại không sinh trùng
    assert [m for _, m, _ in canh_bao.nhac_hoa_don(conn, han + timedelta(days=1))] == ["qua_han"]   # mốc quá hạn là thông báo riêng
    tb = mot(conn, "SELECT * FROM thong_bao WHERE loai='HoaDon' AND tieu_de LIKE '%quá hạn%'")
    assert tb["khach_thue_id"] and "7.971.000 đ" in tb["noi_dung"]


def test_TC_TN_03_trang_tong_quan_hien_canh_bao(client, conn, login):
    han = date.fromisoformat(mot(conn, "SELECT han_thanh_toan FROM hoa_don WHERE hop_dong_id=?", _hd(conn, "HD04"))[0])
    login("ql03")
    t = client.get("/").get_data(as_text=True)
    assert "Cảnh báo tự động" in t and f"quá hạn {(date.today() - han).days} ngày" in t
    assert mot(conn, "SELECT COUNT(*) FROM thong_bao WHERE loai='HoaDon' AND tieu_de LIKE '%đã quá hạn%'")[0] == 1


# ---------------------------------------------------------------- Sơ đồ căn hộ & dashboard
def test_TC_TN_04_so_do_can_ho_va_pham_vi(client, conn, login):
    login("ql01")
    t = client.get("/quan-ly/so-do").get_data(as_text=True)
    assert "A-0101" in t and "C-0105" not in t
    c = mot(conn, "SELECT id FROM can_ho WHERE ma_can_ho='C-0105'")[0]
    assert client.get(f"/quan-ly/so-do/can/{c}?manh=1").status_code == 403      # ngoài phạm vi: chặn ở backend
    a = mot(conn, "SELECT id FROM can_ho WHERE ma_can_ho='A-0101'")[0]
    t = client.get(f"/quan-ly/so-do/can/{a}?manh=1").get_data(as_text=True)
    assert "HD01" in t


def test_TC_TN_05_dashboard_phan_tich(client, conn, login):
    login("admin")
    t = client.get("/quan-ly/dashboard?ky=12/2026").get_data(as_text=True)
    assert "Doanh thu dự kiến và thực tế" in t and "So sánh hiệu quả giữa các tòa" in t and "Dòng tiền thu – chi" in t
    from app.services.bao_cao import phan_tich
    pt = phan_tich(conn, _tk(conn, "admin"), "12/2026")
    assert {s["toa"] for s in pt["so_sanh"]} == {"A", "B", "C"}
    assert pt["chuoi"][-1]["thuc_thu"] == 4_428_000                  # A-0101 đã thanh toán trong tháng 12


# ---------------------------------------------------------------- Trả phòng & quyết toán cọc
def _form(**k):
    f = {"ngay_tra_phong": date.today().isoformat(), "chi_so_dien_dau": "2145", "chi_so_dien_chot": "2160",
         "hang_muc": ["Cửa, khóa", "Tường"], "tinh_trang": ["Tot", "HuHong"], "chi_phi": ["0", "500000"],
         "ghi_chu_hm": ["", "Vết nứt"], "buoc": "xem"}
    f.update(k)
    return f


def test_TC_TN_06_quyet_toan_can_tru_cong_no_va_hoan_coc(client, conn, login):
    """C-0105: cọc 15.600.000 − nợ 7.971.000 − điện 15 kWh × 3.800 − hư hỏng 500.000 = hoàn 7.072.000."""
    hd04 = _hd(conn, "HD04")
    login("ql03")
    t = client.post(f"/quan-ly/hop-dong/{hd04}/tra-phong", data=_form()).get_data(as_text=True)
    assert "7.072.000 đ" in t and "Hoàn lại cho khách" in t
    assert mot(conn, "SELECT trang_thai FROM hop_dong WHERE id=?", hd04)[0] == "HieuLuc"            # tính thử chưa ghi
    r = client.post(f"/quan-ly/hop-dong/{hd04}/tra-phong", data=_form(buoc="lap"))
    assert r.status_code == 302
    q = mot(conn, "SELECT * FROM quyet_toan_tra_phong WHERE hop_dong_id=?", hd04)
    assert (q["tien_hoan"], q["khach_tra_them"], q["cong_no_hoa_don"], q["tien_dien_nuoc_cuoi"], q["khau_tru_hu_hong"]) == \
        (7_072_000, 0, 7_971_000, 57_000, 500_000)
    hoa_don = mot(conn, "SELECT * FROM hoa_don WHERE hop_dong_id=?", hd04)
    assert hoa_don["trang_thai"] == "DaThanhToan"
    tt = mot(conn, "SELECT phuong_thuc, nguon_xac_nhan, so_tien FROM thanh_toan WHERE hoa_don_id=?", hoa_don["id"])
    assert tuple(tt) == ("CanTruCoc", "QuyetToanCoc", 7_971_000)
    assert mot(conn, "SELECT trang_thai FROM hop_dong WHERE id=?", hd04)[0] == "DaKetThuc"
    assert mot(conn, "SELECT c.trang_thai FROM can_ho c JOIN hop_dong h ON h.can_ho_id=c.id WHERE h.id=?", hd04)[0] == "DangSuaChua"
    assert mot(conn, "SELECT tien_coc_hoan FROM ket_thuc_hop_dong WHERE hop_dong_id=?", hd04)[0] == 7_072_000
    assert mot(conn, "SELECT COUNT(*) FROM hang_muc_kiem_tra WHERE hop_dong_id=?", hd04)[0] == 2
    assert mot(conn, "SELECT COUNT(*) FROM thong_bao WHERE tieu_de LIKE 'Quyết toán trả phòng%'")[0] == 1
    t = client.get(f"/quan-ly/hop-dong/{hd04}").get_data(as_text=True)
    assert "Quyết toán trả phòng" in t and "Vết nứt" in t
    assert "Cấn trừ tiền cọc" in client.get(f"/hoa-don/{hoa_don['id']}").get_data(as_text=True)
    # Lập lại → bị từ chối (hợp đồng đã kết thúc)
    r = client.post(f"/quan-ly/hop-dong/{hd04}/tra-phong", data=_form(buoc="lap"))
    assert r.status_code == 302 and mot(conn, "SELECT COUNT(*) FROM quyet_toan_tra_phong")[0] == 1


def test_TC_TN_07_quyet_toan_tinh_ngay_chua_lap_hoa_don_va_tra_them(conn):
    """Hợp đồng chưa có hóa đơn: tiền phòng tính theo ngày qua các tháng (cùng lõi tinh_phi_ky); cọc không đủ → khách trả thêm."""
    hom_nay = date.today()
    bd = (hom_nay.replace(day=1) - timedelta(days=1)).replace(day=10)               # ngày 10 tháng trước
    c = mot(conn, "SELECT id FROM can_ho WHERE ma_can_ho='A-0102'")[0]
    kh = mot(conn, "SELECT id FROM khach_thue LIMIT 1")[0]
    conn.execute("""INSERT INTO hop_dong(ma_hop_dong, can_ho_id, khach_thue_id, ngay_lap, ngay_bat_dau, ngay_ket_thuc, gia_thue, tien_coc,
                    han_thanh_toan, trang_thai, trang_thai_coc) VALUES ('HDTP', ?, ?, ?, ?, ?, 6000000, 1000000, 5, 'HieuLuc', 'DaThu')""",
                 (c, kh, bd.isoformat(), bd.isoformat(), (bd + timedelta(days=365)).isoformat()))
    hd = _hd(conn, "HDTP")
    qt = tra_phong.tinh_quyet_toan(conn, _tk(conn, "ql01"), hd, _form(chi_so_dien_dau="100", chi_so_dien_chot="110",
                                                                       hang_muc=[], tinh_trang=[], chi_phi=[], ghi_chu_hm=[]))
    k1 = tinh_phi_ky(ky=f"{bd.month:02d}/{bd.year}", dien_cu="0", dien_moi="0", nuoc_cu="0", nuoc_moi="0", don_gia_dien=3800,
                     don_gia_nuoc=0, gia_thue=6_000_000, phi_dich_vu=0, tu_ngay=bd.isoformat(),
                     den_ngay=(hom_nay.replace(day=1) - timedelta(days=1)).isoformat())
    k2 = tinh_phi_ky(ky=f"{hom_nay.month:02d}/{hom_nay.year}", dien_cu="0", dien_moi="0", nuoc_cu="0", nuoc_moi="0", don_gia_dien=3800,
                     don_gia_nuoc=0, gia_thue=6_000_000, phi_dich_vu=0, tu_ngay=hom_nay.replace(day=1).isoformat(),
                     den_ngay=hom_nay.isoformat())
    assert qt["tien_phong_cuoi"] == k1["tong_tien"] + k2["tong_tien"]
    assert qt["so_ngay_chua_tinh"] == k1["so_ngay_thue"] + k2["so_ngay_thue"]
    assert qt["tien_dien_nuoc_cuoi"] == 38_000
    assert qt["tien_hoan"] == 0 and qt["khach_tra_them"] == qt["tien_phong_cuoi"] + 38_000 - 1_000_000


def test_TC_TN_08_quyet_toan_kiem_tra_dau_vao(client, conn, login):
    hd04 = _hd(conn, "HD04")
    login("ql03")
    for sai, thong_diep in ((dict(chi_so_dien_chot="2100"), "không được nhỏ hơn"),
                            (dict(chi_so_dien_chot="nan"), "Chỉ số điện chốt"),
                            (dict(ngay_tra_phong=(date.today() + timedelta(days=1)).isoformat()), "không được sau hôm nay"),
                            (dict(tinh_trang=["Tot", "Tot"]), "Tốt thì không khấu trừ"),
                            (dict(chi_phi=["0", "-5"]), "số nguyên VNĐ không âm")):
        r = client.post(f"/quan-ly/hop-dong/{hd04}/tra-phong", data=_form(buoc="lap", **sai))
        assert r.status_code == 400 and thong_diep in r.get_data(as_text=True), sai
    assert mot(conn, "SELECT COUNT(*) FROM quyet_toan_tra_phong")[0] == 0
    # Hợp đồng chưa thu cọc (HD07) → yêu cầu ghi nhận thu cọc trước
    login("ql02")
    r = client.post(f"/quan-ly/hop-dong/{_hd(conn, 'HD07')}/tra-phong", data=_form(chi_so_dien_dau="3000", chi_so_dien_chot="3001"))
    assert "chưa ghi nhận thu cọc" in r.get_data(as_text=True)
    # Ngoài phạm vi tòa
    assert client.get(f"/quan-ly/hop-dong/{hd04}/tra-phong").status_code == 403


# ---------------------------------------------------------------- Audit log trước/sau
def test_TC_TN_09_lich_su_du_lieu_truoc_sau(client, conn, login):
    """Sửa căn hộ qua giao diện → lich_su_du_lieu ghi giá trị trước/sau, liên kết với nhật ký thao tác qua mã request."""
    hd04 = _hd(conn, "HD04")
    login("ql03")
    client.post(f"/quan-ly/hop-dong/{hd04}/tra-phong", data=_form(buoc="lap"))
    nk = mot(conn, "SELECT * FROM nhat_ky_thao_tac WHERE hanh_dong LIKE 'Trả phòng%' ORDER BY id DESC")
    assert nk["ma_yeu_cau"]
    ls = conn.execute("SELECT * FROM lich_su_du_lieu WHERE ma_yeu_cau=?", (nk["ma_yeu_cau"],)).fetchall()
    bang = {(r["bang"], r["thao_tac"]) for r in ls}
    assert {("quyet_toan_tra_phong", "Them"), ("thanh_toan", "Them"), ("hoa_don", "Sua"), ("hop_dong", "Sua"), ("can_ho", "Sua")} <= bang
    assert all(r["tai_khoan_id"] == _tk(conn, "ql03")["id"] for r in ls)
    import json
    hd_sua = next(r for r in ls if r["bang"] == "hop_dong")
    assert json.loads(hd_sua["du_lieu_truoc"])["trang_thai"] == "HieuLuc" and json.loads(hd_sua["du_lieu_sau"])["trang_thai"] == "DaKetThuc"
    # Không lưu bí mật
    login("admin")
    client.post("/doi-mat-khau", data={"mat_khau_cu": "Matkhau@123", "mat_khau_moi": "Matkhau@456", "nhap_lai": "Matkhau@456"})
    assert conn.execute("SELECT COUNT(*) FROM lich_su_du_lieu WHERE du_lieu_sau LIKE '%mat_khau_ma_hoa%' "
                        "OR du_lieu_truoc LIKE '%mat_khau_ma_hoa%'").fetchone()[0] == 0
    # Quản trị xem diff; người khác bị chặn; bảng chỉ thêm
    t = client.get(f"/quan-tri/lich-su-du-lieu?ma_yeu_cau={nk['ma_yeu_cau']}").get_data(as_text=True)
    assert "HieuLuc" in t and "DaKetThuc" in t and "Trả phòng" in t
    assert "thay đổi dữ liệu" in client.get("/quan-tri/nhat-ky").get_data(as_text=True)
    login("ql03")
    assert client.get("/quan-tri/lich-su-du-lieu").status_code == 403
    import sqlite3
    import pytest
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("DELETE FROM lich_su_du_lieu")


# ---------------------------------------------------------------- Tư vấn chọn phòng + hỏi đáp
def test_TC_TN_10_tu_van_chon_phong(client, conn):
    from app.services import tu_van
    from werkzeug.datastructures import MultiDict
    yc = tu_van.doc_yeu_cau(MultiDict([("ngan_sach", "6.000.000"), ("so_nguoi", "2"), ("khu_vuc", "Nam Từ Liêm"),
                                       ("nhu_cau", "ban_cong")]))
    kq = tu_van.goi_y(conn, yc)
    assert kq[0]["loai"]["ma"] == "C2" and kq[0]["diem"] == 100              # 32 m², 6 triệu, ban công, Nam Từ Liêm
    assert all(g["loai"]["gia_thue"] <= 6_600_000 for g in kq)               # vượt > 10% bị loại
    assert all(g["loai"]["dien_tich"] >= 28 * 0.8 for g in kq)
    assert any(not ok and "Vượt ngân sách" in chu for g in kq for ok, chu in g["ly_do"]) or all(
        g["loai"]["gia_thue"] <= 6_000_000 for g in kq)
    t = client.get("/tu-van?ngan_sach=6000000&so_nguoi=2&khu_vuc=Nam+T%E1%BB%AB+Li%C3%AAm&nhu_cau=ban_cong").get_data(as_text=True)
    assert "Studio dịch vụ có ban công" in t and "C-01" in t and "Câu hỏi thường gặp" in t
    t = client.get("/tu-van?ngan_sach=abc").get_data(as_text=True)
    assert "Ngân sách phải là số nguyên" in t
    t = client.get("/tu-van?ngan_sach=1500000").get_data(as_text=True)
    assert "Chưa có loại phòng trống nào khớp" in t
    assert "Tiền cọc là bao nhiêu" in client.get("/tu-van").get_data(as_text=True)
