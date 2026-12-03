"""TC-PSE: bộ dữ liệu CNPM-PSE.G202 (Bo_du_lieu_quan_ly_can_ho.xlsx) và các luồng đặc tả:
592 phòng – lịch xem có Google Maps – hồ sơ/điều khoản/PDF – xác nhận ký – hóa đơn tiền phòng + điện – QR – đối soát – cách ly tòa."""
import hashlib
import io
import re
import sqlite3
from datetime import date, timedelta
from pathlib import Path

import pytest
from pypdf import PdfReader

from app import create_app, db
from app.seed_pse import seed_pse
from app.services import thong_bao
from app.services.thanh_toan_qr import _crc16, payload_vietqr

MAI = (date.today() + timedelta(days=2)).isoformat() + "T10:00"
HO_SO = {"ho_ten": "Phạm Thị Hồng Nhung", "ngay_sinh": "1999-05-20", "so_giay_to": "001199012345", "ngay_cap": "2021-04-10",
         "noi_cap": "Cục Cảnh sát QLHC về TTXH", "dia_chi": "Số 5 ngõ 12 Lê Lợi, Hà Đông, Hà Nội", "so_dien_thoai": "0912345678",
         "email": "nhung.demo@example.com", "so_nguoi_o": "2", "ngay_bat_dau": (date.today() + timedelta(days=5)).isoformat(),
         "thoi_han_thang": "12"}


@pytest.fixture
def app(tmp_path):
    from tests.conftest import CSRFTestClient
    a = create_app({"TESTING": True, "DATABASE": str(tmp_path / "pse.sqlite3"), "UPLOAD_FOLDER": str(tmp_path / "up"),
                    "SECRET_KEY": "test"})
    a.instance_path = str(tmp_path / "instance")
    Path(a.instance_path).mkdir()
    c = sqlite3.connect(a.config["DATABASE"], isolation_level=None)
    db.init_db(c, with_demo_payments=True, bo_du_lieu="pse")
    c.close()
    a.test_client_class = CSRFTestClient
    return a


def mot(conn, sql, *ts):
    return conn.execute(sql, ts).fetchone()


def ma_tra_cuu_tu(r):
    return r.headers["Location"].rsplit("/", 1)[1]


def dat_lich(client, conn, ma_phong="A-0102", email="nhung.demo@example.com"):
    cid = mot(conn, "SELECT id FROM can_ho WHERE ma_can_ho=?", ma_phong)[0]
    r = client.post(f"/can-ho/{cid}/hen-xem", data={"ho_ten": "Phạm Thị Hồng Nhung", "so_dien_thoai": "0912345678",
                                                   "email": email, "thoi_gian": MAI})
    assert r.status_code == 302, r.get_data(as_text=True)[:500]
    ma = ma_tra_cuu_tu(r)
    return ma, mot(conn, "SELECT id FROM yeu_cau_thue WHERE ma_tra_cuu=?", ma)[0]


def mo_ho_so(client, conn, login, ma_phong="A-0102", ql="ql01"):
    ma, yc = dat_lich(client, conn, ma_phong)
    login(ql)
    client.post(f"/quan-ly/yeu-cau-thue/{yc}/hen-lich", data={"lich_hen": MAI})
    client.post(f"/quan-ly/yeu-cau-thue/{yc}/ket-qua", data={"ket_qua": "DongYThue"})        # khách đồng ý → chờ cọc
    client.post(f"/quan-ly/yeu-cau-thue/{yc}/nhan-coc", data={"ma_gd": "FT123"})              # nhận cọc → mở hồ sơ
    client.post("/dang-xuat")
    return ma, yc, mot(conn, "SELECT ma_truy_cap FROM ho_so_thue WHERE yeu_cau_thue_id=?", yc)[0]


def lap_hop_dong(client, conn, login, ma_phong="A-0102", ql="ql01"):
    ma, yc, tok = mo_ho_so(client, conn, login, ma_phong, ql)
    assert client.post(f"/ho-so/{tok}", data=HO_SO).status_code == 302
    r = client.post(f"/ho-so/{tok}/xac-nhan", data={"dong_y": "1", "phien_ban": "v1.1"})
    assert r.status_code == 302
    return tok, mot(conn, "SELECT * FROM hop_dong WHERE ho_so_thue_id=(SELECT id FROM ho_so_thue WHERE ma_truy_cap=?)", tok)


# ---------------------------------------------------------------- Dữ liệu
def test_TC_PSE_01_dem_dung_592_phong_va_tien_coc(conn):
    assert mot(conn, "SELECT COUNT(*) FROM can_ho")[0] == 592
    assert dict(conn.execute("SELECT toa_nha, COUNT(*) FROM can_ho GROUP BY toa_nha").fetchall()) == {"A": 40, "B": 480, "C": 72}
    assert dict(conn.execute("SELECT trang_thai, COUNT(*) FROM can_ho GROUP BY trang_thai").fetchall()) == \
        {"Trong": 588, "DangGiu": 1, "DangThue": 3}
    for toa, tang, moi_tang in (("A", 8, 5), ("B", 24, 20), ("C", 12, 6)):      # đủ phòng trên mọi tầng
        assert tuple(mot(conn, "SELECT COUNT(DISTINCT tang), MAX(tang) FROM can_ho WHERE toa_nha=?", toa)) == (tang, tang)
        assert mot(conn, "SELECT COUNT(*) FROM can_ho WHERE toa_nha=? GROUP BY tang ORDER BY 1 LIMIT 1", toa)[0] == moi_tang
    r = mot(conn, "SELECT * FROM can_ho WHERE ma_can_ho='B-0117'")
    assert (r["toa_nha"], r["tang"], r["dien_tich"], r["gia_niem_yet"], r["so_thang_coc"]) == ("B", 1, 68, 14_500_000, 1)   # chính sách: cọc 1 tháng
    assert mot(conn, "SELECT COUNT(*) FROM can_ho WHERE so_thang_coc != 1")[0] == 0
    assert mot(conn, "SELECT COUNT(*) FROM can_ho WHERE ma_can_ho NOT GLOB '[ABC]-[0-9][0-9][0-9][0-9]'")[0] == 0
    hd = mot(conn, "SELECT gia_thue, so_thang_coc, tien_coc, trang_thai_coc FROM hop_dong WHERE ma_hop_dong='HD07'")
    assert tuple(hd) == (14_500_000, 3, 43_500_000, "ChuaThu")                       # hợp đồng cũ giữ nguyên số liệu gốc
    assert [tuple(r) for r in conn.execute("SELECT ten_dang_nhap, pham_vi FROM tai_khoan WHERE vai_tro='QuanLy' AND chuc_vu='QuanLyToa' ORDER BY 1")] == \
        [("ql01", "A"), ("ql02", "B"), ("ql03", "C")]


def test_TC_PSE_02_seed_chay_lai_khong_trung(conn):
    dem = {b: mot(conn, f"SELECT COUNT(*) FROM {b}")[0] for b in
           ("can_ho", "khach_thue", "yeu_cau_thue", "ho_so_thue", "hop_dong", "hoa_don", "thanh_toan", "thong_bao", "tai_khoan")}
    assert set(seed_pse(conn).values()) == {0}
    assert {b: mot(conn, f"SELECT COUNT(*) FROM {b}")[0] for b in dem} == dem
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []


def test_TC_PSE_03_lien_ket_ma_va_tin_nhan_mau(conn):
    r = mot(conn, """SELECT y.ma_lich, k.ma_khach, c.ma_can_ho, hs.ma_ho_so, h.ma_hop_dong FROM hop_dong h JOIN ho_so_thue hs ON hs.id=h.ho_so_thue_id
                     JOIN yeu_cau_thue y ON y.id=hs.yeu_cau_thue_id JOIN khach_thue k ON k.id=h.khach_thue_id JOIN can_ho c ON c.id=h.can_ho_id
                     WHERE h.ma_hop_dong='HD07'""")
    assert tuple(r) == ("LX07", "KH07", "B-0117", "HS07", "HD07")
    tb = mot(conn, "SELECT noi_dung FROM thong_bao t JOIN yeu_cau_thue y ON y.id=t.yeu_cau_thue_id WHERE y.ma_lich='LX01'")[0]
    assert tb == thong_bao.tin_lich_xem("A-0101", "2026-11-26T10:00", "34 Trần Phú, Hà Đông, Hà Nội")   # cùng mẫu tin nhắn
    trang_thai = dict(conn.execute("SELECT ma_lich, trang_thai FROM yeu_cau_thue").fetchall())
    assert (trang_thai["LX05"], trang_thai["LX06"], trang_thai["LX08"], trang_thai["LX02"]) == ("KhongThue", "DaHuy", "ChoXacNhan", "ChoKy")


# ---------------------------------------------------------------- Xem phòng và đặt lịch
def test_TC_PSE_04_danh_sach_loc_phan_trang(client):
    t = client.get("/can-ho").get_data(as_text=True)
    assert "588 phòng phù hợp" in t and "Cọc 1 tháng" in t and "Mở Google Maps" in t
    t = client.get("/can-ho?toa=B&loai=B3").get_data(as_text=True)
    assert "95 phòng phù hợp" in t and "14.500.000 đ" in t and "Cọc 1 tháng = <strong>14.500.000 đ" in t   # 96 phòng B3, B-0117 đã cho thuê
    t = client.get("/can-ho?gia_tu=10000000&gia_den=11000000").get_data(as_text=True)
    assert "191 phòng phù hợp" in t                                                    # B2 192 phòng trừ B-0109 chờ ký
    assert "39 phòng phù hợp · trang 2/2" in client.get("/can-ho?toa=A&trang=9").get_data(as_text=True)   # 24 phòng/trang


def test_TC_PSE_05_dat_lich_xac_nhan_co_link_maps(client, conn, login):
    ma, yc = dat_lich(client, conn, "C-0203")
    y = mot(conn, "SELECT * FROM yeu_cau_thue WHERE id=?", yc)
    assert y["email"] == "nhung.demo@example.com" and y["ma_lich"] == "LX09"
    assert mot(conn, "SELECT ma_khach, trang_thai FROM khach_thue WHERE id=?", y["khach_thue_id"])[:] == ("KH09", "ChuaThue")
    login("ql01")
    assert client.post(f"/quan-ly/yeu-cau-thue/{yc}/hen-lich", data={"lich_hen": MAI}).status_code == 403    # tòa C → không phải QL01
    client.post("/dang-xuat")
    login("ql03")
    client.post(f"/quan-ly/yeu-cau-thue/{yc}/hen-lich", data={"lich_hen": MAI})
    tb = mot(conn, "SELECT * FROM thong_bao WHERE yeu_cau_thue_id=? AND loai='LichXem' AND tieu_de LIKE 'Xác nhận lịch%'", yc)
    link = "https://www.google.com/maps/search/?api=1&query=18+Ph%E1%BA%A1m+H%C3%B9ng%2C+Nam+T%E1%BB%AB+Li%C3%AAm%2C+H%C3%A0+N%E1%BB%99i"
    assert "C-0203" in tb["noi_dung"] and MAI.replace("T", " ") in tb["noi_dung"] and "18 Phạm Hùng, Nam Từ Liêm, Hà Nội" in tb["noi_dung"]
    assert tb["lien_ket"] == link and link in tb["noi_dung"]
    assert ma in tb["noi_dung"] and f"/tra-cuu/{ma}" in tb["noi_dung"]                  # email xác nhận lịch kèm mã tra cứu + link
    assert tb["trang_thai_gui"] == "LuuTrongUngDung"                                   # không báo “đã gửi email” khi chưa gửi thật
    client.post("/dang-xuat")
    trang = client.get(f"/tra-cuu/{ma}").get_data(as_text=True)
    assert f'<a href="{link.replace("&", "&amp;")}"' in trang                          # link bấm được trên trang khách


def test_TC_PSE_06_chi_dong_y_thue_moi_mo_ho_so(client, conn, login):
    _, yc = dat_lich(client, conn, "A-0104")
    login("ql01")
    client.post(f"/quan-ly/yeu-cau-thue/{yc}/ket-qua", data={"ket_qua": "DongYThue"})          # chưa xác nhận lịch
    assert mot(conn, "SELECT COUNT(*) FROM ho_so_thue WHERE yeu_cau_thue_id=?", yc)[0] == 0
    client.post(f"/quan-ly/yeu-cau-thue/{yc}/hen-lich", data={"lich_hen": MAI})
    client.post(f"/quan-ly/yeu-cau-thue/{yc}/ket-qua", data={"ket_qua": "KhongThue", "ly_do": "Chê phòng nhỏ"})
    assert mot(conn, "SELECT trang_thai FROM yeu_cau_thue WHERE id=?", yc)[0] == "KhongThue"
    assert mot(conn, "SELECT COUNT(*) FROM ho_so_thue WHERE yeu_cau_thue_id=?", yc)[0] == 0
    assert client.get("/ho-so/" + "x" * 32).status_code == 404                            # mã truy cập sai


# ---------------------------------------------------------------- Hồ sơ, điều khoản, PDF
def test_TC_PSE_07_ho_so_dieu_khoan_pdf_tieng_viet(app, client, conn, login):
    ma, yc, tok = mo_ho_so(client, conn, login)
    t = client.get(f"/ho-so/{tok}").get_data(as_text=True)
    assert "A-0102" in t and "22 m²" in t and "4.200.000 đ" in t and "1 tháng × 4.200.000 đ = <strong>4.200.000 đ" in t
    sai = dict(HO_SO, so_giay_to="12345", ngay_bat_dau="2020-01-01")
    assert "CMND 9 chữ số" in client.post(f"/ho-so/{tok}", data=sai).get_data(as_text=True)
    client.post(f"/ho-so/{tok}", data=HO_SO)
    t = client.post(f"/ho-so/{tok}/xac-nhan", data={"phien_ban": "v1.1"}, follow_redirects=True).get_data(as_text=True)
    assert "Tôi đồng ý với các điều khoản" in t and mot(conn, "SELECT hop_dong_id FROM ho_so_thue WHERE ma_truy_cap=?", tok)[0] is None
    client.post(f"/ho-so/{tok}/xac-nhan", data={"dong_y": "1", "phien_ban": "v1.1"})
    client.post(f"/ho-so/{tok}/xac-nhan", data={"dong_y": "1", "phien_ban": "v1.1"})              # gửi lặp lại
    hds = conn.execute("SELECT * FROM hop_dong WHERE yeu_cau_thue_id=?", (yc,)).fetchall()
    assert len(hds) == 1
    hd = hds[0]
    assert (hd["trang_thai"], hd["gia_thue"], hd["so_thang_coc"], hd["tien_coc"], hd["dieu_khoan_phien_ban"], hd["trang_thai_coc"]) == \
        ("ChoKy", 4_200_000, 1, 4_200_000, "v1.1", "DaThu")                  # cọc đã nhận trước khi mở hồ sơ → mang sang hợp đồng
    assert hd["ngay_thu_coc"] == date.today().isoformat() and hd["nguoi_ghi_coc"]
    assert hd["thoi_diem_dong_y"] and hd["ngay_ket_thuc"] == (date.fromisoformat(HO_SO["ngay_bat_dau"]).replace(
        year=date.fromisoformat(HO_SO["ngay_bat_dau"]).year + 1) - timedelta(days=1)).isoformat()
    assert mot(conn, "SELECT trang_thai FROM can_ho WHERE ma_can_ho='A-0102'")[0] == "DangGiu"
    r = client.get(f"/ho-so/{tok}/hop-dong.pdf")
    assert r.status_code == 200 and r.mimetype == "application/pdf" and r.data[:5] == b"%PDF-"
    assert r.headers["X-Frame-Options"] == "SAMEORIGIN"   # iframe xem trước trên trang hồ sơ (các trang khác vẫn DENY)
    assert client.get(f"/ho-so/{tok}").headers["X-Frame-Options"] == "DENY"
    chu = "".join(p.extract_text() for p in PdfReader(io.BytesIO(r.data)).pages)
    for cum in ("HỢP ĐỒNG THUÊ CĂN HỘ DỊCH VỤ", "Phạm Thị Hồng Nhung", "A-0102", "4.200.000 đ", "1 tháng × 4.200.000 đ = 4.200.000 đ",
                "34 Trần Phú, Hà Đông, Hà Nội", "phiên bản v1.1"):
        assert cum in chu, cum
    assert hashlib.sha256(r.data).hexdigest() == hd["sha256_pdf"]
    (Path(app.instance_path) / "hop_dong_pdf" / hd["ten_pdf"]).unlink()                    # mất tệp → tạo lại đúng bản cũ
    assert client.get(f"/ho-so/{tok}/hop-dong.pdf?tai=1").data == r.data
    with pytest.raises(sqlite3.IntegrityError):                                             # nội dung đã khóa
        conn.execute("UPDATE hop_dong SET gia_thue=1 WHERE id=?", (hd["id"],))


def test_TC_PSE_08_pdf_mau_tu_bo_du_lieu(client, conn, login):
    login("kh01")
    hd = mot(conn, "SELECT * FROM hop_dong WHERE ma_hop_dong='HD01'")
    r = client.get(f"/khach/hop-dong/{hd['id']}/pdf")
    assert r.status_code == 200 and hashlib.sha256(r.data).hexdigest() == hd["sha256_pdf"]
    assert 'filename="HopDong_HD01_A-0101.pdf"' in r.headers["Content-Disposition"]
    hd04 = mot(conn, "SELECT id FROM hop_dong WHERE ma_hop_dong='HD04'")[0]
    assert client.get(f"/khach/hop-dong/{hd04}/pdf").status_code == 403                    # hợp đồng của khách khác


# ---------------------------------------------------------------- Xác nhận đã ký
def test_TC_PSE_09_xac_nhan_ky_doi_trang_thai_cung_luc(client, conn, login):
    tok, hd = lap_hop_dong(client, conn, login)
    login("ql02")
    assert client.post(f"/quan-ly/hop-dong/{hd['id']}/xac-nhan-ky", data={"ngay_ky": date.today().isoformat()}).status_code == 403
    client.post("/dang-xuat")
    login("ql01")
    truoc = (mot(conn, "SELECT COUNT(*) FROM khach_thue")[0], mot(conn, "SELECT COUNT(*) FROM tai_khoan")[0])
    for _ in range(2):
        client.post(f"/quan-ly/hop-dong/{hd['id']}/xac-nhan-ky", data={"ngay_ky": date.today().isoformat()})
    h = mot(conn, "SELECT * FROM hop_dong WHERE id=?", hd["id"])
    ql01 = mot(conn, "SELECT id FROM tai_khoan WHERE ten_dang_nhap='ql01'")[0]
    assert (h["trang_thai"], h["nguoi_xac_nhan_ky"]) == ("HieuLuc", ql01) and h["thoi_diem_xac_nhan_ky"]
    assert mot(conn, "SELECT trang_thai, ma_khach FROM khach_thue WHERE id=?", h["khach_thue_id"])[:] == ("DangThue", "KH09")
    assert mot(conn, "SELECT trang_thai FROM can_ho WHERE id=?", h["can_ho_id"])[0] == "DangThue"
    assert h["trang_thai_coc"] == "DaThu"                                                   # cọc nhận trước khi mở hồ sơ
    # Ký xong: thông báo/email gửi tài khoản – mật khẩu tạm KHÔNG lưu trong CSDL
    tb = mot(conn, "SELECT * FROM thong_bao WHERE loai='HopDong' AND khach_thue_id=? AND tieu_de LIKE 'Ký hợp đồng thành công%'", h["khach_thue_id"])
    assert tb and "kh09" in tb["noi_dung"] and "/dang-nhap" in tb["lien_ket"] and "Mật khẩu tạm:" not in tb["noi_dung"]
    assert mot(conn, "SELECT COUNT(*) FROM thong_bao WHERE loai='HopDong' AND khach_thue_id=?", h["khach_thue_id"])[0] == 1   # ký lặp lại không gửi lại
    assert (mot(conn, "SELECT COUNT(*) FROM khach_thue")[0], mot(conn, "SELECT COUNT(*) FROM tai_khoan")[0]) == (truoc[0], truoc[1] + 1)
    assert mot(conn, "SELECT ten_dang_nhap FROM tai_khoan WHERE khach_thue_id=?", h["khach_thue_id"])[0] == "kh09"
    assert "Đã cho thuê" in client.get("/quan-ly/can-ho").get_data(as_text=True)
    client.post(f"/quan-ly/hop-dong/{hd['id']}/thu-coc", data={"ngay_thu_coc": date.today().isoformat()})
    assert mot(conn, "SELECT trang_thai_coc FROM hop_dong WHERE id=?", hd["id"])[0] == "DaThu"


def test_TC_PSE_10_khong_lap_hai_hop_dong_trung_phong(client, conn, login):
    """Hai khách cùng đồng ý thuê một phòng: chỉ khoản cọc được xác nhận trước giữ được phòng; khách sau bị chặn."""
    ds = []
    for _ in range(2):
        _, yc = dat_lich(client, conn, "A-0105")
        login("ql01")
        client.post(f"/quan-ly/yeu-cau-thue/{yc}/hen-lich", data={"lich_hen": MAI})
        client.post(f"/quan-ly/yeu-cau-thue/{yc}/ket-qua", data={"ket_qua": "DongYThue"})
        client.post("/dang-xuat")
        ds.append(yc)
    assert [mot(conn, "SELECT trang_thai FROM yeu_cau_thue WHERE id=?", y)[0] for y in ds] == ["ChoCoc", "ChoCoc"]
    login("ql01")
    client.post(f"/quan-ly/yeu-cau-thue/{ds[0]}/nhan-coc", data={})
    t = client.post(f"/quan-ly/yeu-cau-thue/{ds[1]}/nhan-coc", data={}, follow_redirects=True).get_data(as_text=True)
    assert "Phòng không còn trống" in t
    assert mot(conn, "SELECT trang_thai_coc FROM yeu_cau_thue WHERE id=?", ds[1])[0] == "ChoChuyen"
    assert mot(conn, "SELECT COUNT(*) FROM ho_so_thue WHERE yeu_cau_thue_id=?", ds[1])[0] == 0
    client.post("/dang-xuat")
    tok = mot(conn, "SELECT ma_truy_cap FROM ho_so_thue WHERE yeu_cau_thue_id=?", ds[0])[0]
    client.post(f"/ho-so/{tok}", data=HO_SO)
    client.post(f"/ho-so/{tok}/xac-nhan", data={"dong_y": "1", "phien_ban": "v1.1"})
    assert mot(conn, "SELECT COUNT(*) FROM hop_dong h JOIN can_ho c ON c.id=h.can_ho_id WHERE c.ma_can_ho='A-0105'")[0] == 1
    # Hủy yêu cầu đã nhận cọc (chưa lập hợp đồng) trả phòng về Trống
    _, yc3 = dat_lich(client, conn, "A-0204")
    login("ql01")
    client.post(f"/quan-ly/yeu-cau-thue/{yc3}/hen-lich", data={"lich_hen": MAI})
    client.post(f"/quan-ly/yeu-cau-thue/{yc3}/ket-qua", data={"ket_qua": "DongYThue"})
    client.post(f"/quan-ly/yeu-cau-thue/{yc3}/nhan-coc", data={})
    assert mot(conn, "SELECT trang_thai FROM can_ho WHERE ma_can_ho='A-0204'")[0] == "DangGiu"
    client.post(f"/quan-ly/yeu-cau-thue/{yc3}/huy", data={"ly_do": "Khách đổi ý, hoàn cọc"})
    assert mot(conn, "SELECT trang_thai FROM can_ho WHERE ma_can_ho='A-0204'")[0] == "Trong"


# ---------------------------------------------------------------- Hóa đơn tháng
def test_TC_PSE_11_hoa_don_tinh_dung_nhap_phat_hanh(client, conn, login):
    hd01 = mot(conn, "SELECT id FROM hop_dong WHERE ma_hop_dong='HD01'")[0]
    login("ql01")
    t = client.get(f"/quan-ly/hoa-don-thang?hop_dong_id={hd01}&ky=01/2027").get_data(as_text=True)
    assert 'value="1310"' in t                                                              # gợi ý đầu kỳ = cuối kỳ trước
    co_ban = {"hop_dong_id": hd01, "ky": "2027-01", "chi_so_dau": "1310", "don_gia_dien": "3800", "han_thanh_toan": "2027-01-10"}
    t = client.post("/quan-ly/hoa-don-thang", data=dict(co_ban, chi_so_cuoi="1300", hanh_dong="xem")).get_data(as_text=True)
    assert "không được nhỏ hơn chỉ số đầu kỳ" in t
    t = client.post("/quan-ly/hoa-don-thang", data=dict(co_ban, chi_so_dau="-5", chi_so_cuoi="10", hanh_dong="xem")).get_data(as_text=True)
    assert "số không âm" in t
    t = client.post("/quan-ly/hoa-don-thang", data=dict(co_ban, chi_so_cuoi="1402.5", hanh_dong="xem")).get_data(as_text=True)
    assert "92,5 kWh" in t and "351.500 đ" in t and "4.551.500 đ" in t                      # 92,5 × 3.800; 4.200.000 + 351.500
    r = client.post("/quan-ly/hoa-don-thang", data=dict(co_ban, chi_so_cuoi="1402.5", hanh_dong="luu"))
    hid = int(r.headers["Location"].rsplit("/", 1)[1])
    h = mot(conn, "SELECT * FROM hoa_don WHERE id=?", hid)
    assert (h["trang_thai_phat_hanh"], h["tong_tien"], h["gia_thue_ap_dung"], h["chi_so_dien_dau"], h["chi_so_dien_cuoi"], h["don_gia_dien"]) == \
        ("Nhap", 4_551_500, 4_200_000, 1310, 1402.5, 3800)
    t = client.post("/quan-ly/hoa-don-thang", data=dict(co_ban, chi_so_cuoi="1500", hanh_dong="luu"), follow_redirects=True).get_data(as_text=True)
    assert "đã có hóa đơn" in t                                                             # trùng hợp đồng trong cùng kỳ
    client.post("/dang-xuat")
    login("kh01")
    assert client.get(f"/hoa-don/{hid}").status_code == 403                                 # nháp: khách chưa thấy
    assert "HDN-202701" not in client.get("/hoa-don/").get_data(as_text=True)
    client.post("/dang-xuat")
    login("ql01")
    client.post(f"/quan-ly/hoa-don-thang/{hid}/phat-hanh")
    client.post(f"/quan-ly/hoa-don-thang/{hid}/phat-hanh")                                  # bấm lặp lại
    assert mot(conn, "SELECT COUNT(*) FROM thong_bao WHERE hoa_don_id=? AND loai='HoaDon'", hid)[0] == 1
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("UPDATE hoa_don SET tong_tien=1 WHERE id=?", (hid,))
    client.post("/dang-xuat")
    login("kh01")
    trang = client.get("/").get_data(as_text=True)
    assert "Hóa đơn HDN-202701-A-0101 kỳ 01/2027" in trang
    ct = client.get(f"/hoa-don/{hid}").get_data(as_text=True)
    assert "4.551.500 đ" in ct and "10/01/2027" in ct and "Tiền phòng" in ct and ">Thanh toán<" in ct


def test_TC_PSE_12_ba_tinh_huong_hoa_don_demo(client, conn, login):
    login("ql01")
    assert "Đã thanh toán" in client.get("/hoa-don/?ky=12/2026&loc=DaThanhToan").get_data(as_text=True)
    client.post("/dang-xuat")
    login("ql03")
    t = client.get("/hoa-don/?loc=QuaHan").get_data(as_text=True)
    assert "HDN-202612-C-0105" in t and "Quá hạn" in t
    client.post("/dang-xuat")
    login("ql02")
    t = client.get("/hoa-don/?loc=ChuaThanhToan").get_data(as_text=True)
    assert "HDN-202612-B-0117" in t and "A-0101" not in t and "C-0105" not in t


# ---------------------------------------------------------------- QR và ghi nhận thanh toán
def test_TC_PSE_13_qr_demo_va_doi_soat_khong_ghi_trung(client, conn, login):
    hid, tong = mot(conn, "SELECT id, tong_tien FROM hoa_don WHERE ma_hoa_don='HDN-202612-B-0117'")
    assert tong == round(14_500_000 * 28 / 31)              # HD07 thuê từ 04/12: tiền phòng 28/31 ngày, 0 kWh (BUG-02)
    tien = f"{tong:,}".replace(",", ".")
    login("kh07")
    t = client.get(f"/hoa-don/{hid}").get_data(as_text=True)
    assert "QR demo" in t and f"{tien} đ" in t and "PSE 202612 B0117" in t and ">Thanh toán<" in t
    svg = client.get(f"/hoa-don/{hid}/qr.svg")
    assert svg.status_code == 200 and svg.mimetype == "image/svg+xml"
    assert mot(conn, "SELECT trang_thai FROM hoa_don WHERE id=?", hid)[0] == "ChuaThanhToan"     # mở QR không đổi trạng thái
    assert client.post(f"/hoa-don/{hid}/doi-soat", data={"ma_giao_dich": "FT123", "so_tien": "14500000", "ngay": date.today().isoformat(),
                                                         "nguon": "QuanLyDoiSoat"}).status_code == 403
    client.post("/dang-xuat")
    login("ql01")
    assert client.get(f"/hoa-don/{hid}").status_code == 403                                  # tòa B
    client.post("/dang-xuat")
    login("ql02")
    du = {"ma_giao_dich": "FT26337ABC", "so_tien": str(tong), "ngay": date.today().isoformat(), "nguon": "QuanLyDoiSoat"}
    client.post(f"/hoa-don/{hid}/doi-soat", data=du)
    client.post(f"/hoa-don/{hid}/doi-soat", data=du)                                         # gửi lặp lại
    assert mot(conn, "SELECT COUNT(*), SUM(so_tien) FROM thanh_toan WHERE hoa_don_id=?", hid)[:] == (1, tong)
    tt = mot(conn, "SELECT * FROM thanh_toan WHERE hoa_don_id=?", hid)
    assert (tt["ma_giao_dich"], tt["nguon_xac_nhan"]) == ("FT26337ABC", "QuanLyDoiSoat") and tt["thoi_diem_ghi"]
    assert mot(conn, "SELECT trang_thai FROM hoa_don WHERE id=?", hid)[0] == "DaThanhToan"
    khac = mot(conn, "SELECT id FROM hoa_don WHERE ma_hoa_don='HDN-202612-C-0105'")[0]
    client.post("/dang-xuat")
    login("ql03")
    t = client.post(f"/hoa-don/{khac}/doi-soat", data=dict(du, so_tien="100"), follow_redirects=True).get_data(as_text=True)
    assert "đã được ghi nhận cho hóa đơn khác" in t
    client.post("/dang-xuat")
    login("kh07")
    t = client.get(f"/hoa-don/{hid}").get_data(as_text=True)
    assert "Đã thanh toán đủ" in t and "FT26337ABC" in t and ">Thanh toán<" not in t and "hop-thoai-qr" not in t


def test_TC_PSE_14_qr_that_tu_cau_hinh(tmp_path, conn, app):
    p = payload_vietqr("970407", "0123456789", 4_551_500, "PSE 202701 A0101")
    assert "0006970407" in p and "01100123456789" in p and "54074551500" in p and "QRIBFTTA" in p
    assert p[-4:] == _crc16(p[:-4])
    app.config.update(BANK_BIN="970407", BANK_ACCOUNT="0123456789", BANK_ACCOUNT_NAME="CONG TY DEMO", BANK_NAME="Techcombank")
    c = app.test_client()
    c.post("/dang-nhap", data={"ten_dang_nhap": "kh07", "mat_khau": db.MAT_KHAU_MAU}, without_csrf=False)
    hid = mot(conn, "SELECT id FROM hoa_don WHERE ma_hoa_don='HDN-202612-B-0117'")[0]
    t = c.get(f"/hoa-don/{hid}").get_data(as_text=True)
    assert "QR demo" not in t and "0123456789" in t and "Techcombank" in t
    assert "Ghi nhận thanh toán mẫu" not in t


# ---------------------------------------------------------------- Cách ly dữ liệu giữa các tòa
def test_TC_PSE_15_cach_ly_toa(client, conn, login):
    login("ql01")
    assert "B-0117" not in client.get("/quan-ly/hop-dong").get_data(as_text=True)
    assert "LX02" not in client.get("/quan-ly/yeu-cau-thue?trang_thai=").get_data(as_text=True)
    for ma in ("HD07", "HD04"):
        hd = mot(conn, "SELECT id FROM hop_dong WHERE ma_hop_dong=?", ma)[0]
        assert client.get(f"/quan-ly/hop-dong/{hd}").status_code == 403
        assert client.get(f"/quan-ly/hop-dong/{hd}/pdf").status_code == 403
    yc = mot(conn, "SELECT id FROM yeu_cau_thue WHERE ma_lich='LX03'")[0]
    assert client.get(f"/quan-ly/yeu-cau-thue/{yc}").status_code == 403
    tb = client.get("/quan-ly/thong-bao").get_data(as_text=True)
    assert "A-0101" in tb and "C-0101" not in tb and "B-0109" not in tb
    hd07 = mot(conn, "SELECT id FROM hop_dong WHERE ma_hop_dong='HD07'")[0]
    assert client.post("/quan-ly/hoa-don-thang", data={"hop_dong_id": hd07, "ky": "2027-01", "chi_so_dau": "1", "chi_so_cuoi": "2",
                                                       "don_gia_dien": "3800", "han_thanh_toan": "2027-01-10",
                                                       "hanh_dong": "luu"}).status_code == 403
    client.post("/dang-xuat")
    login("kh01")
    hd04 = mot(conn, "SELECT id FROM hoa_don WHERE ma_hoa_don='HDN-202612-C-0105'")[0]
    assert client.get(f"/hoa-don/{hd04}").status_code == 403
    assert client.get(f"/hoa-don/{hd04}/qr.svg").status_code == 403


def test_TC_PSE_16_luong_day_du_bang_giao_dien(client, conn, login):
    """Khách KH02 (hồ sơ HS02, hợp đồng HD02 chờ ký): quản lý tòa B xác nhận ký → lập hóa đơn → khách thanh toán QR → đối soát."""
    hd02 = mot(conn, "SELECT * FROM hop_dong WHERE ma_hop_dong='HD02'")
    login("ql02")
    client.post(f"/quan-ly/hop-dong/{hd02['id']}/xac-nhan-ky", data={"ngay_ky": date.today().isoformat()})
    assert mot(conn, "SELECT trang_thai FROM hop_dong WHERE id=?", hd02["id"])[0] == "HieuLuc"
    assert mot(conn, "SELECT trang_thai FROM can_ho WHERE ma_can_ho='B-0109'")[0] == "DangThue"
    assert mot(conn, "SELECT trang_thai, so_giay_to FROM khach_thue WHERE ma_khach='KH02'")[:] == ("DangThue", "ID-DEMO-02")
    r = client.post("/quan-ly/hoa-don-thang", data={"hop_dong_id": hd02["id"], "ky": "2026-12", "chi_so_dau": "500", "chi_so_cuoi": "560",
                                                    "don_gia_dien": "3800", "han_thanh_toan": "2026-12-15", "hanh_dong": "luu"})
    hid = int(r.headers["Location"].rsplit("/", 1)[1])
    client.post(f"/quan-ly/hoa-don-thang/{hid}/phat-hanh")
    # HD02 bắt đầu 05/12: tiền phòng 27/31 ngày (cùng công thức luồng điện nước – BUG-01/02) + 60 kWh
    assert mot(conn, "SELECT tong_tien FROM hoa_don WHERE id=?", hid)[0] == round(10_500_000 * 27 / 31) + 60 * 3800
    t = client.get(f"/hoa-don/{hid}").get_data(as_text=True)
    m = re.search(r'name="ma_giao_dich" value="(DEMO-[^"]+)"', t)
    client.post(f"/hoa-don/{hid}/doi-soat", data={"ma_giao_dich": m.group(1), "so_tien": str(round(10_500_000 * 27 / 31) + 60 * 3800),
                                                  "ngay": date.today().isoformat(), "nguon": "MoPhongDemo"})
    assert mot(conn, "SELECT trang_thai FROM hoa_don WHERE id=?", hid)[0] == "DaThanhToan"
    assert mot(conn, "SELECT nguon_xac_nhan FROM thanh_toan WHERE hoa_don_id=?", hid)[0] == "MoPhongDemo"


# ---------------------------------------------------------------- Gửi email (SMTP giả – không gửi thư thật)
class SMTPGia:
    """Thay smtplib.SMTP: ghi lại thư thay vì gửi. `loi` = ngoại lệ ném ra khi gửi (mô phỏng máy chủ thư lỗi)."""
    thu, dang_nhap, loi = [], [], None

    def __init__(self, may_chu, cong, timeout=None):
        self.may_chu, self.cong = may_chu, cong

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def starttls(self, context=None):
        pass

    def login(self, ten, mat_khau):
        SMTPGia.dang_nhap.append(ten)

    def send_message(self, thu):
        if SMTPGia.loi:
            raise SMTPGia.loi
        SMTPGia.thu.append(thu)


@pytest.fixture
def smtp(app, monkeypatch):
    import smtplib
    SMTPGia.thu, SMTPGia.dang_nhap, SMTPGia.loi = [], [], None
    monkeypatch.setattr(smtplib, "SMTP", SMTPGia)
    app.config.update(MAIL_SERVER="smtp.may-chu-thu.vn", MAIL_PORT=587, MAIL_USERNAME="gui@may-chu-thu.vn", MAIL_PASSWORD="khong-dung")
    return SMTPGia


def test_TC_PSE_17_xac_nhan_lich_gui_email_that_khi_co_smtp(client, conn, login, smtp):
    cid = mot(conn, "SELECT id FROM can_ho WHERE ma_can_ho='A-0102'")[0]
    r = client.post(f"/can-ho/{cid}/hen-xem", data={"ho_ten": "Lê Văn Khách", "so_dien_thoai": "0912000111",
                                                   "email": "khach.that@mail-khach.vn", "thoi_gian": MAI})
    yc = mot(conn, "SELECT id FROM yeu_cau_thue WHERE ma_tra_cuu=?", ma_tra_cuu_tu(r))[0]
    assert smtp.thu == []                                                     # đặt lịch chưa gửi gì
    login("ql01")
    r = client.post(f"/quan-ly/yeu-cau-thue/{yc}/hen-lich", data={"lich_hen": MAI}, follow_redirects=True)
    assert "Đã gửi email thông báo tới khach.that@mail-khach.vn" in r.get_data(as_text=True)
    assert len(smtp.thu) == 1 and smtp.dang_nhap == ["gui@may-chu-thu.vn"]
    thu = smtp.thu[0]
    assert thu["To"] == "khach.that@mail-khach.vn" and thu["Subject"] == "Xác nhận lịch xem phòng A-0102"
    van_ban = thu.get_body(("plain",)).get_content()
    assert "Lịch xem phòng A-0102 lúc" in van_ban and "https://www.google.com/maps/search/?api=1&query=34+Tr" in van_ban
    assert '<a href="https://www.google.com/maps/search/?api=1&amp;query=' in thu.get_body(("html",)).get_content()
    tb = mot(conn, "SELECT * FROM thong_bao WHERE yeu_cau_thue_id=? AND loai='LichXem'", yc)
    assert (tb["kenh"], tb["trang_thai_gui"], tb["loi_gui"]) == ("Email", "DaGuiEmail", None) and tb["thoi_diem_gui"]
    assert "Thời hạn thuê tối thiểu 3 tháng" in van_ban and "Đặt cọc trước 1 tháng tiền thuê = 4.200.000 đ" in van_ban
    assert "cuối mỗi tháng thanh toán tiền thuê cùng tiền điện, tiền nước" in van_ban
    # Đồng ý thuê → email hướng dẫn đặt cọc; nhận cọc → email mời điền hồ sơ
    client.post(f"/quan-ly/yeu-cau-thue/{yc}/ket-qua", data={"ket_qua": "DongYThue"})
    coc = smtp.thu[1].get_body(("plain",)).get_content()
    assert len(smtp.thu) == 2 and smtp.thu[1]["Subject"] == "Đặt cọc giữ phòng A-0102" and "4.200.000 đ" in coc and "/tra-cuu/" in coc
    client.post(f"/quan-ly/yeu-cau-thue/{yc}/nhan-coc", data={"ma_gd": "FT26337"})
    moi = smtp.thu[2].get_body(("plain",)).get_content()
    assert len(smtp.thu) == 3 and "/ho-so/" in moi and "đã ghi nhận tiền cọc 4.200.000 đ" in moi


def test_TC_PSE_18_gui_loi_khong_hong_thao_tac_va_gui_lai(client, conn, login, smtp):
    import smtplib
    cid = mot(conn, "SELECT id FROM can_ho WHERE ma_can_ho='A-0103'")[0]
    r = client.post(f"/can-ho/{cid}/hen-xem", data={"ho_ten": "Lê Văn Khách", "so_dien_thoai": "0912000111",
                                                   "email": "khach.that@mail-khach.vn", "thoi_gian": MAI})
    yc = mot(conn, "SELECT id FROM yeu_cau_thue WHERE ma_tra_cuu=?", ma_tra_cuu_tu(r))[0]
    smtp.loi = smtplib.SMTPAuthenticationError(535, b"Username and Password not accepted")
    login("ql01")
    r = client.post(f"/quan-ly/yeu-cau-thue/{yc}/hen-lich", data={"lich_hen": MAI}, follow_redirects=True)
    assert "Gửi email lỗi" in r.get_data(as_text=True)
    assert mot(conn, "SELECT trang_thai FROM yeu_cau_thue WHERE id=?", yc)[0] == "DaHenLich"   # thao tác chính vẫn thành công
    tb = mot(conn, "SELECT * FROM thong_bao WHERE yeu_cau_thue_id=?", yc)
    assert tb["trang_thai_gui"] == "GuiEmailLoi" and "535" in tb["loi_gui"]          # không ghi “đã gửi”
    trang = client.get("/quan-ly/thong-bao").get_data(as_text=True)
    assert "Gửi email lỗi" in trang and f"/quan-ly/thong-bao/{tb['id']}/gui-lai" in trang
    smtp.loi = None
    r = client.post(f"/quan-ly/thong-bao/{tb['id']}/gui-lai", follow_redirects=True)
    assert "Đã gửi email tới khach.that@mail-khach.vn" in r.get_data(as_text=True)
    tb = mot(conn, "SELECT * FROM thong_bao WHERE id=?", tb["id"])
    assert (tb["trang_thai_gui"], tb["loi_gui"]) == ("DaGuiEmail", None) and len(smtp.thu) == 1
    client.post("/dang-xuat")
    login("ql02")                                                             # quản lý tòa khác không gửi lại được
    assert client.post(f"/quan-ly/thong-bao/{tb['id']}/gui-lai").status_code == 403


def test_TC_PSE_19_khong_gui_ten_mien_demo_va_khi_chua_cau_hinh(client, conn, login, app, smtp):
    ma, yc = dat_lich(client, conn, "A-0104")                                 # email nhung.demo@example.com
    login("ql01")
    client.post(f"/quan-ly/yeu-cau-thue/{yc}/hen-lich", data={"lich_hen": MAI})
    assert smtp.thu == [] and mot(conn, "SELECT trang_thai_gui FROM thong_bao WHERE yeu_cau_thue_id=?", yc)[0] == "LuuTrongUngDung"
    app.config["MAIL_SERVER"] = None                                          # chưa cấu hình → không gửi, không báo đã gửi
    cid = mot(conn, "SELECT id FROM can_ho WHERE ma_can_ho='A-0105'")[0]
    client.post("/dang-xuat")
    r = client.post(f"/can-ho/{cid}/hen-xem", data={"ho_ten": "Lê Văn Khách", "so_dien_thoai": "0912000111",
                                                   "email": "khach.that@mail-khach.vn", "thoi_gian": MAI})
    yc2 = mot(conn, "SELECT id FROM yeu_cau_thue WHERE ma_tra_cuu=?", ma_tra_cuu_tu(r))[0]
    login("ql01")
    r = client.post(f"/quan-ly/yeu-cau-thue/{yc2}/hen-lich", data={"lich_hen": MAI}, follow_redirects=True)
    assert "chưa cấu hình email nên chưa gửi email" in r.get_data(as_text=True)
    assert smtp.thu == [] and mot(conn, "SELECT trang_thai_gui FROM thong_bao WHERE yeu_cau_thue_id=?", yc2)[0] == "LuuTrongUngDung"


def test_TC_PSE_20_giao_dich_loi_khong_gui_email(client, conn, login, smtp):
    """Thông báo tạo trong giao dịch bị ROLLBACK không còn trong CSDL → không gửi."""
    from app.services import email_gui
    cfg = email_gui.cau_hinh({"MAIL_SERVER": "smtp.may-chu-thu.vn", "MAIL_USERNAME": "gui@may-chu-thu.vn", "MAIL_PASSWORD": "khong-dung"})
    assert email_gui.gui_hang_cho(conn, {"MAIL_SERVER": "smtp.may-chu-thu.vn", "MAIL_USERNAME": "gui@may-chu-thu.vn", "MAIL_PASSWORD": "khong-dung"}, [999999]) == {999999: None}
    assert smtp.thu == [] and cfg["cong"] == 587
    assert email_gui.gui_duoc("a@b.vn") and not email_gui.gui_duoc("a@example.com") and not email_gui.gui_duoc("0912345678")


def test_TC_PSE_21_co_ten_dang_nhap_smtp_nhung_chua_co_mat_khau_coi_nhu_chua_cau_hinh():
    from app.services import email_gui
    assert email_gui.cau_hinh({"MAIL_SERVER": "smtp.gmail.com", "MAIL_USERNAME": "a@gmail.com", "MAIL_PASSWORD": ""}) is None
    assert email_gui.cau_hinh({"MAIL_SERVER": "smtp.gmail.com", "MAIL_USERNAME": "a@gmail.com", "MAIL_PASSWORD": "x"}) is not None


def test_TC_PSE_22_sau_khi_xem_khach_tu_tra_loi_dong_y_thue(client, conn, login):
    """Hẹn lịch → thông báo; quản lý đánh dấu đã xem → khách nhận câu hỏi; khách đồng ý → tự mở hồ sơ + gửi link."""
    ma, yc = dat_lich(client, conn)
    login("ql01")
    client.post(f"/quan-ly/yeu-cau-thue/{yc}/hen-lich", data={"lich_hen": MAI})
    assert mot(conn, "SELECT COUNT(*) FROM thong_bao WHERE yeu_cau_thue_id=? AND tieu_de LIKE 'Xác nhận lịch%'", yc)[0] == 1
    r = client.post(f"/quan-ly/yeu-cau-thue/{yc}/ket-qua", data={"ket_qua": "DaXem"}, follow_redirects=True)
    assert "Chưa tới giờ hẹn" in r.get_data(as_text=True)                       # chưa tới giờ xem thì chưa đánh dấu
    conn.execute("UPDATE yeu_cau_thue SET lich_hen='2026-01-01T09:00' WHERE id=?", (yc,))
    client.post(f"/quan-ly/yeu-cau-thue/{yc}/ket-qua", data={"ket_qua": "DaXem"})
    assert mot(conn, "SELECT trang_thai FROM yeu_cau_thue WHERE id=?", yc)[0] == "DaXem"
    hoi = mot(conn, "SELECT * FROM thong_bao WHERE yeu_cau_thue_id=? AND tieu_de LIKE 'Bạn có đồng ý thuê%'", yc)
    assert hoi and f"/tra-cuu/{ma}" in hoi["lien_ket"] and hoi["dia_chi_nhan"] == "nhung.demo@example.com"
    assert mot(conn, "SELECT COUNT(*) FROM ho_so_thue WHERE yeu_cau_thue_id=?", yc)[0] == 0     # chưa mở hồ sơ
    client.post("/dang-xuat")
    t = client.get(f"/tra-cuu/{ma}").get_data(as_text=True)
    assert "Bạn có đồng ý thuê phòng A-0102 không?" in t and "Đồng ý thuê" in t
    assert "Điều kiện thuê" in t and "tối thiểu 3 tháng" in t and "can_ho/mac_dinh.svg" in t        # hình phòng + điều kiện
    t = client.post(f"/tra-cuu/{ma}/tra-loi", data={"tra_loi": "dong_y"}, follow_redirects=True).get_data(as_text=True)
    assert "Tôi đã đọc và đồng ý điều kiện thuê" in t and mot(conn, "SELECT trang_thai FROM yeu_cau_thue WHERE id=?", yc)[0] == "DaXem"
    t = client.post(f"/tra-cuu/{ma}/tra-loi", data={"tra_loi": "dong_y", "dong_y_dieu_kien": "1"},
                    follow_redirects=True).get_data(as_text=True)
    assert "Đặt cọc giữ phòng A-0102" in t and "data:image/svg+xml;base64," in t and "4.200.000 đ" in t
    y = mot(conn, "SELECT * FROM yeu_cau_thue WHERE id=?", yc)
    assert (y["trang_thai"], y["trang_thai_coc"], y["tien_coc_dat"], y["khach_tu_tra_loi"]) == ("ChoCoc", "ChoChuyen", 4_200_000, 1)
    assert y["noi_dung_ck_coc"].startswith("COC LX") and len(y["noi_dung_ck_coc"]) <= 25
    assert mot(conn, "SELECT COUNT(*) FROM ho_so_thue WHERE yeu_cau_thue_id=?", yc)[0] == 0     # chưa cọc thì chưa mở hồ sơ
    assert mot(conn, "SELECT COUNT(*) FROM thong_bao WHERE yeu_cau_thue_id=? AND loai='ThanhToan'", yc)[0] == 1
    client.post(f"/tra-cuu/{ma}/bao-chuyen-coc")
    assert mot(conn, "SELECT trang_thai_coc FROM yeu_cau_thue WHERE id=?", yc)[0] == "DaBaoChuyen"
    assert "Bạn đã báo chuyển khoản" in client.get(f"/tra-cuu/{ma}").get_data(as_text=True)
    # Quản lý đối soát → xác nhận nhận cọc → giữ phòng, mở hồ sơ, gửi link
    login("ql01")
    assert "Đã nhận tiền cọc – gửi link hồ sơ" in client.get(f"/quan-ly/yeu-cau-thue/{yc}").get_data(as_text=True)
    client.post(f"/quan-ly/yeu-cau-thue/{yc}/nhan-coc", data={"ma_gd": "FT26337001"})
    client.post(f"/quan-ly/yeu-cau-thue/{yc}/nhan-coc", data={"ma_gd": "FT26337001"})                 # bấm lặp lại
    client.post("/dang-xuat")
    y = mot(conn, "SELECT * FROM yeu_cau_thue WHERE id=?", yc)
    assert (y["trang_thai"], y["trang_thai_coc"], y["ma_gd_coc"]) == ("DongYThue", "DaNhan", "FT26337001")
    assert mot(conn, "SELECT trang_thai FROM can_ho WHERE ma_can_ho='A-0102'")[0] == "DangGiu"
    hs = mot(conn, "SELECT * FROM ho_so_thue WHERE yeu_cau_thue_id=?", yc)
    moi = mot(conn, "SELECT * FROM thong_bao WHERE yeu_cau_thue_id=? AND loai='HoSo'", yc)
    assert hs and hs["ma_truy_cap"] in moi["lien_ket"] and "đã ghi nhận tiền cọc" in moi["noi_dung"]
    assert "Điền hồ sơ thuê" in client.get(f"/tra-cuu/{ma}").get_data(as_text=True)
    assert mot(conn, "SELECT COUNT(*) FROM ho_so_thue WHERE yeu_cau_thue_id=?", yc)[0] == 1
    # Thời hạn thuê dưới 3 tháng bị từ chối
    t = client.post(f"/ho-so/{hs['ma_truy_cap']}", data=dict(HO_SO, thoi_han_thang="2")).get_data(as_text=True)
    assert "Thời hạn thuê tối thiểu 3 tháng" in t


def test_TC_PSE_23_khach_tra_loi_khong_thue(client, conn, login):
    ma, yc = dat_lich(client, conn)
    login("ql01")
    client.post(f"/quan-ly/yeu-cau-thue/{yc}/hen-lich", data={"lich_hen": MAI})
    conn.execute("UPDATE yeu_cau_thue SET lich_hen='2026-01-01T09:00' WHERE id=?", (yc,))
    client.post(f"/quan-ly/yeu-cau-thue/{yc}/ket-qua", data={"ket_qua": "DaXem"})
    client.post("/dang-xuat")
    client.post(f"/tra-cuu/{ma}/tra-loi", data={"tra_loi": "khong", "ly_do": "Giá cao"})
    y = mot(conn, "SELECT * FROM yeu_cau_thue WHERE id=?", yc)
    assert (y["trang_thai"], y["ly_do_huy"], y["khach_tu_tra_loi"]) == ("KhongThue", "Giá cao", 1)
    assert mot(conn, "SELECT COUNT(*) FROM ho_so_thue WHERE yeu_cau_thue_id=?", yc)[0] == 0
    # Trả lời khi chưa tới bước → từ chối
    ma2, yc2 = dat_lich(client, conn, "A-0103")
    r = client.post(f"/tra-cuu/{ma2}/tra-loi", data={"tra_loi": "dong_y"}, follow_redirects=True)
    assert "không ở bước chờ bạn trả lời" in r.get_data(as_text=True)


def test_TC_PSE_24_thu_co_date_va_message_id_de_khong_hong_dkim():
    from app.services import email_gui
    thu = email_gui.tao_thu({"nguoi_gui": "gui@gmail.com"}, "nhan@gmail.com", "Tiêu đề", "Nội dung", None)
    assert thu["Date"] and thu["Message-ID"].startswith("<") and "\n" not in thu.as_string().split("To:")[0].strip()


def test_TC_PSE_25_link_gui_khach_dung_dia_chi_cong_khai_de_mo_tren_dien_thoai(client, conn, login):
    client.application.config["URL_CONG_KHAI"] = "https://canho-demo.ngrok-free.app"
    ma, yc = dat_lich(client, conn)
    login("ql01")
    client.post(f"/quan-ly/yeu-cau-thue/{yc}/hen-lich", data={"lich_hen": MAI})
    conn.execute("UPDATE yeu_cau_thue SET lich_hen='2026-01-01T09:00' WHERE id=?", (yc,))
    client.post(f"/quan-ly/yeu-cau-thue/{yc}/ket-qua", data={"ket_qua": "DaXem"})
    client.post("/dang-xuat")
    client.post(f"/tra-cuu/{ma}/tra-loi", data={"tra_loi": "dong_y", "dong_y_dieu_kien": "1"})
    login("ql01")
    client.post(f"/quan-ly/yeu-cau-thue/{yc}/nhan-coc", data={})
    ds = [r[0] for r in conn.execute("SELECT lien_ket FROM thong_bao WHERE yeu_cau_thue_id=? AND loai IN ('LichXem','ThanhToan','HoSo') "
                                     "AND lien_ket NOT LIKE '%google.com%'", (yc,))]
    assert len(ds) == 3 and all(l.startswith("https://canho-demo.ngrok-free.app/") for l in ds)
    assert not any("localhost" in l for l in ds)


def test_TC_PSE_26_moi_dong_thu_toi_da_76_ky_tu_de_dkim_khong_hong():
    """RFC 2045: dòng mã hóa ≤ 76 ký tự. Dòng dài hơn bị máy chủ gói lại sau khi ký DKIM → Gmail chặn (550 5.7.30)."""
    import email as _email
    from email import policy as _pol
    from app.services import email_gui
    tieu_de = "Ký hợp đồng thành công – tài khoản khách thuê phòng A-0201"
    noi_dung = ("Lịch xem phòng A-0103 lúc 2026-12-05 10:00. Điểm hẹn tại 34 Trần Phú, Hà Đông, Hà Nội. Google Maps "
                "https://www.google.com/maps/search/?api=1&query=34+Tr%E1%BA%A7n+Ph%C3%BA%2C+H%C3%A0+%C4%90%C3%B4ng\n" * 3)
    thu = email_gui.tao_thu({"nguoi_gui": "gui@gmail.com"}, "nhan@gmail.com", tieu_de, noi_dung, None)
    tho = thu.as_bytes()
    dau, than = tho.split(b"\n\n", 1)
    assert max(len(d) for d in than.split(b"\n")) <= 76 and max(len(d) for d in dau.split(b"\n")) <= 998
    doc = _email.message_from_bytes(tho, policy=_pol.default)
    assert doc["Subject"] == tieu_de and noi_dung in doc.get_body(("plain",)).get_content()


# ---------------------------------------------------------------- Ngân hàng báo có tiền cọc (webhook SePay)
def _cho_coc(client, conn, login, ma_phong="A-0102"):
    ma, yc = dat_lich(client, conn, ma_phong)
    login("ql01")
    client.post(f"/quan-ly/yeu-cau-thue/{yc}/hen-lich", data={"lich_hen": MAI})
    client.post(f"/quan-ly/yeu-cau-thue/{yc}/ket-qua", data={"ket_qua": "DongYThue"})
    client.post("/dang-xuat")
    return ma, yc, mot(conn, "SELECT * FROM yeu_cau_thue WHERE id=?", yc)


def _bao_co(client, nd, so_tien, ma_gd="FT2603381234", khoa="khoa-test"):
    return client.post("/webhook/ngan-hang", without_csrf=True, headers={"Authorization": f"Apikey {khoa}"},
                       json={"id": 9001, "gateway": "Techcombank", "transactionDate": "2026-12-03 19:30:00",
                             "accountNumber": "", "content": nd, "transferType": "in", "transferAmount": so_tien,
                             "referenceCode": ma_gd, "description": f"BankAPINotify {nd}"})


def test_TC_PSE_27_ngan_hang_bao_co_tu_ghi_nhan_coc(app, client, conn, login):
    app.config["NGAN_HANG_WEBHOOK_KEY"] = "khoa-test"
    ma, yc_id, yc = _cho_coc(client, conn, login)
    assert client.get(f"/tra-cuu/{ma}/trang-thai.json").get_json() == {"trang_thai": "ChoCoc", "trang_thai_coc": "ChoChuyen"}
    assert _bao_co(client, yc["noi_dung_ck_coc"], yc["tien_coc_dat"], khoa="sai").status_code == 401
    # ngân hàng viết liền, chữ thường, kèm tiền tố – vẫn khớp "COC LX.. A0102"
    nd = "MBVCB.123 " + yc["noi_dung_ck_coc"].replace(" ", "").lower() + " chuyen tien"
    r = _bao_co(client, nd, yc["tien_coc_dat"])
    assert r.status_code == 200 and r.get_json()["ket_qua"] == "da_nhan_coc"
    y = mot(conn, "SELECT * FROM yeu_cau_thue WHERE id=?", yc_id)
    assert (y["trang_thai"], y["trang_thai_coc"], y["ma_gd_coc"], y["nguoi_nhan_coc"]) == ("DongYThue", "DaNhan", "FT2603381234", None)
    assert mot(conn, "SELECT trang_thai FROM can_ho WHERE id=?", y["can_ho_id"])[0] == "DangGiu"
    assert mot(conn, "SELECT COUNT(*) FROM ho_so_thue WHERE yeu_cau_thue_id=?", yc_id)[0] == 1
    assert mot(conn, "SELECT COUNT(*) FROM thong_bao WHERE yeu_cau_thue_id=? AND loai='HoSo'", yc_id)[0] == 1
    # gửi lặp cùng giao dịch: không mở hồ sơ thứ hai
    assert _bao_co(client, nd, yc["tien_coc_dat"]).get_json()["ket_qua"] == "da_xu_ly"
    assert mot(conn, "SELECT COUNT(*) FROM ho_so_thue WHERE yeu_cau_thue_id=?", yc_id)[0] == 1
    assert client.get(f"/tra-cuu/{ma}/trang-thai.json").get_json()["trang_thai"] == "DongYThue"


def test_TC_PSE_28_ngan_hang_bao_thieu_tien_hoac_khong_khop(app, client, conn, login):
    app.config["NGAN_HANG_WEBHOOK_KEY"] = "khoa-test"
    ma, yc_id, yc = _cho_coc(client, conn, login)
    assert _bao_co(client, "chuyen tien an trua", 50_000, ma_gd="FT1").get_json()["ket_qua"] == "khong_khop"
    kq = _bao_co(client, yc["noi_dung_ck_coc"], yc["tien_coc_dat"] - 1, ma_gd="FT2").get_json()
    assert kq["ket_qua"] == "thieu_tien"
    y = mot(conn, "SELECT * FROM yeu_cau_thue WHERE id=?", yc_id)
    assert (y["trang_thai"], y["trang_thai_coc"], y["ma_gd_coc"]) == ("ChoCoc", "DaBaoChuyen", "FT2")   # quản lý xử lý tay
    assert mot(conn, "SELECT COUNT(*) FROM ho_so_thue WHERE yeu_cau_thue_id=?", yc_id)[0] == 0


def test_TC_PSE_29_webhook_tat_khi_chua_cau_hinh_khoa(client):
    assert client.post("/webhook/ngan-hang", without_csrf=True, json={}).status_code == 404
