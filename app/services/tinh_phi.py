"""Tính phí điện nước và tiền thuê theo thiết kế D&T v1.0.

Tham chiếu: FR-DN-02, FR-HDA-01; QD-01..QD-05.
Đây là lõi tính toán thuần, chưa tự ghi vào CSDL hoặc phát hành hóa đơn.
"""

import calendar
import re
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP


class LoiTinhPhi(ValueError):
    """Dữ liệu đầu vào không phù hợp quy tắc tính phí."""


def _chi_so(gia_tri, ten: str) -> Decimal:
    """Nhận chuỗi số không âm (dùng dấu chấm làm phần thập phân)."""
    if isinstance(gia_tri, bool) or gia_tri is None:
        raise LoiTinhPhi(f"{ten} phải là số không âm")
    s = str(gia_tri).strip()
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", s):
        raise LoiTinhPhi(f"{ten} phải là số không âm; không dùng dấu phân cách hàng nghìn")
    try:
        result = Decimal(s)
    except InvalidOperation as e:
        raise LoiTinhPhi(f"{ten} không hợp lệ") from e
    if not result.is_finite() or result >= Decimal('1e15'):
        raise LoiTinhPhi(f"{ten} vượt phạm vi cho phép")
    return result


def _tien(gia_tri, ten: str, *, duong: bool = False) -> Decimal:
    """Giá và tiền nhập bằng đồng nguyên; không nhập 3.800 với ý nghĩa 3800."""
    if isinstance(gia_tri, bool) or gia_tri is None:
        raise LoiTinhPhi(f"{ten} phải là số nguyên VNĐ")
    s = str(gia_tri).strip()
    if not re.fullmatch(r"[0-9]+", s):
        raise LoiTinhPhi(f"{ten} phải là số nguyên VNĐ không âm")
    result = Decimal(s)
    if (duong and result == 0) or result > 999_999_999_999:
        raise LoiTinhPhi(f"{ten} nằm ngoài phạm vi cho phép")
    return result


def _ngay(gia_tri: str, ten: str) -> date:
    if not isinstance(gia_tri, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", gia_tri):
        raise LoiTinhPhi(f"{ten} phải theo định dạng YYYY-MM-DD")
    try:
        return date.fromisoformat(gia_tri)
    except ValueError as e:
        raise LoiTinhPhi(f"{ten} không phải ngày hợp lệ") from e


def _lam_tron_dong(gia_tri: Decimal) -> int:
    return int(gia_tri.quantize(Decimal('1'), rounding=ROUND_HALF_UP))


def tinh_phi_ky(*, ky: str, dien_cu, dien_moi, nuoc_cu, nuoc_moi,
                 don_gia_dien, don_gia_nuoc, gia_thue, phi_dich_vu,
                 tu_ngay: str, den_ngay: str) -> dict:
    """Trả về căn cứ và bốn khoản phí của đúng một hợp đồng trong kỳ.

    Đầu vào đã biết từ cấu hình phí theo hợp đồng/kỳ và chỉ số theo căn hộ/kỳ.
    Không tự suy đoán chỉ số kỳ đầu, không tự xử lý thay công tơ hay hai
    hợp đồng cùng một căn hộ trong một kỳ: service làm việc với DB phải chặn.
    """
    if not isinstance(ky, str) or not re.fullmatch(r"(?:0[1-9]|1[0-2])/\d{4}", ky):
        raise LoiTinhPhi("Kỳ phải ở dạng MM/YYYY")
    thang, nam = map(int, ky.split('/'))
    if nam == 0:
        raise LoiTinhPhi("Năm không hợp lệ")
    dau_ky = date(nam, thang, 1)
    so_ngay_thang = calendar.monthrange(nam, thang)[1]
    cuoi_ky = date(nam, thang, so_ngay_thang)
    bd = _ngay(tu_ngay, "Từ ngày")
    kt = _ngay(den_ngay, "Đến ngày")
    if bd < dau_ky or kt > cuoi_ky or bd > kt:
        raise LoiTinhPhi("Khoảng ngày thuê phải nằm trong kỳ và có thứ tự hợp lệ")

    dc = _chi_so(dien_cu, 'Chỉ số điện cũ')
    dm = _chi_so(dien_moi, 'Chỉ số điện mới')
    nc = _chi_so(nuoc_cu, 'Chỉ số nước cũ')
    nm = _chi_so(nuoc_moi, 'Chỉ số nước mới')
    if dm < dc:
        raise LoiTinhPhi('Chỉ số điện mới nhỏ hơn chỉ số cũ: cần kiểm tra công tơ')
    if nm < nc:
        raise LoiTinhPhi('Chỉ số nước mới nhỏ hơn chỉ số cũ: cần kiểm tra công tơ')

    dg_dien = _tien(don_gia_dien, 'Đơn giá điện')
    dg_nuoc = _tien(don_gia_nuoc, 'Đơn giá nước')
    tien_thue_thang = _tien(gia_thue, 'Giá thuê', duong=True)
    dich_vu_thang = _tien(phi_dich_vu, 'Phí dịch vụ')
    so_ngay_thue = (kt - bd).days + 1
    ti_le = Decimal(so_ngay_thue) / Decimal(so_ngay_thang)

    dong = {
        'TienThue': _lam_tron_dong(tien_thue_thang * ti_le),
        'Dien': _lam_tron_dong((dm - dc) * dg_dien),
        'Nuoc': _lam_tron_dong((nm - nc) * dg_nuoc),
        'DichVuKhac': _lam_tron_dong(dich_vu_thang * ti_le),
    }
    return {
        'ky': ky,
        'tu_ngay': bd.isoformat(),
        'den_ngay': kt.isoformat(),
        'so_ngay_thue': so_ngay_thue,
        'so_ngay_thang': so_ngay_thang,
        'dien_tieu_thu': str(dm - dc),
        'nuoc_tieu_thu': str(nm - nc),
        'khoan': dong,
        'tong_tien': sum(dong.values()),
    }
