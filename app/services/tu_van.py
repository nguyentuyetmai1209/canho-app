"""Tư vấn chọn phòng thông minh (dựa trên luật, giải thích được) và câu hỏi thường gặp.

Khách nhập ngân sách, số người ở, diện tích mong muốn, khu vực và nhu cầu → hệ thống chấm điểm từng loại phòng còn
căn trống (thang 100: ngân sách 35, diện tích 20, khu vực 20, nhu cầu 25) và gợi ý phòng cụ thể theo tầng ưa thích.
Mỗi điểm cộng/trừ đều kèm lý do để khách hiểu vì sao phòng được gợi ý – không dùng mô hình hộp đen.
"""
import re
import sqlite3

KHU_VUC = {"": "Không quan trọng", "Hà Đông": "Hà Đông", "Đống Đa": "Đống Đa", "Nam Từ Liêm": "Nam Từ Liêm"}
NHU_CAU = {
    "ban_cong": "Có ban công",
    "noi_that": "Đầy đủ nội thất / dịch vụ",
    "phong_ngu": "Có phòng ngủ riêng",
}
TANG = {"": "Không quan trọng", "thap": "Tầng thấp (≤ 3)", "cao": "Tầng cao"}
DIEN_TICH_THEO_NGUOI = {1: 20, 2: 28, 3: 40, 4: 55}
VUOT_NGAN_SACH_TOI_DA = 0.10          # vượt ≤ 10% vẫn gợi ý nhưng trừ điểm và cảnh báo


class LoiTuVan(ValueError):
    pass


def _so(v, ten, toi_thieu=0, toi_da=None):
    s = re.sub(r"[.\s,]", "", str(v or "")).strip()
    if not s:
        return None
    if not re.fullmatch(r"[0-9]{1,12}", s):
        raise LoiTuVan(f"{ten} phải là số nguyên")
    n = int(s)
    if n < toi_thieu or (toi_da is not None and n > toi_da):
        raise LoiTuVan(f"{ten} nằm ngoài phạm vi hợp lý")
    return n


def _dac_diem(loai) -> set:
    ten = loai["ten"].lower()
    dd = set()
    if "ban công" in ten:
        dd.add("ban_cong")
    if "đầy đủ nội thất" in ten or "dịch vụ" in ten:
        dd.add("noi_that")
    if "phòng ngủ" in ten:
        dd.add("phong_ngu")
    return dd


def doc_yeu_cau(a) -> dict:
    """Chuẩn hóa tham số GET; ném LoiTuVan với thông báo tiếng Việt nếu sai."""
    nhu_cau = [n for n in (a.getlist("nhu_cau") if hasattr(a, "getlist") else a.get("nhu_cau", [])) if n in NHU_CAU]
    so_nguoi = _so(a.get("so_nguoi"), "Số người ở", 1, 4) or 1
    return {"ngan_sach": _so(a.get("ngan_sach"), "Ngân sách", 1_000_000, 200_000_000),
            "so_nguoi": so_nguoi,
            "dien_tich": _so(a.get("dien_tich"), "Diện tích", 10, 300),
            "khu_vuc": a.get("khu_vuc", "") if a.get("khu_vuc", "") in KHU_VUC else "",
            "tang": a.get("tang", "") if a.get("tang", "") in TANG else "",
            "nhu_cau": nhu_cau}


def goi_y(conn: sqlite3.Connection, yc: dict, so_luong: int = 5) -> list:
    """Danh sách loại phòng phù hợp nhất (điểm giảm dần), mỗi loại kèm lý do và tối đa 3 phòng trống cụ thể."""
    vnd = lambda x: f"{x:,}".replace(",", ".") + " đ"
    can_dt = yc["dien_tich"] or DIEN_TICH_THEO_NGUOI.get(yc["so_nguoi"], 20)
    kq = []
    for l in conn.execute("""SELECT l.*, t.ten AS ten_toa, t.dia_chi, t.so_tang,
                                    (SELECT COUNT(*) FROM can_ho c WHERE c.ma_loai=l.ma AND c.trang_thai='Trong') AS so_trong
                             FROM loai_phong l JOIN toa_nha t ON t.ma=l.toa_nha"""):
        if not l["so_trong"]:
            continue
        diem, ly_do = 0, []
        # Ngân sách (35)
        if yc["ngan_sach"]:
            if l["gia_thue"] <= yc["ngan_sach"]:
                diem += 35
                du = yc["ngan_sach"] - l["gia_thue"]
                ly_do.append((True, "Trong ngân sách" + (f", còn dư {vnd(du)}/tháng" if du else "")))
            elif l["gia_thue"] <= yc["ngan_sach"] * (1 + VUOT_NGAN_SACH_TOI_DA):
                diem += 10
                ly_do.append((False, f"Vượt ngân sách {vnd(l['gia_thue'] - yc['ngan_sach'])}/tháng"))
            else:
                continue
        else:
            diem += 35
        # Diện tích (20)
        if l["dien_tich"] >= can_dt:
            diem += 20
            ly_do.append((True, f"{l['dien_tich']:g} m² – đủ cho {yc['so_nguoi']} người (cần ≥ {can_dt} m²)"))
        elif l["dien_tich"] >= can_dt * 0.8:
            diem += 8
            ly_do.append((False, f"{l['dien_tich']:g} m² – hơi chật so với mong muốn {can_dt} m²"))
        else:
            continue
        # Khu vực (20)
        if not yc["khu_vuc"] or yc["khu_vuc"] in l["dia_chi"]:
            diem += 20
            if yc["khu_vuc"]:
                ly_do.append((True, f"Đúng khu vực {yc['khu_vuc']}"))
        else:
            ly_do.append((False, f"Ở {l['dia_chi'].split(',')[-2].strip()}, không phải {yc['khu_vuc']}"))
        # Nhu cầu (25, chia đều)
        dd = _dac_diem(l)
        if yc["nhu_cau"]:
            khop = [n for n in yc["nhu_cau"] if n in dd]
            diem += round(25 * len(khop) / len(yc["nhu_cau"]))
            ly_do += [(n in dd, NHU_CAU[n] if n in dd else "Không " + NHU_CAU[n][0].lower() + NHU_CAU[n][1:]) for n in yc["nhu_cau"]]
        else:
            diem += 25
        # Phòng trống cụ thể, ưu tiên tầng theo mong muốn
        thu_tu = {"thap": "c.tang ASC", "cao": "c.tang DESC"}.get(yc["tang"], "c.tang ASC")
        phong = [dict(r) for r in conn.execute(f"""SELECT c.id, c.ma_can_ho, c.tang FROM can_ho c
                                                  WHERE c.ma_loai=? AND c.trang_thai='Trong' ORDER BY {thu_tu}, c.so_can_ho LIMIT 3""",
                                               (l["ma"],))]
        if yc["tang"] == "thap" and phong and phong[0]["tang"] > 3:
            ly_do.append((False, f"Phòng trống thấp nhất ở tầng {phong[0]['tang']}"))
        kq.append({"loai": dict(l), "diem": min(diem, 100), "ly_do": ly_do, "phong": phong,
                   "tien_coc": l["gia_thue"] * l["so_thang_coc"]})
    kq.sort(key=lambda x: (-x["diem"], x["loai"]["gia_thue"]))
    return kq[:so_luong]


FAQ = [
    ("Đặt lịch xem phòng có mất phí không?",
     "Không. Bạn chọn phòng, bấm “Xem chi tiết & đặt lịch”, nhập họ tên, số điện thoại và thời gian muốn xem. Quản lý tòa xác nhận "
     "lịch và gửi thông báo; bạn theo dõi bằng mã tra cứu ở mục “Tra cứu yêu cầu”."),
    ("Tiền cọc là bao nhiêu và khi nào được hoàn?",
     "Mọi phòng đặt cọc trước 1 tháng tiền thuê (chuyển khoản qua mã QR sau khi bạn đồng ý thuê). Khi trả phòng, quản lý lập biên bản kiểm tra, chốt "
     "điện nước; tiền cọc được trừ tiền phòng các ngày chưa thanh toán, điện nước cuối, công nợ hóa đơn và chi phí hư hỏng (nếu có), "
     "phần còn lại hoàn cho bạn. Bạn nhận thông báo quyết toán chi tiết từng khoản."),
    ("Thời hạn thuê tối thiểu bao lâu?",
     "Tối thiểu 3 tháng (tối đa 60 tháng). Sau khi cọc, các tháng sau cuối mỗi tháng thanh toán tiền thuê cùng tiền điện, tiền nước "
     "theo chỉ số công tơ."),
    ("Ký hợp đồng cần giấy tờ gì?",
     "Sau buổi xem, bạn nhận email hỏi có đồng ý thuê không. Đồng ý → chuyển cọc qua mã QR; khi hệ thống ghi nhận tiền cọc, bạn nhận "
     "link hồ sơ (hiệu lực 14 ngày) để điền thông tin Bên B: họ tên, số CCCD, ngày cấp, nơi cấp, địa chỉ thường trú. Hệ thống tạo hợp "
     "đồng PDF để bạn đọc trước khi ký; ký xong, tài khoản và mật khẩu khách thuê được gửi qua email."),
    ("Tiền thuê tháng đầu tính thế nào nếu tôi vào ở giữa tháng?",
     "Tiền phòng và phí dịch vụ tính theo số ngày thực tế: giá thuê × số ngày ở ÷ số ngày của tháng. Điện, nước tính theo chỉ số công tơ."),
    ("Thanh toán hóa đơn bằng cách nào?",
     "Mỗi hóa đơn có mã QR VietQR kèm sẵn số tiền và nội dung chuyển khoản. Sau khi chuyển, bạn gửi “Báo chuyển khoản”; quản lý "
     "đối chiếu sao kê rồi xác nhận. Hệ thống nhắc trước hạn thanh toán 3 ngày và khi quá hạn."),
    ("Điện nước tính giá bao nhiêu?",
     "Điện mặc định 3.800 đ/kWh (theo hợp đồng); nước và phí dịch vụ (nếu có) ghi trong phụ lục phí của hợp đồng."),
    ("Phòng hỏng hóc thì báo thế nào?",
     "Đăng nhập tài khoản khách thuê → Sửa chữa → Gửi yêu cầu (có thể đính kèm ảnh, chọn mức Gấp). Bạn theo dõi trạng thái và xác nhận "
     "khi đã sửa xong. Yêu cầu gấp không được cập nhật quá 1 ngày sẽ được cảnh báo cho quản lý."),
    ("Muốn gia hạn hoặc trả phòng trước hạn?",
     "Hệ thống nhắc bạn trước khi hợp đồng hết hạn 60, 30 và 7 ngày. Liên hệ quản lý tòa để gia hạn (lập phụ lục) hoặc hẹn ngày trả "
     "phòng và kiểm tra bàn giao."),
]
