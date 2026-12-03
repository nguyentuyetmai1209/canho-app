"""Chính sách cho thuê áp dụng cho mọi phòng (gửi kèm email, hiện trên trang xác nhận và kiểm tra khi lập hồ sơ).

- Thời hạn thuê tối thiểu 3 tháng.
- Đặt cọc trước 1 tháng tiền thuê để giữ phòng (chuyển khoản qua mã QR); cọc hoàn khi trả phòng theo biên bản.
- Các tháng sau: cuối mỗi tháng thanh toán tiền thuê kèm tiền điện, tiền nước theo chỉ số công tơ.
"""
THOI_HAN_TOI_THIEU_THANG = 3
THOI_HAN_TOI_DA_THANG = 60
SO_THANG_COC = 1


def _vnd(x: int) -> str:
    return f"{x:,}".replace(",", ".") + " đ"


def dieu_kien_thue(gia_thue: int | None = None) -> list[str]:
    coc = f" = {_vnd(gia_thue * SO_THANG_COC)}" if gia_thue else ""
    return [f"Thời hạn thuê tối thiểu {THOI_HAN_TOI_THIEU_THANG} tháng.",
            f"Đặt cọc trước {SO_THANG_COC} tháng tiền thuê{coc} để giữ phòng (chuyển khoản qua mã QR); "
            "tiền cọc được hoàn khi trả phòng theo biên bản bàn giao.",
            "Các tháng sau: cuối mỗi tháng thanh toán tiền thuê cùng tiền điện, tiền nước theo chỉ số công tơ thực tế."]


def dieu_kien_van_ban(gia_thue: int | None = None) -> str:
    return "ĐIỀU KIỆN THUÊ:\n" + "\n".join(f"- {d}" for d in dieu_kien_thue(gia_thue))
