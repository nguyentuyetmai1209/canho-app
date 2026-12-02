"""Ứng dụng web quản lý cho thuê căn hộ dịch vụ – bản chạy thử (Flask + SQLite)."""
import os
import sqlite3
from pathlib import Path

from flask import Flask, render_template

from . import db
from .services import KhongCoQuyen
from .services.finance import PHUONG_THUC, TRANG_THAI_HD
from .services.rental import TRANG_THAI_CH, TRANG_THAI_HOP_DONG
from .services.repair import BEN_CHIU, NGUON, TRANG_THAI, UU_TIEN


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY", "chi-dung-cho-moi-truong-phat-trien"),
        DATABASE=str(Path(app.instance_path) / "canho.sqlite3"),
        UPLOAD_FOLDER=str(Path(app.instance_path) / "uploads"),
        MAX_CONTENT_LENGTH=26 * 1024 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
    )
    if test_config:
        app.config.update(test_config)
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)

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
                "PHUONG_THUC": PHUONG_THUC, "TRANG_THAI_HD": TRANG_THAI_HD,
                "TRANG_THAI_CH": TRANG_THAI_CH, "TRANG_THAI_HOP_DONG": TRANG_THAI_HOP_DONG}

    @app.errorhandler(KhongCoQuyen)
    def khong_co_quyen(e):
        return render_template("loi.html", thong_diep=str(e)), 403

    from .routes import auth, finance, rental, repair
    app.register_blueprint(auth.bp)
    app.register_blueprint(rental.bp)
    app.register_blueprint(finance.bp)
    app.register_blueprint(repair.bp)
    return app
