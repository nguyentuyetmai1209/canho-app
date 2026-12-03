"""TC-BUG: kiểm thử hồi quy cho 7 lỗi trong bảng đề xuất (BUG-01 … BUG-07)."""
from datetime import date, timedelta

from app.services import cho_thue, hoa_don_thang
from app.services.tinh_phi import tinh_phi_ky
from tests.test_pse import app, lap_hop_dong, mo_ho_so, mot  # noqa: F401  (fixture bộ dữ liệu CNPM-PSE.G202)

HD_FORM = {"ky": "2026-12", "chi_so_dau": "1310", "chi_so_cuoi": "1400", "don_gia_dien": "3800", "han_thanh_toan": "2026-12-20",
           "hanh_dong": "xem"}


def _hd(conn, ma):
    return mot(conn, "SELECT id FROM hop_dong WHERE ma_hop_dong=?", ma)[0]


# ---------------------------------------------------------------- BUG-01 / BUG-02: một công thức, đúng thời hạn hợp đồng
def test_TC_BUG_01_hoa_don_thang_dung_chung_loi_tinh_phi(client, conn, login):
    """Bảng tính hóa đơn tháng phải trùng khớp từng khoản với lõi tinh_phi_ky (luồng điện nước) cho cùng đầu vào."""
    login("ql02")
    hd07 = _hd(conn, "HD07")                                   # B-0117, thuê từ 04/12/2026, 14.500.000 đ/tháng
    conn.execute("DELETE FROM chi_tiet_hoa_don WHERE hoa_don_id IN (SELECT id FROM hoa_don WHERE hop_dong_id=? AND trang_thai_phat_hanh='Nhap')", (hd07,))
    hd = cho_thue.xem_hop_dong(conn, mot(conn, "SELECT * FROM tai_khoan WHERE ten_dang_nhap='ql02'"), hd07)
    bt = hoa_don_thang.tinh(conn, hd, "12/2026", {"chi_so_dau": "3000", "chi_so_cuoi": "3045.5", "don_gia_dien": "3800"})
    loi = tinh_phi_ky(ky="12/2026", dien_cu="3000", dien_moi="3045.5", nuoc_cu="0", nuoc_moi="0", don_gia_dien=3800,
                      don_gia_nuoc=0, gia_thue=14_500_000, phi_dich_vu=0, tu_ngay="2026-12-04", den_ngay="2026-12-31")
    assert (bt["tien_phong"], bt["tien_dien"], bt["tong"]) == (loi["khoan"]["TienThue"], loi["khoan"]["Dien"], loi["tong_tien"])
    assert (bt["so_ngay_thue"], bt["so_ngay_thang"], bt["du_thang"]) == (28, 31, False)


def test_TC_BUG_01b_phi_nuoc_va_dich_vu_theo_hop_dong(client, conn, login):
    """Hợp đồng có phí nước + phí cố định: bắt buộc chỉ số nước; dịch vụ tính theo ngày như tiền phòng."""
    hd01 = _hd(conn, "HD01")
    conn.execute("INSERT INTO phi_hop_dong(hop_dong_id, loai, ten, don_gia, don_vi) VALUES (?, 'Nuoc', 'Nước', 25000, 'm³')", (hd01,))
    conn.execute("INSERT INTO phi_hop_dong(hop_dong_id, loai, ten, don_gia, don_vi) VALUES (?, 'CoDinh', 'Phí vệ sinh', 310000, 'tháng')", (hd01,))
    login("ql01")
    f = dict(HD_FORM, hop_dong_id=hd01, ky="2027-01")
    t = client.post("/quan-ly/hoa-don-thang", data=f).get_data(as_text=True)
    assert "Hợp đồng có phí nước" in t                             # thiếu chỉ số nước → báo lỗi trường
    t = client.post("/quan-ly/hoa-don-thang", data=dict(f, chi_so_nuoc_dau="10", chi_so_nuoc_cuoi="14")).get_data(as_text=True)
    assert "Tiền nước" in t and "100.000 đ" in t and "Phí vệ sinh" in t and "310.000 đ" in t


def test_TC_BUG_02_ky_ngoai_thoi_han_hop_dong_bi_tu_choi(client, conn, login):
    login("ql01")
    hd01 = _hd(conn, "HD01")                                   # 01/12/2026 – 30/11/2027
    for ky in ("2026-11", "2027-12"):
        r = client.post("/quan-ly/hoa-don-thang", data=dict(HD_FORM, hop_dong_id=hd01, ky=ky, hanh_dong="luu"))
        assert "nằm ngoài thời hạn hợp đồng" in r.get_data(as_text=True), ky
    assert mot(conn, "SELECT COUNT(*) FROM hoa_don WHERE hop_dong_id=? AND ky IN ('11/2026','12/2027')", hd01)[0] == 0
    t = client.post("/quan-ly/hoa-don-thang", data=dict(HD_FORM, hop_dong_id=hd01, ky="2027-11")).get_data(as_text=True)
    assert "30/30 ngày" in t                                    # tháng cuối hợp đồng: đủ 30 ngày


# ---------------------------------------------------------------- BUG-03: giới hạn đăng nhập sai
def test_TC_BUG_03_tam_khoa_sau_5_lan_sai(client, conn):
    for _ in range(5):
        r = client.post("/dang-nhap", data={"ten_dang_nhap": "kh01", "mat_khau": "sai-mat-khau"})
        assert r.status_code == 200
    r = client.post("/dang-nhap", data={"ten_dang_nhap": "kh01", "mat_khau": "Matkhau@123"})
    assert r.status_code == 429 and "thử lại sau" in r.get_data(as_text=True)
    assert client.get("/hoa-don/").status_code == 302                                     # chưa đăng nhập được
    assert mot(conn, "SELECT COUNT(*) FROM nhat_ky_thao_tac WHERE chi_tiet='Tạm khóa do đăng nhập sai nhiều lần'")[0] == 1
    # Lần bị chặn không kéo dài khóa; tài khoản khác cùng IP vẫn đăng nhập được (chưa tới ngưỡng IP)
    assert client.post("/dang-nhap", data={"ten_dang_nhap": "kh04", "mat_khau": "Matkhau@123"}).status_code == 302
    # Hết cửa sổ khóa (dời thời điểm các lần sai về quá khứ – mô phỏng 16 phút sau)
    conn.execute("DROP TRIGGER trg_nhat_ky_khong_sua")
    conn.execute("UPDATE nhat_ky_thao_tac SET thoi_diem=datetime(thoi_diem, '-16 minutes') WHERE ten_dang_nhap='kh01'")
    client.post("/dang-xuat")
    assert client.post("/dang-nhap", data={"ten_dang_nhap": "kh01", "mat_khau": "Matkhau@123"}).status_code == 302


def test_TC_BUG_03b_chan_theo_dia_chi_ip(app, client):
    app.config["DANG_NHAP_TOI_DA_IP"] = 3
    for ten in ("kh01", "kh04", "kh07"):
        client.post("/dang-nhap", data={"ten_dang_nhap": ten, "mat_khau": "sai"})
    assert client.post("/dang-nhap", data={"ten_dang_nhap": "ql01", "mat_khau": "Matkhau@123"}).status_code == 429


# ---------------------------------------------------------------- BUG-04: vòng đời link hồ sơ
def test_TC_BUG_04_link_ho_so_thu_hoi_cap_lai_het_han(client, conn, login):
    ma, yc, tok = mo_ho_so(client, conn, login)
    assert client.get(f"/ho-so/{tok}").status_code == 200
    het = mot(conn, "SELECT het_han_truy_cap FROM ho_so_thue WHERE yeu_cau_thue_id=?", yc)[0]
    assert het[:10] == (date.today() + timedelta(days=14)).isoformat()
    login("ql02")                                                                       # quản lý tòa khác
    assert client.post(f"/quan-ly/yeu-cau-thue/{yc}/ho-so/thu-hoi").status_code == 403
    client.post("/dang-xuat")
    login("ql01")
    client.post(f"/quan-ly/yeu-cau-thue/{yc}/ho-so/thu-hoi")
    r = client.get(f"/ho-so/{tok}")
    assert r.status_code == 410 and "thu hồi" in r.get_data(as_text=True) and "001199012345" not in r.get_data(as_text=True)
    assert client.post(f"/ho-so/{tok}", data={"ho_ten": "X"}).status_code == 410
    client.post(f"/quan-ly/yeu-cau-thue/{yc}/ho-so/cap-lai")
    moi = mot(conn, "SELECT ma_truy_cap FROM ho_so_thue WHERE yeu_cau_thue_id=?", yc)[0]
    assert moi != tok and client.get(f"/ho-so/{tok}").status_code == 404 and client.get(f"/ho-so/{moi}").status_code == 200
    assert mot(conn, "SELECT COUNT(*) FROM thong_bao WHERE yeu_cau_thue_id=? AND tieu_de LIKE '%(cấp lại)%'", yc)[0] == 1
    conn.execute("UPDATE ho_so_thue SET het_han_truy_cap='2020-01-01T00:00:00' WHERE yeu_cau_thue_id=?", (yc,))
    r = client.get(f"/ho-so/{moi}")
    assert r.status_code == 410 and "hết hạn" in r.get_data(as_text=True)


def test_TC_BUG_04b_link_het_hieu_luc_7_ngay_sau_khi_ky(client, conn, login):
    tok, hd = lap_hop_dong(client, conn, login)
    login("ql01")
    client.post(f"/quan-ly/hop-dong/{hd['id']}/xac-nhan-ky", data={"ngay_ky": date.today().isoformat()})
    het = mot(conn, "SELECT het_han_truy_cap, trang_thai FROM ho_so_thue WHERE ma_truy_cap=?", tok)
    assert het[1] == "DaXacNhanKy" and het[0][:10] == (date.today() + timedelta(days=7)).isoformat()
    yc = mot(conn, "SELECT yeu_cau_thue_id FROM ho_so_thue WHERE ma_truy_cap=?", tok)[0]
    client.post(f"/quan-ly/yeu-cau-thue/{yc}/ho-so/cap-lai")                            # đã ký → không cấp lại
    assert mot(conn, "SELECT ma_truy_cap FROM ho_so_thue WHERE yeu_cau_thue_id=?", yc)[0] == tok


# ---------------------------------------------------------------- BUG-05: khách hết hợp đồng không cập nhật sửa chữa cũ
def test_TC_BUG_05_khach_het_hop_dong_khong_phan_hoi_sua_chua(client, conn, login):
    yc = mot(conn, "SELECT id FROM yeu_cau_sua_chua WHERE khach_thue_id=(SELECT id FROM khach_thue WHERE ma_khach='KH01')")[0]
    login("ql01")
    for moi, them in (("DaTiepNhan", {}), ("DangXuLy", {}), ("ChoXacNhan", {"ket_qua": "Đã thay vòi"})):
        client.post(f"/sua-chua/{yc}/trang-thai", data={"trang_thai_moi": moi, **them})
    assert mot(conn, "SELECT trang_thai FROM yeu_cau_sua_chua WHERE id=?", yc)[0] == "ChoXacNhan"
    ql01 = mot(conn, "SELECT * FROM tai_khoan WHERE ten_dang_nhap='ql01'")
    cho_thue.ket_thuc_hop_dong(conn, ql01, _hd(conn, "HD01"), date.today().isoformat(), "Khách chuyển đi", False, "0")
    assert "Đóng yêu cầu (thay khách)" in client.get(f"/sua-chua/{yc}").get_data(as_text=True)
    client.post("/dang-xuat")
    login("kh01")
    t = client.get(f"/sua-chua/{yc}").get_data(as_text=True)
    assert "đã kết thúc" in t and "Báo chưa đạt" not in t                                  # vẫn xem được, không có nút
    client.post(f"/sua-chua/{yc}/trang-thai", data={"trang_thai_moi": "DangXuLy", "noi_dung": "Vẫn rò"})
    client.post(f"/sua-chua/{yc}/trang-thai", data={"trang_thai_moi": "HoanThanh"})
    assert mot(conn, "SELECT trang_thai FROM yeu_cau_sua_chua WHERE id=?", yc)[0] == "ChoXacNhan"
    client.post("/dang-xuat")
    login("ql01")
    client.post(f"/sua-chua/{yc}/trang-thai", data={"trang_thai_moi": "HoanThanh"})          # thiếu lý do → từ chối
    assert mot(conn, "SELECT trang_thai FROM yeu_cau_sua_chua WHERE id=?", yc)[0] == "ChoXacNhan"
    client.post(f"/sua-chua/{yc}/trang-thai", data={"trang_thai_moi": "HoanThanh", "noi_dung": "Khách đã trả phòng"})
    assert mot(conn, "SELECT trang_thai FROM yeu_cau_sua_chua WHERE id=?", yc)[0] == "HoanThanh"


# ---------------------------------------------------------------- BUG-06: cùng mã giao dịch, khác số tiền/ngày
def test_TC_BUG_06_ma_giao_dich_gui_lai_khac_so_tien(client, conn, login):
    hid, tong = mot(conn, "SELECT id, tong_tien FROM hoa_don WHERE ma_hoa_don='HDN-202612-C-0105'")
    login("ql03")
    du = {"ma_giao_dich": "FT9988", "so_tien": "1000000", "ngay": date.today().isoformat(), "nguon": "QuanLyDoiSoat"}
    client.post(f"/hoa-don/{hid}/doi-soat", data=du)
    t = client.post(f"/hoa-don/{hid}/doi-soat", data=dict(du, so_tien="2000000"), follow_redirects=True).get_data(as_text=True)
    assert "khác dữ liệu vừa nhập" in t and "1.000.000 đ" in t
    hom_qua = (date.today() - timedelta(days=1)).isoformat()
    t = client.post(f"/hoa-don/{hid}/doi-soat", data=dict(du, ngay=hom_qua), follow_redirects=True).get_data(as_text=True)
    assert "khác dữ liệu vừa nhập" in t
    client.post(f"/hoa-don/{hid}/doi-soat", data=du)                                        # gửi lặp đúng → bỏ qua êm
    assert mot(conn, "SELECT COUNT(*), SUM(so_tien) FROM thanh_toan WHERE hoa_don_id=?", hid)[:] == (1, 1_000_000)


# ---------------------------------------------------------------- BUG-07: chỉ số NaN / Infinity / số mũ
def test_TC_BUG_07_chi_so_khong_huu_han_bi_tu_choi(client, conn, login):
    login("ql01")
    hd01 = _hd(conn, "HD01")
    for xau in ("nan", "NaN", "inf", "Infinity", "-inf", "1e5", "-1", "12a", "１２"):
        r = client.post("/quan-ly/hoa-don-thang", data=dict(HD_FORM, hop_dong_id=hd01, ky="2027-01", chi_so_cuoi=xau, hanh_dong="luu"))
        assert r.status_code == 200 and "Chỉ số điện cuối kỳ phải là số không âm" in r.get_data(as_text=True), xau
    assert mot(conn, "SELECT COUNT(*) FROM hoa_don WHERE hop_dong_id=? AND ky='01/2027'", hd01)[0] == 0
    assert hoa_don_thang.chuan_chi_so("1310,5") == "1310.5" and hoa_don_thang.chuan_chi_so(" 42 ") == "42"
