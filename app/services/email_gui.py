"""Gửi thông báo qua email (SMTP).

Cấu hình đặt trong instance/config.py hoặc biến môi trường CANHO_MAIL_* (không đặt trong mã nguồn):

    MAIL_SERVER   = "smtp.gmail.com"
    MAIL_PORT     = 587                 # 587 = STARTTLS, 465 = SSL
    MAIL_USERNAME = "dia-chi-gui@gmail.com"
    MAIL_PASSWORD = "mật khẩu ứng dụng"
    MAIL_SENDER   = "dia-chi-gui@gmail.com"   # tùy chọn, mặc định = MAIL_USERNAME

Thiếu MAIL_SERVER hoặc địa chỉ gửi → không gửi; thông báo vẫn lưu trong ứng dụng ("chưa gửi email").

Luồng gửi: thong_bao.tao() chỉ ghi CSDL và xếp mã thông báo vào hàng chờ của request. Sau khi request xử lý xong
(giao dịch đã COMMIT), app gọi gui_hang_cho(): đọc lại từng thông báo – thông báo của giao dịch bị hủy không còn
trong CSDL nên không bị gửi – rồi gửi và ghi kết quả thật (DaGuiEmail / GuiEmailLoi + lý do).
"""
import html
import re
import smtplib
import sqlite3
import ssl
from email import policy as _policy
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid

from ..db import now

# Mọi dòng của thư ≤ 76 ký tự (RFC 2045). Python mặc định gói dòng quoted-printable tới 78 ký tự → Gmail gói lại SAU khi
# ký DKIM, chữ ký hỏng và Gmail người nhận chặn (550 5.7.30). Nên: thân thư mã hóa base64 (luôn gói 76 ký tự).
# Header theo RFC 5322 được dài tới 998 ký tự và DKIM “relaxed” bỏ qua việc gấp dòng header nên không gấp.
CHINH_SACH_THAN = _policy.default.clone(max_line_length=76)    # khi mã hóa thân thư: base64 gói đúng 76
CHINH_SACH_GUI = _policy.default.clone(max_line_length=998)    # khi xuất thư: không gấp header (Python gấp tiêu đề tiếng Việt làm mất dấu cách)
DONG_TOI_DA = 76
TEN_GUI = "CNPM-PSE.G202"   # chỉ ASCII, ngắn: dòng From không bị gấp → Gmail không sửa lại header sau khi ký DKIM
# Tên miền dành riêng cho tài liệu/kiểm thử (RFC 2606, RFC 6761) – dữ liệu demo dùng các tên miền này, không gửi thật.
TEN_MIEN_DANH_RIENG = re.compile(r"(^|\.)(example\.(com|net|org)|test|invalid|localhost|example)$", re.I)
EMAIL_HOP_LE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def cau_hinh(config) -> dict | None:
    may_chu = (config.get("MAIL_SERVER") or "").strip()
    nguoi_gui = (config.get("MAIL_SENDER") or config.get("MAIL_USERNAME") or "").strip()
    if not may_chu or not nguoi_gui:
        return None
    if (config.get("MAIL_USERNAME") or "").strip() and not (config.get("MAIL_PASSWORD") or "").strip():
        return None                      # có tên đăng nhập SMTP nhưng chưa có mật khẩu → chưa dùng được, không gửi thử
    return {"may_chu": may_chu, "cong": int(config.get("MAIL_PORT") or 587), "ten_dn": config.get("MAIL_USERNAME") or "",
            "mat_khau": (config.get("MAIL_PASSWORD") or "").replace(" ", ""), "nguoi_gui": nguoi_gui}


def _ngu_canh_ssl() -> ssl.SSLContext:
    """Kiểm tra chứng chỉ máy chủ thư. Python cài từ python.org trên macOS không kèm kho chứng chỉ gốc,
    nên dùng bộ CA của certifi khi có; vẫn luôn xác minh chứng chỉ (không tắt kiểm tra)."""
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def gui_duoc(dia_chi: str | None) -> bool:
    """Địa chỉ có dạng email và không thuộc tên miền dành riêng cho dữ liệu demo."""
    dia_chi = (dia_chi or "").strip()
    return bool(EMAIL_HOP_LE.match(dia_chi)) and not TEN_MIEN_DANH_RIENG.search(dia_chi.rsplit("@", 1)[1])


def tao_thu(cfg: dict, den: str, tieu_de: str, noi_dung: str, lien_ket: str | None) -> EmailMessage:
    thu = EmailMessage(policy=CHINH_SACH_THAN)
    thu["From"] = formataddr((TEN_GUI, cfg["nguoi_gui"]))
    thu["To"] = den
    thu["Subject"] = tieu_de
    # Date và Message-ID phải có sẵn trước khi gửi: nếu thiếu, máy chủ Gmail tự thêm SAU khi đã ký DKIM
    # → chữ ký không còn khớp và Gmail người nhận chặn thư (550 5.7.30 DKIM authentication didn't pass).
    thu["Date"] = formatdate(localtime=True)
    thu["Message-ID"] = make_msgid(idstring="canho")
    van_ban = noi_dung + (f"\n\nXem chi tiết: {lien_ket}" if lien_ket and lien_ket not in noi_dung else "")
    van_ban += "\n\n--\nThư gửi tự động từ hệ thống CNPM-PSE.G202. Vui lòng không trả lời thư này."
    thu.set_content(van_ban, cte="base64")
    co_link = re.sub(r"(https?://[^\s<]+)", r'<a href="\1">\1</a>', html.escape(van_ban, quote=False))
    thu.add_alternative(f'<div style="font-family:Arial,sans-serif;font-size:15px;line-height:1.5">'
                        f'{co_link.replace(chr(10), "<br>")}</div>', subtype="html", cte="base64")
    thu.policy = CHINH_SACH_GUI                                  # thân đã mã hóa xong; chỉ còn ảnh hưởng cách xuất header
    return thu


def gui(cfg: dict, thu: EmailMessage) -> None:
    ngu_canh = _ngu_canh_ssl()
    if cfg["cong"] == 465:
        with smtplib.SMTP_SSL(cfg["may_chu"], cfg["cong"], timeout=15, context=ngu_canh) as s:
            if cfg["ten_dn"]:
                s.login(cfg["ten_dn"], cfg["mat_khau"])
            s.send_message(thu)
    else:
        with smtplib.SMTP(cfg["may_chu"], cfg["cong"], timeout=15) as s:
            s.starttls(context=ngu_canh)
            if cfg["ten_dn"]:
                s.login(cfg["ten_dn"], cfg["mat_khau"])
            s.send_message(thu)


def gui_thong_bao(conn: sqlite3.Connection, cfg: dict, tb_id: int, goc_url: str = "", bo_sung: str = "") -> str | None:
    """Gửi một thông báo; ghi kết quả vào CSDL. Trả về trạng thái mới, hoặc None nếu không gửi (không có email hợp lệ).
    bo_sung: phần chỉ có trong email, không lưu CSDL (vd. mật khẩu tạm của tài khoản khách thuê)."""
    tb = conn.execute("SELECT * FROM thong_bao WHERE id=?", (tb_id,)).fetchone()
    if tb is None or not gui_duoc(tb["dia_chi_nhan"]):
        return None
    lien_ket = tb["lien_ket"]
    if lien_ket and lien_ket.startswith("/") and goc_url:
        lien_ket = goc_url.rstrip("/") + lien_ket
    try:
        gui(cfg, tao_thu(cfg, tb["dia_chi_nhan"].strip(), tb["tieu_de"], tb["noi_dung"] + (f"\n\n{bo_sung}" if bo_sung else ""), lien_ket))
        trang_thai, loi = "DaGuiEmail", None
    except (smtplib.SMTPException, OSError) as e:
        trang_thai = "GuiEmailLoi"
        loi = (f"{type(e).__name__}: {e}")[:300]
    conn.execute("UPDATE thong_bao SET kenh='Email', trang_thai_gui=?, thoi_diem_gui=?, loi_gui=? WHERE id=?",
                 (trang_thai, now(), loi, tb_id))
    return trang_thai


def gui_hang_cho(conn: sqlite3.Connection, config, ds_id: list, goc_url: str = "", bo_sung: dict | None = None) -> dict:
    """Gửi các thông báo đã xếp hàng trong request. Không bao giờ ném lỗi ra ngoài (không làm hỏng thao tác chính)."""
    cfg = cau_hinh(config)
    ket_qua = {}
    if not cfg:
        return ket_qua
    for tb_id in dict.fromkeys(ds_id):
        try:
            ket_qua[tb_id] = gui_thong_bao(conn, cfg, tb_id, goc_url, (bo_sung or {}).get(tb_id, ""))
        except sqlite3.Error:
            continue
    return ket_qua
