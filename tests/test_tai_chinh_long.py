"""Kiểm thử bổ sung phân hệ Tài chính (Nguyễn Hoàng Long – DT):
- Rà soát điện nước: chỉ số giảm, chỉ số âm, trùng kỳ qua HTTP route & service;
- Lập hóa đơn: tính phí chính xác và chặn lập khi thiếu dữ liệu điện nước;
- Thanh toán nhiều lần, vượt công nợ, đã thu đủ, đối soát báo cáo & phân quyền HTTP.
"""
import pytest

from app.services import LoiNghiepVu
from app.services import dien_nuoc_hoa_don as dnhd
from app.services import finance as F


def test_long_route_dien_nuoc_chi_so_giam_va_am_bi_chan(conn, client, login):
    """Kiểm tra route /quan-ly/dien-nuoc/ghi chặn chỉ số giảm (mới < cũ) và chỉ số âm."""
    login("ql01")
    ch_id = conn.execute("SELECT id FROM can_ho WHERE ma_can_ho='CH-101'").fetchone()[0]
    truoc = conn.execute("SELECT COUNT(*) FROM chi_so_dien_nuoc WHERE can_ho_id=? AND ky='11/2026'", (ch_id,)).fetchone()[0]

    # Chỉ số điện mới (1300) < điện cũ (1350)
    r_giam = client.post(
        "/quan-ly/dien-nuoc/ghi",
        data={
            "can_ho_id": str(ch_id),
            "ky": "11/2026",
            "dien_cu": "1350",
            "dien_moi": "1300",
            "nuoc_cu": "88",
            "nuoc_moi": "95",
            "cung_cong_to": "1",
        },
        follow_redirects=True,
    )
    assert "nhỏ hơn chỉ số cũ" in r_giam.get_data(as_text=True)

    # Chỉ số âm
    r_am = client.post(
        "/quan-ly/dien-nuoc/ghi",
        data={
            "can_ho_id": str(ch_id),
            "ky": "11/2026",
            "dien_cu": "1350",
            "dien_moi": "-15",
            "nuoc_cu": "88",
            "nuoc_moi": "95",
            "cung_cong_to": "1",
        },
        follow_redirects=True,
    )
    assert "phải là số không âm" in r_am.get_data(as_text=True)

    sau = conn.execute("SELECT COUNT(*) FROM chi_so_dien_nuoc WHERE can_ho_id=? AND ky='11/2026'", (ch_id,)).fetchone()[0]
    assert sau == truoc


def test_long_service_dien_nuoc_trung_ky_va_lap_hoa_don_so_le(conn, tk):
    """Kiểm tra chặn trùng kỳ trên CH-101 và tính hóa đơn kỳ 11/2026 có số lẻ."""
    ch_id = conn.execute("SELECT id FROM can_ho WHERE ma_can_ho='CH-301'").fetchone()[0]
    hd_id = conn.execute("SELECT id FROM hop_dong WHERE ma_hop_dong='HD-2026-05'").fetchone()[0]

    # Đã có kỳ 10/2026 trong dữ liệu demo -> ghi trùng kỳ 10/2026 phải bị từ chối
    with pytest.raises(LoiNghiepVu, match="Đã có chỉ số"):
        dnhd.ghi_chi_so(
            conn,
            tk("ql02"),
            can_ho_id=ch_id,
            ky="10/2026",
            dien_cu="815",
            dien_moi="948",
            nuoc_cu="62",
            nuoc_moi="69",
            ngay_ghi="2026-10-31",
            xac_nhan_cung_cong_to=True,
        )

    # Ghi chỉ số kỳ 11/2026 nối tiếp kỳ 10/2026 (1318 -> 1451 = 133 kWh; 122 -> 129 = 7 m3)
    dnhd.ghi_chi_so(
        conn,
        tk("ql02"),
        can_ho_id=ch_id,
        ky="11/2026",
        dien_cu="1318",
        dien_moi="1451",
        nuoc_cu="122",
        nuoc_moi="129",
        ngay_ghi="2026-11-30",
        xac_nhan_cung_cong_to=True,
    )
    kq = dnhd.lap_hoa_don(conn, tk("ql02"), hop_dong_id=hd_id, ky="11/2026", ngay_lap="2026-12-01")
    # Tiền thuê 4.000.000 + 133*3.800 (505.400) + 7*25.000 (175.000) + DV 150.000 = 4.830.400
    assert kq["tong_tien"] == 4_830_400


def test_long_route_thanh_toan_nhieu_lan_va_vuot_cong_no(conn, client, login, hd):
    """Kiểm tra HTTP route thanh toán nhiều lần, chặn vượt công nợ và tất toán hóa đơn."""
    login("ql01")
    h = hd("HDN-202610-201")  # Phải thu: 4.500.000đ

    r1 = client.post(
        f"/hoa-don/{h}/thanh-toan",
        data={"so_tien": "2500000", "ngay": "2026-11-01", "phuong_thuc": "ChuyenKhoan"},
        follow_redirects=True,
    )
    assert "Ghi nhận thanh toán thành công" in r1.get_data(as_text=True)

    r2 = client.post(
        f"/hoa-don/{h}/thanh-toan",
        data={"so_tien": "1500000", "ngay": "2026-11-05", "phuong_thuc": "ChuyenKhoan"},
        follow_redirects=True,
    )
    assert "Ghi nhận thanh toán thành công" in r2.get_data(as_text=True)

    # Còn nợ 500.000đ, thử nhập 600.000đ (QT-08)
    r_thua = client.post(
        f"/hoa-don/{h}/thanh-toan",
        data={"so_tien": "600000", "ngay": "2026-11-10", "phuong_thuc": "ChuyenKhoan"},
        follow_redirects=True,
    )
    assert "vượt số còn phải trả" in r_thua.get_data(as_text=True)
    assert F.tong_hop(conn, h) == {"phai_thu": 4_500_000, "thuc_thu": 4_000_000, "cong_no": 500_000}

    # Nhập đúng 500.000đ sau khi xử lý phần thừa ngoài hệ thống -> tất toán
    r3 = client.post(
        f"/hoa-don/{h}/thanh-toan",
        data={"so_tien": "500000", "ngay": "2026-11-10", "phuong_thuc": "ChuyenKhoan", "ghi_chu": "Hoàn 100k ngoài HT"},
        follow_redirects=True,
    )
    assert "Ghi nhận thanh toán thành công" in r3.get_data(as_text=True)
    assert F.tong_hop(conn, h) == {"phai_thu": 4_500_000, "thuc_thu": 4_500_000, "cong_no": 0}


def test_long_phan_quyen_va_bao_cao_route(conn, client, login, tk, hd):
    """Khách thuê không xem được hóa đơn người khác, không vào được báo cáo; quản lý xem đúng phạm vi."""
    h102 = hd("HDN-202610-102")
    F.ghi_nhan_thanh_toan(conn, tk("ql01"), h102, 1_000_000, "2026-11-02", "ChuyenKhoan")

    login("kt01")
    assert client.get(f"/hoa-don/{h102}").status_code == 403
    assert client.get("/hoa-don/bao-cao?ky=10/2026").status_code == 403
    client.post("/dang-xuat")

    login("ql01")
    r_bc = client.get("/hoa-don/bao-cao?ky=10/2026")
    assert r_bc.status_code == 200
    html = r_bc.get_data(as_text=True)
    # Phạm vi ql01 (tòa A): CH-101 (5.470.000) + CH-102 (3.000.000) + CH-201 (4.500.000) + CH-202 (6.550.000) = 19.520.000
    assert "19.520.000" in html
    assert "1.000.000" in html
    assert "18.520.000" in html
