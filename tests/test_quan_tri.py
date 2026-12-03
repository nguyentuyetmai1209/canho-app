"""TC-QT: RBAC ba cấp cho tài khoản nội bộ (Quản trị – Quản lý tòa – Nhân viên) và nhật ký thao tác."""
import sqlite3

import pytest

from tests.test_pse import app, mot  # noqa: F401  (fixture bộ dữ liệu CNPM-PSE.G202)


def test_TC_QT_01_tai_khoan_demo_va_chuc_vu(conn):
    rows = {r["ten_dang_nhap"]: (r["chuc_vu"], r["pham_vi"]) for r in conn.execute("SELECT * FROM tai_khoan WHERE vai_tro='QuanLy'")}
    assert rows == {"admin": ("QuanTri", "A,B,C"), "ql01": ("QuanLyToa", "A"), "ql02": ("QuanLyToa", "B"),
                    "ql03": ("QuanLyToa", "C"), "nv01": ("NhanVien", "A")}


def test_TC_QT_02_nhan_vien_chi_dung_chuc_nang_van_hanh(client, conn, login):
    login("nv01")
    for url in ("/quan-ly/yeu-cau-thue", "/quan-ly/can-ho", "/quan-ly/khach-thue", "/quan-ly/hop-dong", "/quan-tri/tai-khoan"):
        assert client.get(url).status_code == 403, url
    for url in ("/", "/quan-ly/dien-nuoc", "/quan-ly/hoa-don-thang", "/hoa-don/", "/sua-chua/", "/quan-ly/thong-bao"):
        assert client.get(url).status_code == 200, url
    trang = client.get("/").get_data(as_text=True)
    assert "Lịch xem &amp; hồ sơ" not in trang and "Tài khoản &amp; phân quyền" not in trang      # menu ẩn mục không có quyền
    hid_b = mot(conn, "SELECT id FROM hoa_don WHERE ma_hoa_don='HDN-202612-B-0117'")[0]
    assert client.get(f"/hoa-don/{hid_b}").status_code == 403                                     # vẫn giới hạn theo tòa A
    hd5 = mot(conn, "SELECT id FROM hop_dong WHERE ma_hop_dong='HD01'")[0]
    assert client.post(f"/quan-ly/hop-dong/{hd5}/xac-nhan-ky", data={"ngay_ky": "2026-12-01"}).status_code == 403


def test_TC_QT_03_quan_tri_thay_moi_toa_va_quan_ly_khong_vao_quan_tri(client, conn, login):
    login("ql01")
    assert client.get("/quan-tri/tai-khoan").status_code == 403
    assert client.get("/quan-tri/nhat-ky").status_code == 403
    client.post("/dang-xuat")
    login("admin")
    for ma in ("HDN-202612-A-0101", "HDN-202612-B-0117", "HDN-202612-C-0105"):
        hid = mot(conn, "SELECT id FROM hoa_don WHERE ma_hoa_don=?", ma)[0]
        assert client.get(f"/hoa-don/{hid}").status_code == 200
    t = client.get("/quan-tri/tai-khoan").get_data(as_text=True)
    assert "Quản trị hệ thống" in t and "nv01" in t and "kh07" in t


def test_TC_QT_04_tao_khoa_dat_lai_mat_khau(client, conn, login):
    login("admin")
    r = client.post("/quan-tri/tai-khoan", data={"ten_dang_nhap": "nv02", "ho_ten": "Nhân viên B", "pham_vi": ["B"]},
                    follow_redirects=True)
    t = r.get_data(as_text=True)
    assert "Đã tạo tài khoản nhân viên nv02" in t
    tk = mot(conn, "SELECT * FROM tai_khoan WHERE ten_dang_nhap='nv02'")
    assert (tk["chuc_vu"], tk["pham_vi"], tk["phai_doi_mat_khau"]) == ("NhanVien", "B", 1)
    # trùng tên / tòa không tồn tại / thiếu phạm vi → báo lỗi tại trường
    assert client.post("/quan-tri/tai-khoan", data={"ten_dang_nhap": "nv02", "ho_ten": "X", "pham_vi": ["B"]}).status_code == 400
    assert client.post("/quan-tri/tai-khoan", data={"ten_dang_nhap": "nv03", "ho_ten": "X", "pham_vi": ["Z"]}).status_code == 400
    assert client.post("/quan-tri/tai-khoan", data={"ten_dang_nhap": "nv03", "ho_ten": "X"}).status_code == 400
    # khóa → đăng nhập bị từ chối; không tự khóa chính mình
    client.post(f"/quan-tri/tai-khoan/{tk['id']}/khoa-mo")
    assert mot(conn, "SELECT trang_thai FROM tai_khoan WHERE id=?", tk["id"])[0] == 0
    ad = mot(conn, "SELECT id FROM tai_khoan WHERE ten_dang_nhap='admin'")[0]
    assert "Không thao tác trên chính tài khoản" in client.post(f"/quan-tri/tai-khoan/{ad}/khoa-mo", follow_redirects=True).get_data(as_text=True)
    cu = mot(conn, "SELECT mat_khau_ma_hoa FROM tai_khoan WHERE ten_dang_nhap='kh07'")[0]
    kh07 = mot(conn, "SELECT id FROM tai_khoan WHERE ten_dang_nhap='kh07'")[0]
    assert "mật khẩu tạm" in client.post(f"/quan-tri/tai-khoan/{kh07}/dat-lai-mat-khau", follow_redirects=True).get_data(as_text=True)
    assert tuple(mot(conn, "SELECT mat_khau_ma_hoa != ?, phai_doi_mat_khau FROM tai_khoan WHERE id=?", cu, kh07)) == (1, 1)


def test_TC_QT_05_nhat_ky_ghi_thao_tac_va_tu_choi(client, conn, login):
    client.post("/dang-nhap", data={"ten_dang_nhap": "ql01", "mat_khau": "sai-mat-khau"})
    login("ql01")
    hid_b = mot(conn, "SELECT id FROM hoa_don WHERE ma_hoa_don='HDN-202612-B-0117'")[0]
    client.post(f"/hoa-don/{hid_b}/doi-soat", data={"ma_giao_dich": "X", "so_tien": "1", "ngay": "2026-12-01"})   # 403
    yc = mot(conn, "SELECT id FROM yeu_cau_thue WHERE trang_thai='ChoXacNhan' AND can_ho_id IN (SELECT id FROM can_ho WHERE toa_nha='A')")[0]
    client.post(f"/quan-ly/yeu-cau-thue/{yc}/hen-lich", data={"lich_hen": "2030-01-02T09:00"})
    nk = [dict(r) for r in conn.execute("SELECT * FROM nhat_ky_thao_tac ORDER BY id")]
    assert [(r["ten_dang_nhap"], r["hanh_dong"], r["ket_qua"]) for r in nk[:2]] == [("ql01", "Đăng nhập", "TuChoi"), ("ql01", "Đăng nhập", "ThanhCong")]
    assert any(r["hanh_dong"] == "Đối soát giao dịch" and r["ket_qua"] == "TuChoi" and r["doi_tuong_id"] == str(hid_b) for r in nk)
    assert any(r["hanh_dong"] == "Xác nhận / đổi lịch xem" and r["ket_qua"] == "ThanhCong" and r["doi_tuong_id"] == str(yc) for r in nk)
    with pytest.raises(sqlite3.IntegrityError, match="không được sửa"):
        conn.execute("UPDATE nhat_ky_thao_tac SET ket_qua='ThanhCong'")
    with pytest.raises(sqlite3.IntegrityError, match="không được xóa"):
        conn.execute("DELETE FROM nhat_ky_thao_tac")
    client.post("/dang-xuat")
    login("admin")
    t = client.get("/quan-tri/nhat-ky?ket_qua=TuChoi").get_data(as_text=True)
    assert '<td data-nhan="Hành động">Đối soát giao dịch' in t and '<td data-nhan="Hành động">Xác nhận / đổi lịch xem' not in t
    r = client.get("/quan-tri/nhat-ky?xuat=csv")
    assert r.mimetype == "text/csv" and "Đăng nhập" in r.get_data(as_text=True)


# ---------------------------------------------------------------- Nhắc hết hạn, giao diện theo vai trò
def test_TC_QT_06_nhac_het_han_theo_moc_khong_trung(conn):
    from datetime import date, timedelta
    from app.services import nhac_han
    hd = mot(conn, "SELECT * FROM hop_dong WHERE ma_hop_dong='HD01'")
    ket_thuc = date.fromisoformat(hd["ngay_ket_thuc"])
    assert nhac_han.nhac_het_han(conn, ket_thuc - timedelta(days=90)) == []                # chưa tới mốc 60 ngày
    ds = nhac_han.nhac_het_han(conn, ket_thuc - timedelta(days=20))                       # lần đầu, còn 20 ngày → chỉ mốc 30
    assert [(m, mo, c) for m, mo, c, _ in ds if m == "HD01"] == [("HD01", 30, 20)]
    assert [d for d in nhac_han.nhac_het_han(conn, ket_thuc - timedelta(days=15)) if d[0] == "HD01"] == []   # không trùng
    assert [(m, mo) for m, mo, c, _ in nhac_han.nhac_het_han(conn, ket_thuc - timedelta(days=5)) if m == "HD01"] == [("HD01", 7)]
    tb = mot(conn, "SELECT * FROM thong_bao WHERE loai='HopDong' AND tieu_de LIKE 'Hợp đồng HD01%30 ngày'")
    assert "còn 20 ngày" in tb["noi_dung"] and tb["khach_thue_id"] == hd["khach_thue_id"]


def test_TC_QT_07_bang_kanban_va_tim_kiem(client, conn, login):
    login("ql01")
    t = client.get("/sua-chua/").get_data(as_text=True)
    for cot in ("Mới", "Đang xử lý", "Chờ khách xác nhận", "Đã đóng"):
        assert f"<h2>{cot}</h2>" in t
    assert "Vòi nước bồn rửa rò rỉ" in t
    assert "Vòi nước" not in client.get("/sua-chua/?q=khong-co-gi").get_data(as_text=True).split('class="kanban"')[1]
    assert '<table class="the-bang">' in client.get("/sua-chua/?xem=ds").get_data(as_text=True)


def test_TC_QT_08_tai_chinh_tong_hop_loc_ky_xuat_csv(client, conn, login):
    login("admin")
    t = client.get("/hoa-don/").get_data(as_text=True)
    assert "Tổng đã phát hành" in t and "4.428.000 đ" in t and "▦ 2026" in t
    t = client.get("/hoa-don/?tu=2027-01").get_data(as_text=True)
    assert "HDN-202612" not in t and "Không có hóa đơn" in t
    r = client.get("/hoa-don/?xuat=csv&loc=QuaHan")
    du_lieu = r.get_data(as_text=True)
    assert r.mimetype == "text/csv" and du_lieu.startswith("﻿Mã hóa đơn") and "HDN-202612-C-0105" in du_lieu
    assert "HDN-202612-A-0101" not in du_lieu


def test_TC_QT_09_cong_khach_the_tong_quan(client, conn, login):
    login("kh04")                                                    # hóa đơn quá hạn từ 02/12/2026
    t = client.get("/").get_data(as_text=True)
    assert "Hợp đồng còn" in t and "Số ngày quá hạn" in t and "Tiền cọc" in t
    client.post("/dang-xuat")
    login("kh01")                                                    # đã thanh toán – có lần thanh toán gần nhất
    t = client.get("/").get_data(as_text=True)
    assert "Lần thanh toán gần nhất" in t and "HDN-202612-A-0101" in t


def test_TC_QT_10_tong_quan_quan_tri(client, conn, login):
    login("admin")
    t = client.get("/?thang=2026-12").get_data(as_text=True)
    assert "Căn hộ đang thuê" in t and "Thông báo gần đây" in t and "Tháng 12/2026" in t
    assert 'aria-label="Biểu đồ đường thực thu 12 tháng' in t
    assert client.get("/?thang=khong-hop-le").status_code == 200
