"""Điều khoản hợp đồng (có phiên bản) và tạo PDF hợp đồng tiếng Việt từ hồ sơ đã lưu.

- Font DejaVu Sans đóng gói trong `app/fonts` (giấy phép tự do, xem LICENSE-DejaVu.txt) nên PDF hiển thị đủ dấu tiếng Việt
  trên mọi máy, không phụ thuộc font hệ điều hành.
- PDF lưu ở `instance/hop_dong_pdf/<ten_pdf>` cùng mã SHA-256 trong bảng hop_dong. Nội dung chỉ lấy từ các cột đã khóa
  của hợp đồng (trigger trg_hop_dong_khoa_dieu_khoan) và ngày tạo cố định = thời điểm khách đồng ý, nên tải lại hoặc
  tạo lại khi mất tệp vẫn ra đúng bản đã lập.
"""
import hashlib
from datetime import date, datetime
from pathlib import Path

from fpdf import FPDF

THU_MUC_FONT = Path(__file__).resolve().parent.parent / "fonts"

PHIEN_BAN_DIEU_KHOAN = "v1.1"   # v1.1: thuê tối thiểu 3 tháng, cọc 1 tháng trước khi lập hồ sơ, thu điện + nước cuối tháng
DIEU_KHOAN = {
    "v1.0": [
        ("Mục đích thuê", "Bên A cho Bên B thuê phòng nêu trên để ở. Bên B không cho thuê lại, không chuyển nhượng khi chưa có "
                          "đồng ý bằng văn bản của Bên A. Số người ở không vượt quá số đã khai trong hồ sơ."),
        ("Giá thuê và thanh toán", "Giá thuê cố định trong thời hạn hợp đồng. Hằng tháng Bên A phát hành hóa đơn gồm tiền phòng và "
                                   "tiền điện tính theo chỉ số công tơ; Bên B thanh toán trước hạn ghi trên hóa đơn bằng chuyển "
                                   "khoản (mã QR trên cổng khách thuê) hoặc tiền mặt có biên nhận."),
        ("Tiền cọc", "Bên B đặt cọc số tiền ghi tại Điều khoản thuê khi ký hợp đồng giấy. Tiền cọc được hoàn trả khi kết thúc hợp "
                     "đồng sau khi trừ các khoản còn nợ và chi phí khắc phục hư hỏng do Bên B gây ra (nếu có)."),
        ("Hiệu lực", "Hợp đồng chỉ có hiệu lực khi hai bên ký bản in và Bên A xác nhận đã ký trên hệ thống. Việc Bên B đồng ý điều "
                     "khoản trực tuyến là căn cứ lập bản hợp đồng này, chưa thay thế chữ ký."),
        ("Trách nhiệm Bên A", "Bàn giao phòng đúng hiện trạng; bảo đảm điện, nước, an ninh chung; tiếp nhận và xử lý yêu cầu sửa "
                              "chữa qua hệ thống trong thời gian hợp lý."),
        ("Trách nhiệm Bên B", "Sử dụng phòng đúng mục đích, giữ gìn tài sản, tuân thủ nội quy tòa nhà, báo hư hỏng qua hệ thống và "
                              "thanh toán đúng hạn."),
        ("Chấm dứt hợp đồng", "Bên muốn chấm dứt trước hạn báo trước ít nhất 30 ngày. Khi kết thúc, hai bên lập biên bản bàn giao, "
                              "chốt chỉ số điện và quyết toán tiền cọc."),
        ("Dữ liệu cá nhân", "Thông tin trong hồ sơ chỉ dùng để quản lý hợp đồng, hóa đơn và liên hệ với Bên B."),
    ],
    "v1.1": [
        ("Mục đích thuê", "Bên A cho Bên B thuê phòng nêu trên để ở. Bên B không cho thuê lại, không chuyển nhượng khi chưa có "
                          "đồng ý bằng văn bản của Bên A. Số người ở không vượt quá số đã khai trong hồ sơ."),
        ("Thời hạn thuê", "Thời hạn thuê tối thiểu 3 tháng, ghi tại Điều khoản thuê. Gia hạn bằng phụ lục hợp đồng."),
        ("Giá thuê và thanh toán", "Giá thuê cố định trong thời hạn hợp đồng. Cuối mỗi tháng Bên A phát hành hóa đơn gồm tiền "
                                   "phòng, tiền điện và tiền nước tính theo chỉ số công tơ thực tế; Bên B thanh toán trước hạn ghi "
                                   "trên hóa đơn bằng chuyển khoản (mã QR trên cổng khách thuê) hoặc tiền mặt có biên nhận."),
        ("Tiền cọc", "Bên B đã đặt cọc trước 1 tháng tiền thuê để giữ phòng (số tiền ghi tại Điều khoản thuê). Tiền cọc không trừ "
                     "vào tiền thuê hằng tháng và được hoàn trả khi kết thúc hợp đồng sau khi trừ các khoản còn nợ và chi phí khắc "
                     "phục hư hỏng do Bên B gây ra (nếu có)."),
        ("Hiệu lực", "Hợp đồng chỉ có hiệu lực khi hai bên ký bản in và Bên A xác nhận đã ký trên hệ thống. Việc Bên B đồng ý điều "
                     "khoản trực tuyến là căn cứ lập bản hợp đồng này, chưa thay thế chữ ký. Sau khi xác nhận ký, Bên B nhận tài "
                     "khoản khách thuê qua email."),
        ("Trách nhiệm Bên A", "Bàn giao phòng đúng hiện trạng; bảo đảm điện, nước, an ninh chung; tiếp nhận và xử lý yêu cầu sửa "
                              "chữa qua hệ thống trong thời gian hợp lý."),
        ("Trách nhiệm Bên B", "Sử dụng phòng đúng mục đích, giữ gìn tài sản, tuân thủ nội quy tòa nhà, báo hư hỏng qua hệ thống và "
                              "thanh toán đúng hạn."),
        ("Chấm dứt hợp đồng", "Bên muốn chấm dứt trước hạn báo trước ít nhất 30 ngày. Khi kết thúc, hai bên lập biên bản bàn giao, "
                              "chốt chỉ số điện, nước và quyết toán tiền cọc."),
        ("Dữ liệu cá nhân", "Thông tin trong hồ sơ chỉ dùng để quản lý hợp đồng, hóa đơn và liên hệ với Bên B."),
    ],
}


def dieu_khoan(phien_ban: str = PHIEN_BAN_DIEU_KHOAN) -> list:
    return DIEU_KHOAN[phien_ban]


def _vnd(so) -> str:
    return f"{int(so):,}".replace(",", ".") + " đ"


def _ngay(gia_tri) -> str:
    if not gia_tri:
        return "—"
    try:
        return date.fromisoformat(str(gia_tri)[:10]).strftime("%d/%m/%Y")
    except ValueError:
        return str(gia_tri)


def _gio(gia_tri) -> str:
    try:
        return datetime.fromisoformat(str(gia_tri).replace(" ", "T")).strftime("%H:%M ngày %d/%m/%Y")
    except ValueError:
        return str(gia_tri)


class _PDF(FPDF):
    def footer(self):
        self.set_y(-12)
        self.set_font("DejaVu", size=7)
        self.set_text_color(110)
        self.cell(0, 5, f"Bản hợp đồng lập từ hồ sơ trên hệ thống CNPM-PSE.G202 – dữ liệu demo · Trang {self.page_no()}/{{nb}}",
                  align="C")


def tao_pdf_bytes(hd: dict) -> bytes:
    """hd: bản ghi hợp đồng đầy đủ (cho_thue.lay_hop_dong) – chỉ dùng các trường đã khóa."""
    pdf = _PDF(format="A4")
    pdf.set_margins(18, 16, 18)
    pdf.set_auto_page_break(True, 16)
    pdf.add_font("DejaVu", "", str(THU_MUC_FONT / "DejaVuSans.ttf"))
    pdf.add_font("DejaVu", "B", str(THU_MUC_FONT / "DejaVuSans-Bold.ttf"))
    tao_luc = datetime.fromisoformat(str(hd["thoi_diem_dong_y"]).replace(" ", "T"))
    pdf.set_creation_date(tao_luc)
    pdf.set_title(f"Hợp đồng {hd['ma_hop_dong']}")
    pdf.set_author("CNPM-PSE.G202")
    pdf.set_producer("CNPM-PSE.G202")
    pdf.add_page()
    w = pdf.epw

    def dong(chu, co=10, dam=False, can="L", cao=5.6):
        pdf.set_font("DejaVu", "B" if dam else "", co)
        pdf.multi_cell(w, cao, chu, align=can, new_x="LMARGIN", new_y="NEXT")

    def hang(nhan, gia_tri):
        pdf.set_font("DejaVu", "", 10)
        pdf.cell(52, 6, nhan)
        pdf.set_font("DejaVu", "B", 10)
        pdf.multi_cell(w - 52, 6, str(gia_tri), new_x="LMARGIN", new_y="NEXT")

    dong("CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM", 11, True, "C")
    dong("Độc lập – Tự do – Hạnh phúc", 10, False, "C")
    pdf.ln(4)
    dong("HỢP ĐỒNG THUÊ CĂN HỘ DỊCH VỤ", 15, True, "C", 8)
    dong(f"Số: {hd['ma_hop_dong']} · Lập ngày {_ngay(hd['ngay_lap'])}", 10, False, "C")
    pdf.ln(3)

    dong("BÊN CHO THUÊ (BÊN A)", 11, True)
    hang("Tên", hd.get("ben_a_ten") or "—")
    hang("Mã số / giấy tờ", hd.get("ben_a_so_giay_to") or "—")
    hang("Địa chỉ", hd.get("ben_a_dia_chi") or "—")
    hang("Điện thoại", hd.get("ben_a_dien_thoai") or "—")
    pdf.ln(2)
    dong("BÊN THUÊ (BÊN B)", 11, True)
    hang("Họ và tên", hd.get("ben_b_ho_ten") or "—")
    hang("Ngày sinh", _ngay(hd.get("ben_b_ngay_sinh")))
    hang("Số giấy tờ định danh", hd.get("ben_b_so_giay_to") or "—")
    hang("Ngày cấp / nơi cấp", f"{_ngay(hd.get('ben_b_ngay_cap'))} – {hd.get('ben_b_noi_cap') or '—'}")
    hang("Địa chỉ thường trú", hd.get("ben_b_dia_chi") or "—")
    hang("Điện thoại / email", f"{hd.get('ben_b_dien_thoai') or '—'} / {hd.get('ben_b_email') or '—'}")
    pdf.ln(2)

    dong("ĐIỀU KHOẢN THUÊ", 11, True)
    hang("Phòng", f"{hd['ma_can_ho']} – {hd.get('loai') or ''}")
    hang("Địa chỉ", hd.get("dia_chi_can_ho") or "—")
    hang("Diện tích", f"{hd['dien_tich']:g} m²")
    hang("Giá thuê", f"{_vnd(hd['gia_thue'])} / tháng")
    if hd.get("so_thang_coc"):
        hang("Tiền cọc", f"{hd['so_thang_coc']} tháng × {_vnd(hd['gia_thue'])} = {_vnd(hd['tien_coc'])}")
    else:
        hang("Tiền cọc", _vnd(hd["tien_coc"]))
    hang("Thời hạn", f"{_ngay(hd['ngay_bat_dau'])} – {_ngay(hd['ngay_ket_thuc'])}")
    hang("Số người ở", hd.get("so_nguoi_o") or "—")
    hang("Hạn thanh toán", f"Theo hóa đơn hằng tháng (ngày {hd['han_thanh_toan']} hằng tháng)")
    pdf.ln(2)

    phien_ban = hd.get("dieu_khoan_phien_ban") or PHIEN_BAN_DIEU_KHOAN
    dong(f"CÁC ĐIỀU KHOẢN (phiên bản {phien_ban})", 11, True)
    for i, (ten, noi_dung) in enumerate(dieu_khoan(phien_ban), 1):
        dong(f"Điều {i}. {ten}", 10, True)
        dong(noi_dung, 10)
    pdf.ln(2)
    dong(f"Bên B đã đọc và đồng ý các điều khoản phiên bản {phien_ban} trên hệ thống lúc {_gio(hd['thoi_diem_dong_y'])}. "
         "Hai bên ký bản in để hợp đồng có hiệu lực.", 9)
    pdf.ln(8)
    y = pdf.get_y()
    pdf.set_font("DejaVu", "B", 10)
    pdf.set_xy(18, y)
    pdf.cell(w / 2, 6, "ĐẠI DIỆN BÊN A", align="C")
    pdf.cell(w / 2, 6, "BÊN B", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("DejaVu", "", 9)
    pdf.cell(w / 2, 5, "(ký, ghi rõ họ tên)", align="C")
    pdf.cell(w / 2, 5, "(ký, ghi rõ họ tên)", align="C", new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())


def thu_muc_pdf(instance_path: str) -> Path:
    p = Path(instance_path) / "hop_dong_pdf"
    p.mkdir(parents=True, exist_ok=True)
    return p


def ghi_pdf(hd: dict, instance_path: str) -> tuple[str, str]:
    """Tạo và lưu PDF; trả về (tên tệp, sha256)."""
    du_lieu = tao_pdf_bytes(hd)
    ten = hd.get("ten_pdf") or f"HopDong_{hd['ma_hop_dong']}_{hd['ma_can_ho']}.pdf"
    (thu_muc_pdf(instance_path) / ten).write_bytes(du_lieu)
    return ten, hashlib.sha256(du_lieu).hexdigest()


def doc_pdf(hd: dict, instance_path: str) -> bytes:
    """Trả về đúng bản đã lập. Nếu tệp bị mất, tạo lại từ dữ liệu đã khóa và kiểm tra khớp SHA-256 đã lưu."""
    tep = thu_muc_pdf(instance_path) / hd["ten_pdf"]
    if tep.exists():
        du_lieu = tep.read_bytes()
        if not hd.get("sha256_pdf") or hashlib.sha256(du_lieu).hexdigest() == hd["sha256_pdf"]:
            return du_lieu
    du_lieu = tao_pdf_bytes(hd)
    if hd.get("sha256_pdf") and hashlib.sha256(du_lieu).hexdigest() != hd["sha256_pdf"]:
        raise RuntimeError("Không tái tạo được đúng bản PDF đã lập (khác SHA-256)")
    tep.write_bytes(du_lieu)
    return du_lieu
