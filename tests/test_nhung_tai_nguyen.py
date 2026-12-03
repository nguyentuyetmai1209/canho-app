"""Chạy công khai qua ngrok: CSS và ảnh tĩnh phải nằm sẵn trong trang (ngrok miễn phí chặn file tĩnh khi chưa có cookie)."""
import sqlite3

from app import create_app, db


def _tao(tmp_path, **them):
    cfg = {"TESTING": True, "DATABASE": str(tmp_path / "t.sqlite3"), "UPLOAD_FOLDER": str(tmp_path / "up"), "SECRET_KEY": "t"}
    cfg.update(them)
    app = create_app(cfg)
    conn = sqlite3.connect(app.config["DATABASE"], isolation_level=None)
    db.init_db(conn, with_demo_payments=False)
    conn.close()
    return app


def test_chay_noi_bo_dung_file_css(tmp_path):
    html = _tao(tmp_path).test_client().get("/can-ho").get_data(as_text=True)
    assert 'rel="stylesheet" href="/static/style.css"' in html and "<style>" not in html


def test_chay_cong_khai_nhung_css(tmp_path):
    app = _tao(tmp_path, URL_CONG_KHAI="https://vi-du.ngrok-free.dev")
    html = app.test_client().get("/can-ho").get_data(as_text=True)
    assert "<style>" in html and "/static/style.css" not in html
    with app.test_request_context():
        assert app.jinja_env.globals["anh_tinh"]("can_ho/mac_dinh.svg").startswith("data:image/svg+xml;base64,")
        assert app.jinja_env.globals["anh_tinh"]("../config.py") == "/static/../config.py"   # không đọc file ngoài thư mục static
