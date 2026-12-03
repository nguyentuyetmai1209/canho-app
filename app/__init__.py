"""Ứng dụng web quản lý cho thuê căn hộ dịch vụ – bản chạy thử (Flask + SQLite)."""
import base64
import os
import hmac
import secrets
from datetime import date, timedelta
import sqlite3
from pathlib import Path

from flask import Flask, render_template, request, session, abort, flash, g, url_for
from markupsafe import Markup

from . import db
from .services import KhongCoQuyen
from .services.cho_thue import LOAI_PHI, TRANG_THAI_CAN, TRANG_THAI_HOP_DONG, TRANG_THAI_YC
from .services.finance import PHUONG_THUC, TEN_PHUONG_THUC, TRANG_THAI_CK, TRANG_THAI_HD
from .services.repair import BEN_CHIU, NGUON, TRANG_THAI, UU_TIEN
from .services.thong_bao import LOAI as LOAI_TB, TRANG_THAI_GUI
from .services.ho_so_thue import TRANG_THAI_COC, TRANG_THAI_DAT_COC, TRANG_THAI_HO_SO
from .services import chinh_sach
from .services.thanh_toan_qr import NGUON_XAC_NHAN
from .services import email_gui, nhat_ky
from . import lien_ket as duong_dan_ngoai
from .services.phan_quyen import CHUC_VU, chuc_vu

TRANG_THAI_HIEN_THI = {"Nhap": "Nháp", "ChuaThanhToan": "Chưa thanh toán", "MotPhan": "Thanh toán một phần",
                       "DaThanhToan": "Đã thanh toán", "QuaHan": "Quá hạn"}


TONE = {
    "DongYThue": "tot", "KhongThue": "tt", "QuaHan": "xau", "DaDien": "cho", "ChoDien": "cho", "DaDongY": "tin",
    "DaXacNhanKy": "tot", "DaThu": "tot", "ChuaThu": "cho",
    "Trong": "tot", "DangGiu": "cho", "DangThue": "tin", "DangSuaChua": "tt",
    "ChoXacNhan": "cho", "DaHenLich": "tin", "DaXem": "cho", "ChoCoc": "cho", "DaChot": "cho", "ChoKy": "cho", "DaKy": "tot", "DaHuy": "xau",
    "Nhap": "cho", "HieuLuc": "tot", "DaKetThuc": "tt",
    "ChuaThanhToan": "xau", "MotPhan": "cho", "DaThanhToan": "tot", "DaXacNhan": "tot", "TuChoi": "xau",
    "ChoTiepNhan": "cho", "DaTiepNhan": "tin", "DangXuLy": "tin", "HoanThanh": "tot", "Gap": "xau", "Thuong": "tt",
}


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
        DATABASE=os.environ.get("CANHO_DATABASE", str(Path(app.instance_path) / "canho.sqlite3")),
        UPLOAD_FOLDER=str(Path(app.instance_path) / "uploads"),
        MAX_CONTENT_LENGTH=26 * 1024 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        # Thông tin nhận chuyển khoản hiển thị cho khách thuê – dữ liệu giả lập, thay bằng tài khoản thật khi triển khai
        NGAN_HANG={"ngan_hang": "Ngân hàng mẫu (giả lập)", "so_tai_khoan": "0000 1111 2222", "chu_tai_khoan": "CONG TY CAN HO MINH AN"},
        SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE") == "1",
        PERMANENT_SESSION_LIFETIME=timedelta(minutes=30),
        DANG_NHAP_TOI_DA=5, DANG_NHAP_TOI_DA_IP=20, DANG_NHAP_KHOA_PHUT=15,   # BUG-03: giới hạn đăng nhập sai
        SESSION_REFRESH_EACH_REQUEST=False,
    )
    # Tài khoản nhận chuyển khoản (VietQR): biến môi trường CANHO_BANK_* hoặc instance/config.py. Thiếu → chế độ QR demo.
    # Máy chủ gửi email (SMTP): biến môi trường CANHO_MAIL_* hoặc instance/config.py. Thiếu → chỉ lưu thông báo trong ứng dụng.
    for k in ("BANK_BIN", "BANK_NAME", "BANK_ACCOUNT", "BANK_ACCOUNT_NAME",
              "MAIL_SERVER", "MAIL_PORT", "MAIL_USERNAME", "MAIL_PASSWORD", "MAIL_SENDER", "URL_CONG_KHAI", "NGAN_HANG_WEBHOOK_KEY"):
        app.config[k] = os.environ.get("CANHO_" + k)
    if test_config:
        app.config.update(test_config)
    else:
        app.config.from_pyfile("config.py", silent=True)
    if app.config.get("URL_CONG_KHAI"):
        # Chạy sau đường hầm/proxy (ngrok, Render…): lấy đúng https, tên miền và IP khách từ header X-Forwarded-*
        from werkzeug.middleware.proxy_fix import ProxyFix
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)

    def csrf_token():
        if not session.get("csrf_token"):
            session["csrf_token"] = secrets.token_urlsafe(32)
        return session["csrf_token"]

    app.jinja_env.globals["csrf_token"] = csrf_token

    # ngrok miễn phí trả trang cảnh báo thay cho CSS/ảnh khi trình duyệt (nhất là trình duyệt trong Gmail)
    # chưa có cookie "Visit Site" → khi chạy công khai, nhúng thẳng CSS và ảnh tĩnh vào trang để luôn hiển thị đúng.
    nhung_tai_nguyen = bool(app.config.get("URL_CONG_KHAI")) or bool(app.config.get("NHUNG_TAI_NGUYEN"))
    bo_nho_tinh: dict = {}

    def _doc_tinh(ten: str) -> tuple[bytes, str] | None:
        duong = (Path(app.static_folder) / ten).resolve()
        if Path(app.static_folder).resolve() not in duong.parents or not duong.is_file():
            return None
        moc = duong.stat().st_mtime
        cu = bo_nho_tinh.get(ten)
        if cu and cu[0] == moc:
            return cu[1], cu[2]
        loai = {".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                ".webp": "image/webp", ".css": "text/css"}.get(duong.suffix.lower(), "application/octet-stream")
        du_lieu = duong.read_bytes()
        bo_nho_tinh[ten] = (moc, du_lieu, loai)
        return du_lieu, loai

    def css_trang() -> Markup:
        if nhung_tai_nguyen and (kq := _doc_tinh("style.css")):
            return Markup("<style>") + Markup(kq[0].decode("utf-8")) + Markup("</style>")
        return Markup('<link rel="stylesheet" href="%s">') % url_for("static", filename="style.css")

    def anh_tinh(ten: str) -> str:
        if nhung_tai_nguyen and (kq := _doc_tinh(ten)):
            return f"data:{kq[1]};base64,{base64.b64encode(kq[0]).decode('ascii')}"
        return url_for("static", filename=ten)

    app.jinja_env.globals["css_trang"] = css_trang
    app.jinja_env.globals["anh_tinh"] = anh_tinh

    @app.before_request
    def kiem_tra_csrf():
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            if request.endpoint == "ngan_hang.nhan_giao_dich":
                return                     # máy chủ ngân hàng gọi vào – xác thực bằng khóa API, không dùng phiên/CSRF
            expected = session.get("csrf_token")
            provided = request.form.get("csrf_token", "") or request.headers.get("X-CSRF-Token", "")
            if not expected or not hmac.compare_digest(expected.encode(), provided.encode()):
                abort(400, description="CSRF token không hợp lệ")

    @app.errorhandler(400)
    def loi_400(e):
        return render_template("loi.html", thong_diep=e.description), 400

    @app.errorhandler(403)
    def loi_403(e):
        return render_template("loi.html", thong_diep=e.description), 403

    @app.errorhandler(410)
    def loi_410(e):
        return render_template("loi.html", thong_diep=e.description), 410

    @app.errorhandler(429)
    def loi_429(e):
        return render_template("loi.html", thong_diep=e.description), 429

    @app.errorhandler(404)
    def loi_404(e):
        return render_template("loi.html", thong_diep="Không tìm thấy trang hoặc dữ liệu được yêu cầu"), 404

    @app.after_request
    def bao_ve_cache(response):
        if request.endpoint and request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        return response

    app.teardown_appcontext(db.close_db)

    import click

    @app.cli.command("nhac-han")
    def nhac_han_cmd():
        """Nhắc hợp đồng sắp hết hạn (60/30/7 ngày) và hóa đơn sắp đến hạn/quá hạn – nên đặt lịch chạy hằng ngày."""
        from .services import nhac_han
        conn = db.get_db()
        from .services import canh_bao
        ds = nhac_han.nhac_het_han(conn)
        for ma, moc, con, _ in ds:
            print(f"{ma}: nhắc mốc {moc} ngày (còn {con} ngày)")
        hd = canh_bao.nhac_hoa_don(conn)
        for ma, moc, _ in hd:
            print(f"{ma}: nhắc hóa đơn {'quá hạn' if moc == 'qua_han' else 'sắp đến hạn'}")
        gui = email_gui.gui_hang_cho(conn, app.config, [d[3] for d in ds] + [d[2] for d in hd], os.environ.get("CANHO_URL_GOC", ""))
        print(f"Đã tạo {len(ds)} nhắc hết hạn hợp đồng, {len(hd)} nhắc hóa đơn; "
              f"gửi email thành công {sum(v == 'DaGuiEmail' for v in gui.values())}.")

    @app.cli.command("init-db")
    @click.option("--bo-cu", is_flag=True, help="Dùng bộ dữ liệu mẫu cũ (CH-101…, kt01…) thay cho bộ CNPM-PSE.G202.")
    @click.option("--excel", type=click.Path(exists=True, dir_okay=False), help="Đường dẫn tệp Bo_du_lieu_quan_ly_can_ho.xlsx khác.")
    def init_db_command(bo_cu, excel):
        """XÓA và tạo lại cơ sở dữ liệu với bộ dữ liệu demo."""
        conn = sqlite3.connect(app.config["DATABASE"], isolation_level=None)
        db.init_db(conn, with_demo_payments=True, bo_du_lieu="cu" if bo_cu else "pse", tep_excel=excel)
        if not bo_cu:
            n = conn.execute("SELECT toa_nha, COUNT(*) FROM can_ho GROUP BY toa_nha ORDER BY toa_nha").fetchall()
            print("Số phòng theo tòa:", ", ".join(f"{t}={c}" for t, c in n), "– tổng", sum(c for _, c in n))
        conn.close()
        print("Đã khởi tạo cơ sở dữ liệu:", app.config["DATABASE"])

    @app.cli.command("seed-demo")
    @click.option("--excel", type=click.Path(exists=True, dir_okay=False), help="Đường dẫn tệp Excel nguồn.")
    def seed_demo_command(excel):
        """Nạp/cập nhật bộ dữ liệu CNPM-PSE.G202 vào CSDL hiện có (chạy lại không sinh trùng)."""
        from .migrate import migrate
        from .seed_pse import seed_pse
        conn = sqlite3.connect(app.config["DATABASE"], isolation_level=None)
        conn.row_factory = sqlite3.Row
        migrate(conn)
        them = seed_pse(conn, excel)
        db.seed_demo_pse(conn)
        conn.close()
        print("Bản ghi mới thêm:", ", ".join(f"{k}={v}" for k, v in them.items()))

    @app.cli.command("migrate")
    def migrate_command():
        """Nâng cấp CSDL hiện có lên phiên bản mới nhất, giữ nguyên dữ liệu."""
        from .migrate import migrate, phien_ban
        conn = sqlite3.connect(app.config["DATABASE"], isolation_level=None)
        conn.row_factory = sqlite3.Row
        da = migrate(conn)
        print("Đã áp dụng migration:", da or "không có (CSDL đã ở phiên bản mới nhất)", "– phiên bản hiện tại:", phien_ban(conn))
        conn.close()

    @app.template_filter("lien_ket")
    def lien_ket(van_ban):
        """Escape văn bản rồi biến các URL http(s) thành thẻ <a> bấm được (dùng cho nội dung thông báo)."""
        import re
        from markupsafe import Markup, escape
        an_toan = str(escape(van_ban or ""))
        return Markup(re.sub(r"(https?://[^\s<]+)", r'<a href="\1" target="_blank" rel="noopener">\1</a>', an_toan))

    @app.template_filter("vnd")
    def vnd(so):
        return f"{int(so or 0):,}".replace(",", ".") + " đ"

    @app.template_filter("so")
    def so(gia_tri):
        """Chỉ số công tơ: 1234.0 → 1234, 12.5 → 12,5."""
        if gia_tri is None or gia_tri == "":
            return ""
        return f"{float(gia_tri):g}".replace(".", ",")

    @app.template_filter("ngay")
    def ngay(gia_tri, gio=True):
        """yyyy-mm-dd[Thh:mm] → dd/mm/yyyy [hh:mm]."""
        if not gia_tri:
            return ""
        s = str(gia_tri).replace(" ", "T")
        d = s[:10].split("-")
        if len(d) != 3:
            return s
        kq = f"{d[2]}/{d[1]}/{d[0]}"
        return kq + (" " + s[11:16] if gio and len(s) >= 16 else "")

    @app.context_processor
    def nhan():
        return {"TRANG_THAI": TRANG_THAI, "NGUON": NGUON, "UU_TIEN": UU_TIEN, "BEN_CHIU": BEN_CHIU,
                "PHUONG_THUC": PHUONG_THUC, "TEN_PHUONG_THUC": TEN_PHUONG_THUC, "TRANG_THAI_HD": TRANG_THAI_HD, "TRANG_THAI_CK": TRANG_THAI_CK,
                "TRANG_THAI_CAN": TRANG_THAI_CAN, "TRANG_THAI_YC": TRANG_THAI_YC, "TRANG_THAI_HOP_DONG": TRANG_THAI_HOP_DONG,
                "LOAI_PHI": LOAI_PHI, "TONE": TONE, "TRANG_THAI_GUI": TRANG_THAI_GUI, "LOAI_TB": LOAI_TB,
                "TRANG_THAI_HO_SO": TRANG_THAI_HO_SO, "TRANG_THAI_COC": TRANG_THAI_COC, "TRANG_THAI_DAT_COC": TRANG_THAI_DAT_COC,
                "chinh_sach": chinh_sach, "NGUON_XAC_NHAN": NGUON_XAC_NHAN,
                "TRANG_THAI_HIEN_THI": TRANG_THAI_HIEN_THI, "ngay_hom_nay": date.today().isoformat(), "NGAN_HANG": app.config["NGAN_HANG"],
                "CO_EMAIL": email_gui.cau_hinh(app.config) is not None,
                "CHUC_VU": CHUC_VU, "chuc_vu_tk": chuc_vu(g.get("tk"))}

    @app.after_request
    def tieu_de_bao_mat(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")     # mã tra cứu nằm trong đường dẫn, không gửi sang trang khác
        resp.headers.setdefault("X-Frame-Options", "DENY")
        return resp

    @app.after_request
    def ghi_nhat_ky(resp):
        """Nhật ký thao tác: mọi POST của người đã đăng nhập, kể cả bị từ chối (403) – phục vụ kiểm tra bảo mật."""
        tk = g.get("tk")
        if request.method == "POST" and tk is not None and request.endpoint not in ("auth.dang_nhap", None):
            try:
                nhat_ky.ghi_theo_request(db.get_db(), tk, request.endpoint, request.view_args, resp.status_code, request.remote_addr)
            except sqlite3.Error:
                pass                       # CSDL cũ chưa có bảng nhật ký – không làm hỏng thao tác chính
        return resp

    @app.after_request
    def gui_email_thong_bao(resp):
        """Gửi email cho các thông báo vừa tạo trong request – lúc này giao dịch đã COMMIT."""
        ds = g.pop("email_cho_gui", None)
        if ds and email_gui.cau_hinh(app.config):
            conn = db.get_db()
            for tb_id, tt in email_gui.gui_hang_cho(conn, app.config, ds, duong_dan_ngoai.goc_url(), g.pop("email_bo_sung", None)).items():
                if tt == "DaGuiEmail":
                    den = conn.execute("SELECT dia_chi_nhan FROM thong_bao WHERE id=?", (tb_id,)).fetchone()[0]
                    flash(f"Đã gửi email thông báo tới {den}.", "ok")
                elif tt == "GuiEmailLoi":
                    flash("Gửi email lỗi – thông báo vẫn lưu trong ứng dụng; có thể gửi lại ở mục “Thông báo đã tạo”.", "loi")
        return resp

    @app.errorhandler(KhongCoQuyen)
    def khong_co_quyen(e):
        return render_template("loi.html", thong_diep=str(e)), 403

    from .routes import auth, cong_khai, finance, khach, quan_ly, repair, dien_nuoc_hoa_don
    app.register_blueprint(auth.bp)
    app.register_blueprint(cong_khai.bp)
    app.register_blueprint(quan_ly.bp)
    app.register_blueprint(khach.bp)
    app.register_blueprint(finance.bp)
    app.register_blueprint(dien_nuoc_hoa_don.bp)
    app.register_blueprint(repair.bp)
    from .routes import quan_tri as quan_tri_routes
    app.register_blueprint(quan_tri_routes.bp)
    from .routes import ngan_hang
    app.register_blueprint(ngan_hang.bp)
    return app
