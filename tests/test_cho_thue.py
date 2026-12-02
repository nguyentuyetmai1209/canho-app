"""Kiểm thử phân hệ Cho thuê: Căn hộ, Khách thuê, Hợp đồng & Phân quyền (FR-CH-01, FR-KT-01/02, FR-HD-01/02, FR-DL-01, RB01–RB04)."""
import pytest

from app.services import KhongCoQuyen, LoiNghiepVu, rental


# ============================================================================
# 1. CĂN HỘ (FR-CH-01, FR-DL-01, RB04)
# ============================================================================

def test_CH_01_them_va_tra_cuu_can_ho(login, client, conn):
    login("ql01")
    r = client.post("/can-ho/moi", data={
        "ma_can_ho": "CH-103", "so_can_ho": "103", "toa_nha": "A", "tang": "1",
        "dien_tich": "30.5", "so_phong_ngu": "1", "gia_niem_yet": "4200000",
        "trang_thai": "Trong", "mo_ta_noi_that": "Điều hòa, nóng lạnh"
    }, follow_redirects=True)
    assert r.status_code == 200
    assert "CH-103" in r.get_data(as_text=True)

    # Tra cứu theo mã và lọc theo tình trạng
    r_loc = client.get("/can-ho/?tu_khoa=CH-103&trang_thai=Trong")
    body = r_loc.get_data(as_text=True)
    assert "CH-103" in body and "CH-101" not in body


def test_CH_02_chan_trung_ma_can_ho_RB04(conn, tk):
    with pytest.raises(LoiNghiepVu) as ex:
        rental.tao_can_ho(conn, tk("ql01"), {
            "ma_can_ho": "CH-101", "so_can_ho": "101", "toa_nha": "A",
            "tang": 1, "dien_tich": 30, "gia_niem_yet": 4_000_000, "trang_thai": "Trong"
        })
    assert ex.value.ma == "RB04"


def test_CH_03_du_lieu_can_ho_khong_hop_le_FR_DL_01(conn, tk):
    with pytest.raises(LoiNghiepVu):
        rental.tao_can_ho(conn, tk("ql01"), {
            "ma_can_ho": "CH-109", "so_can_ho": "109", "toa_nha": "A",
            "tang": 1, "dien_tich": -5, "gia_niem_yet": 4_000_000, "trang_thai": "Trong"
        })
    with pytest.raises(LoiNghiepVu):
        rental.tao_can_ho(conn, tk("ql01"), {
            "ma_can_ho": "CH-109", "so_can_ho": "109", "toa_nha": "A",
            "tang": 1, "dien_tich": 25, "gia_niem_yet": 0, "trang_thai": "Trong"
        })


def test_CH_04_chan_doi_can_ho_dang_co_hd_hieu_luc_ve_trong(conn, tk):
    # CH-101 (id=1) đang có HD-2026-01 ở trạng thái HieuLuc
    with pytest.raises(LoiNghiepVu) as ex:
        rental.cap_nhat_can_ho(conn, tk("ql01"), 1, {
            "ma_can_ho": "CH-101", "so_can_ho": "101", "toa_nha": "A",
            "tang": 1, "dien_tich": 32, "gia_niem_yet": 4_500_000, "trang_thai": "Trong"
        })
    assert ex.value.ma == "QT-HD-01"


def test_CH_05_quan_ly_khong_truy_cap_can_ho_ngoai_pham_vi(login, client):
    login("ql02")  # phạm vi tòa B, căn hộ id=1 (CH-101) thuộc tòa A
    assert client.get("/can-ho/1").status_code == 403
    assert "CH-101" not in client.get("/can-ho/").get_data(as_text=True)


# ============================================================================
# 2. KHÁCH THUÊ (FR-KT-01, FR-KT-02, RB03, MH-KT-02)
# ============================================================================

def test_KT_01_them_cap_nhat_va_xem_hop_dong_lien_quan(login, client):
    login("ql01")
    r = client.post("/khach-thue/moi", data={
        "ma_khach": "KT-08", "ho_ten": "Ngô Thị H", "ngay_sinh": "1999-05-10",
        "so_giay_to": "001099000008", "so_dien_thoai": "0912345678",
        "email": "h@example.com", "dia_chi": "Hà Nội"
    }, follow_redirects=True)
    assert r.status_code == 200
    assert "Ngô Thị H" in r.get_data(as_text=True)

    # Từ hồ sơ KT-01 (id=1) xem được hợp đồng HD-2026-01 và căn hộ CH-101
    r_ct = client.get("/khach-thue/1")
    body = r_ct.get_data(as_text=True)
    assert r_ct.status_code == 200 and "HD-2026-01" in body and "CH-101" in body


def test_KT_02_chan_trung_giay_to_tuy_than_RB03(conn, tk):
    with pytest.raises(LoiNghiepVu) as ex:
        rental.tao_khach_thue(conn, tk("ql01"), {
            "ho_ten": "Trùng CCCD", "ngay_sinh": "1999-01-01",
            "so_giay_to": "001098000001", "so_dien_thoai": "0988888888", "dia_chi": "Hà Nội"
        })
    assert ex.value.ma == "RB03"


def test_KT_03_khach_thue_xem_ho_so_cua_minh_an_cccd_va_chan_xem_khach_khac(login, client):
    login("kt01")
    r = client.get("/ho-so-cua-toi")
    body = r.get_data(as_text=True)
    assert r.status_code == 200
    assert "Nguyễn Văn A" in body and "HD-2026-01" in body and "CH-101" in body
    # Theo MH-KT-02: không hiển thị số giấy tờ tùy thân trên trang khách thuê
    assert "001098000001" not in body
    # Khách thuê không được truy cập các trang quản lý
    assert client.get("/khach-thue/").status_code == 403
    assert client.get("/khach-thue/2").status_code == 403
    assert client.get("/hop-dong/2").status_code == 403


def test_KT_04_khach_het_hop_dong_xem_lich_su_chi_doc(login, client):
    login("kt07")  # HD-2025-09 (id=7) đã kết thúc
    r = client.get("/ho-so-cua-toi")
    assert r.status_code == 200 and "HD-2025-09" in r.get_data(as_text=True)
    r_hd = client.get("/hop-dong/7")
    body = r_hd.get_data(as_text=True)
    assert r_hd.status_code == 200 and "Đã kết thúc" in body and "Kết thúc hợp đồng" not in body


# ============================================================================
# 3. HỢP ĐỒNG – VÒNG ĐỜI, RÀNG BUỘC RB01/RB02 & LỌC FR-HD-02
# ============================================================================

def test_HD_01_lap_nhap_kich_hoat_gia_han_va_ket_thuc_hop_dong(conn, tk):
    ql02 = tk("ql02")  # Tòa B có CH-303 (id=7) đang Trống
    kt_moi = rental.tao_khach_thue(conn, ql02, {
        "ho_ten": "Bùi Văn K", "ngay_sinh": "1996-07-07",
        "so_giay_to": "001096000099", "so_dien_thoai": "0909999888", "dia_chi": "Hải Phòng"
    })
    # 1. Lưu nháp -> căn hộ vẫn ở trạng thái Trống
    hd = rental.tao_hop_dong(conn, ql02, {
        "can_ho_id": 7, "khach_thue_id": kt_moi["id"],
        "ngay_bat_dau": "2026-12-01", "ngay_ket_thuc": "2027-05-31",
        "gia_thue": 3_600_000, "tien_coc": 3_600_000, "han_thanh_toan": 5,
        "dieu_khoan": "Điện 3.800đ/kWh, nước 25.000đ/m3"
    }, kich_hoat=False)
    assert hd["trang_thai"] == "Nhap"
    assert conn.execute("SELECT trang_thai FROM can_ho WHERE id=7").fetchone()[0] == "Trong"

    # 2. Kích hoạt -> hợp đồng sang HieuLuc và căn hộ tự đồng bộ sang DangThue
    hd = rental.kich_hoat_hop_dong(conn, ql02, hd["id"])
    assert hd["trang_thai"] == "HieuLuc"
    assert conn.execute("SELECT trang_thai FROM can_ho WHERE id=7").fetchone()[0] == "DangThue"

    # 3. Chặn tạo thêm hợp đồng hiệu lực trùng trên CH-303 (RB01)
    with pytest.raises(LoiNghiepVu) as ex_rb01:
        rental.tao_hop_dong(conn, ql02, {
            "can_ho_id": 7, "khach_thue_id": kt_moi["id"],
            "ngay_bat_dau": "2026-12-15", "ngay_ket_thuc": "2027-06-15",
            "gia_thue": 3_700_000, "tien_coc": 0, "han_thanh_toan": 5
        }, kich_hoat=True)
    assert ex_rb01.value.ma == "RB01"

    # 4. Gia hạn hợp đồng -> ngày kết thúc mới phải sau ngày kết thúc cũ
    with pytest.raises(LoiNghiepVu) as ex_gh:
        rental.gia_han_hop_dong(conn, ql02, hd["id"], "2027-05-31")
    assert ex_gh.value.ma == "RB02"
    hd = rental.gia_han_hop_dong(conn, ql02, hd["id"], "2027-11-30", gia_thue_moi=3_800_000)
    assert hd["ngay_ket_thuc"] == "2027-11-30" and hd["gia_thue"] == 3_800_000

    # 5. Kết thúc hợp đồng -> chuyển DaKetThuc, lưu ngày/lý do và đồng bộ căn hộ về Trống
    hd = rental.ket_thuc_hop_dong(conn, ql02, hd["id"], "2027-11-30", "Hết hạn hợp đồng, đã hoàn cọc", "Trong")
    assert hd["trang_thai"] == "DaKetThuc"
    assert hd["ly_do_cham_dut"] == "Hết hạn hợp đồng, đã hoàn cọc"
    assert conn.execute("SELECT trang_thai FROM can_ho WHERE id=7").fetchone()[0] == "Trong"


def test_HD_02_chan_ngay_ket_thuc_nho_hon_hoac_bang_ngay_bat_dau_RB02(conn, tk):
    with pytest.raises(LoiNghiepVu) as ex:
        rental.tao_hop_dong(conn, tk("ql02"), {
            "can_ho_id": 7, "khach_thue_id": 5,
            "ngay_bat_dau": "2026-12-01", "ngay_ket_thuc": "2026-12-01",
            "gia_thue": 3_600_000, "tien_coc": 0, "han_thanh_toan": 5
        }, kich_hoat=True)
    assert ex.value.ma == "RB02"


def test_HD_03_loc_hop_dong_theo_khoang_ngay_ket_thuc_FR_HD_02(login, client, conn, tk):
    # Trong tòa A: HD-2026-01 kết thúc 2027-02-28, HD-2026-02 kết thúc 2027-04-30
    ds = rental.danh_sach_hop_dong(conn, tk("ql01"), tu_ngay="2027-02-01", den_ngay="2027-03-31")
    ma_list = [h["ma_hop_dong"] for h in ds]
    assert ma_list == ["HD-2026-01"]

    # Lọc qua giao diện web
    login("ql01")
    r = client.get("/hop-dong/?tu_ngay=2027-02-01&den_ngay=2027-03-31")
    body = r.get_data(as_text=True)
    assert r.status_code == 200 and "HD-2026-01" in body and "HD-2026-02" not in body

    # Khoảng ngày ngược (Từ ngày > Đến ngày) phải báo lỗi
    with pytest.raises(LoiNghiepVu) as ex:
        rental.danh_sach_hop_dong(conn, tk("ql01"), tu_ngay="2027-05-01", den_ngay="2027-02-01")
    assert ex.value.ma == "FR-HD-02"


def test_HD_04_chan_kich_hoat_hop_dong_khi_can_ho_dang_sua_chua(conn, tk):
    ql02 = tk("ql02")
    rental.cap_nhat_can_ho(conn, ql02, 7, {
        "ma_can_ho": "CH-303", "so_can_ho": "303", "toa_nha": "B",
        "tang": 3, "dien_tich": 27, "gia_niem_yet": 3_600_000, "trang_thai": "DangSuaChua"
    })
    with pytest.raises(LoiNghiepVu) as ex:
        rental.tao_hop_dong(conn, ql02, {
            "can_ho_id": 7, "khach_thue_id": 5,
            "ngay_bat_dau": "2026-12-01", "ngay_ket_thuc": "2027-05-31",
            "gia_thue": 3_600_000, "tien_coc": 0, "han_thanh_toan": 5
        }, kich_hoat=True)
    assert ex.value.ma == "QT-HD-01"


def test_HD_05_quan_ly_khong_xem_hoac_ket_thuc_hop_dong_toa_khac(login, client):
    login("ql02")  # Tòa B, HD-2026-01 (id=1) thuộc Tòa A
    assert client.get("/hop-dong/1").status_code == 403
    assert client.post("/hop-dong/1/ket-thuc", data={"ngay_cham_dut": "2026-12-01", "ly_do_cham_dut": "Test"}).status_code == 403
