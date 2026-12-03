"""Đăng nhập, đăng xuất, trang chủ theo vai trò (UC-TK-01, UC-TK-02, FR-TK-01, FR-TK-02)."""
import functools
from urllib.parse import urlsplit, unquote

from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from ..db import get_db
from ..services import finance, repair
from ..services.phan_quyen import la_quan_ly, la_khach

bp = Blueprint("auth", __name__)


@bp.before_app_request
def nap_tai_khoan():
    tk_id = session.get("tk_id")
    g.tk = get_db().execute("SELECT * FROM tai_khoan WHERE id=? AND trang_thai=1", (tk_id,)).fetchone() if tk_id else None


def can_dang_nhap(view):
    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        if not (la_quan_ly(g.tk) or la_khach(g.tk)):
            session.clear() if g.tk is not None else None
            return redirect(url_for("auth.dang_nhap", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def dich_an_toan(dich):
    decoded = unquote(dich)
    if not decoded.startswith("/") or decoded.startswith("//") or "\\" in decoded:
        return False
    if any(ord(c) < 32 or ord(c) == 127 for c in decoded):
        return False
    try:
        p = urlsplit(decoded)
        return not p.scheme and not p.netloc
    except ValueError:
        return False


@bp.route("/dang-nhap", methods=("GET", "POST"))
def dang_nhap():
    if request.method == "POST":
        ten = request.form.get("ten_dang_nhap", "").strip()
        mk = request.form.get("mat_khau", "")
        tk = get_db().execute("SELECT * FROM tai_khoan WHERE ten_dang_nhap=?", (ten,)).fetchone()
        if not ten or not mk:
            flash("Vui lòng nhập tên đăng nhập và mật khẩu", "loi")
        elif tk is None or not check_password_hash(tk["mat_khau_ma_hoa"], mk):
            flash("Tên đăng nhập hoặc mật khẩu không đúng", "loi")
        elif not tk["trang_thai"]:
            flash("Tài khoản đã bị khóa", "loi")
        else:
            session.clear()
            session["tk_id"] = tk["id"]
            session.permanent = True
            dich = request.args.get("next", "")
            return redirect(dich if dich_an_toan(dich) else url_for("auth.trang_chu"))
    return render_template("dang_nhap.html")


@bp.route("/dang-xuat", methods=("POST",))
@can_dang_nhap
def dang_xuat():
    session.clear()
    return redirect(url_for("auth.dang_nhap"))


@bp.route("/")
@can_dang_nhap
def trang_chu():
    conn = get_db()
    hoa_don = finance.danh_sach_hoa_don(conn, g.tk)
    yeu_cau = repair.danh_sach(conn, g.tk)

    dem = {}
    for y in yeu_cau:
        dem[y["trang_thai"]] = dem.get(y["trang_thai"], 0) + 1

    ten = g.tk["ten_dang_nhap"]

    if la_quan_ly(g.tk):
        co_hop_dong = conn.execute(
            """
            SELECT 1
            FROM hop_dong h
            JOIN can_ho c ON h.can_ho_id = c.id
            WHERE c.toa_nha = ?
              AND h.trang_thai = 'HieuLuc'
            LIMIT 1
            """,
            (g.tk["pham_vi"],)
        ).fetchone() is not None
    else:
        ten = conn.execute(
            "SELECT ho_ten FROM khach_thue WHERE id=?",
            (g.tk["khach_thue_id"],)
        ).fetchone()[0]

        co_hop_dong = conn.execute(
            """
            SELECT 1
            FROM hop_dong
            WHERE khach_thue_id = ?
              AND trang_thai = 'HieuLuc'
            LIMIT 1
            """,
            (g.tk["khach_thue_id"],)
        ).fetchone() is not None

    return render_template(
        "trang_chu.html",
        ten=ten,
        hoa_don=hoa_don,
        dem=dem,
        cong_no=sum(h["cong_no"] for h in hoa_don),
        so_yc=len(yeu_cau),
        co_hop_dong=co_hop_dong
    )