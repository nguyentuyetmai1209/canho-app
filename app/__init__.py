"""Ứng dụng web quản lý cho thuê căn hộ dịch vụ – bản chạy thử (Flask + SQLite)."""
import os
import secrets
import hmac
from datetime import timedelta
import sqlite3
from pathlib import Path

from flask import Flask, render_template, request, session, abort

from . import db
from .services import KhongCoQuyen
from .services.finance import PHUONG_THUC, TRANG_THAI_HD
from .services.repair import BEN_CHIU, NGUON, TRANG_THAI, UU_TIEN


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
        DATABASE=str(Path(app.instance_path) / "canho.sqlite3"),
        UPLOAD_FOLDER=str(Path(app.instance_path) / "uploads"),
        MAX_CONTENT_LENGTH=26 * 1024 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE") == "1",
        PERMANENT_SESSION_LIFETIME=timedelta(minutes=30),
        SESSION_REFRESH_EACH_REQUEST=False,
    )
    if test_config:
        app.config.update(test_config)
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)

    def csrf_token():
        if not session.get("csrf_token"):
            session["csrf_token"] = secrets.token_urlsafe(32)
        return session["csrf_token"]

    app.jinja_env.globals["csrf_token"] = csrf_token

    @app.before_request
    def kiem_tra_csrf():
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            expected = session.get("csrf_token")
            provided = request.form.get("csrf_token", "") or request.headers.get("X-CSRF-Token", "")
            if not expected or not hmac.compare_digest(expected.encode(), provided.encode()):
                abort(400, description="CSRF token không hợp lệ")

    @app.errorhandler(400)
    def loi_400(e):
        return render_template("loi.html", thong_diep=e.description), 400

    @app.after_request
    def bao_ve_cache(response):
        if request.endpoint and request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        return response

    app.teardown_appcontext(db.close_db)

    @app.cli.command("init-db")
    def init_db_command():
        """Tạo lại cơ sở dữ liệu với dữ liệu mẫu (kèm các lần thanh toán minh họa)."""
        conn = sqlite3.connect(app.config["DATABASE"], isolation_level=None)
        db.init_db(conn, with_demo_payments=True)
        conn.close()
        print("Đã khởi tạo cơ sở dữ liệu:", app.config["DATABASE"])

    @app.template_filter("vnd")
    def vnd(so):
        return f"{int(so or 0):,}".replace(",", ".") + " đ"

    @app.context_processor
    def nhan():
        return {"TRANG_THAI": TRANG_THAI, "NGUON": NGUON, "UU_TIEN": UU_TIEN, "BEN_CHIU": BEN_CHIU,
                "PHUONG_THUC": PHUONG_THUC, "TRANG_THAI_HD": TRANG_THAI_HD}

    @app.errorhandler(KhongCoQuyen)
    def khong_co_quyen(e):
        return render_template("loi.html", thong_diep=str(e)), 403

    from .routes import auth, finance, repair
    app.register_blueprint(auth.bp)
    app.register_blueprint(finance.bp)
    app.register_blueprint(repair.bp)
    return app
