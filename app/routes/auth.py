"""Đăng nhập, đăng xuất, trang chủ theo vai trò (UC-TK-01, UC-TK-02, FR-TK-01, FR-TK-02)."""
import functools
from urllib.parse import urlsplit, unquote

from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from ..db import dat_nguoi_thao_tac, get_db
from ..services import LoiNghiepVu, bao_cao, cho_thue, finance, repair
from ..services.phan_quyen import la_khach, la_quan_ly

bp = Blueprint("auth", __name__)


@bp.before_app_request
def nap_tai_khoan():
    tk_id = session.get("tk_id")
    g.tk = get_db().execute("SELECT * FROM tai_khoan WHERE id=? AND trang_thai=1", (tk_id,)).fetchone() if tk_id else None
    if g.tk is not None:
        dat_nguoi_thao_tac(get_db(), g.tk["id"])
    # Mật khẩu tạm cấp khi ký hợp đồng: bắt buộc đổi trước khi dùng chức năng khác
    if g.tk is not None and g.tk["phai_doi_mat_khau"] and request.endpoint not in ("auth.doi_mat_khau", "auth.dang_xuat", "static"):
        return redirect(url_for("auth.doi_mat_khau"))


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


TAM_KHOA = "Tạm khóa do đăng nhập sai nhiều lần"


def thoi_gian_tam_khoa(conn, ten: str, ip: str | None, config) -> int:
    """BUG-03: số phút còn bị tạm khóa (0 = được thử). Đếm lần sai trong nhật ký đăng nhập trong cửa sổ
    DANG_NHAP_KHOA_PHUT phút: ≥ DANG_NHAP_TOI_DA lần cho cùng tên đăng nhập (kể từ lần đúng gần nhất),
    hoặc ≥ DANG_NHAP_TOI_DA_IP lần từ cùng địa chỉ IP. Lần bị chặn không tính thêm để khóa tự hết hạn."""
    from datetime import datetime, timedelta
    phut = int(config.get("DANG_NHAP_KHOA_PHUT", 15))
    bay_gio = datetime.now()
    moc = (bay_gio - timedelta(minutes=phut)).isoformat(timespec="seconds")
    dung_cuoi = conn.execute("""SELECT MAX(thoi_diem) FROM nhat_ky_thao_tac WHERE hanh_dong='Đăng nhập' AND ket_qua='ThanhCong'
                                AND ten_dang_nhap=?""", (ten,)).fetchone()[0] or ""
    con_lai = 0
    for dk, ts, toi_da in (("ten_dang_nhap=? AND thoi_diem>?", (ten, max(moc, dung_cuoi)), int(config.get("DANG_NHAP_TOI_DA", 5))),
                           ("dia_chi_ip=? AND thoi_diem>?", (ip or "", moc), int(config.get("DANG_NHAP_TOI_DA_IP", 20)))):
        sai = [r[0] for r in conn.execute(f"""SELECT thoi_diem FROM nhat_ky_thao_tac WHERE hanh_dong='Đăng nhập' AND ket_qua='TuChoi'
                                             AND COALESCE(chi_tiet,'')!=? AND {dk} ORDER BY thoi_diem DESC LIMIT ?""",
                                          (TAM_KHOA, *ts, toi_da))]
        if len(sai) >= toi_da:
            het = datetime.fromisoformat(sai[-1]) + timedelta(minutes=phut)
            con_lai = max(con_lai, int((het - bay_gio).total_seconds() // 60) + 1)
    return con_lai


def _ghi_dang_nhap(tk, ten, ket_qua, chi_tiet):
    from ..services import nhat_ky
    import sqlite3
    try:
        nhat_ky.ghi(get_db(), tk, "Đăng nhập", "Tài khoản", tk["id"] if tk else None, chi_tiet, ket_qua,
                    request.remote_addr, ten_dang_nhap=ten[:60])
    except sqlite3.Error:
        pass


@bp.route("/dang-nhap", methods=("GET", "POST"))
def dang_nhap():
    if request.method == "POST":
        ten = request.form.get("ten_dang_nhap", "").strip()
        mk = request.form.get("mat_khau", "")
        tk = get_db().execute("SELECT * FROM tai_khoan WHERE ten_dang_nhap=?", (ten,)).fetchone()
        from flask import current_app
        khoa_phut = thoi_gian_tam_khoa(get_db(), ten, request.remote_addr, current_app.config) if ten else 0
        if not ten or not mk:
            flash("Vui lòng nhập tên đăng nhập và mật khẩu", "loi")
        elif khoa_phut:
            _ghi_dang_nhap(tk, ten, "TuChoi", TAM_KHOA)
            flash(f"Đăng nhập sai quá nhiều lần. Vui lòng thử lại sau {khoa_phut} phút.", "loi")
            return render_template("dang_nhap.html"), 429
        elif tk is None or not check_password_hash(tk["mat_khau_ma_hoa"], mk):
            _ghi_dang_nhap(tk, ten, "TuChoi", "Sai tên đăng nhập hoặc mật khẩu")
            flash("Tên đăng nhập hoặc mật khẩu không đúng", "loi")
        elif not tk["trang_thai"]:
            _ghi_dang_nhap(tk, ten, "TuChoi", "Tài khoản đã bị khóa")
            flash("Tài khoản đã bị khóa", "loi")
        else:
            _ghi_dang_nhap(tk, ten, "ThanhCong", None)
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
def trang_chu():
    if g.tk is None:
        from .cong_khai import trang_can_trong
        return trang_can_trong()
    conn = get_db()
    if la_quan_ly(g.tk):
        from ..services import nhac_han
        from ..services.phan_quyen import sql_toa
        from ..services import canh_bao
        nhac_han.nhac_het_han(conn, dk_toa=sql_toa(g.tk))        # idempotent: chỉ tạo nhắc còn thiếu trong phạm vi
        canh_bao.nhac_hoa_don(conn, dk_toa=sql_toa(g.tk))        # nhắc khách hóa đơn sắp/quá hạn (không trùng)
        return render_template("ql_tong_quan.html", viec=bao_cao.viec_can_lam(conn, g.tk),
                               canh_bao=canh_bao.canh_bao(conn, g.tk), MUC_CB=canh_bao.MUC,
                               tq=bao_cao.tong_quan(conn, g.tk, request.args.get("thang", "")))
    kh = conn.execute("SELECT * FROM khach_thue WHERE id=?", (g.tk["khach_thue_id"],)).fetchone()
    hop_dong = cho_thue.danh_sach_hop_dong(conn, g.tk, "HieuLuc")
    hoa_don = finance.danh_sach_hoa_don(conn, g.tk)
    yeu_cau = repair.danh_sach(conn, g.tk)
    from ..services import thong_bao
    from datetime import date
    hom_nay = date.today()
    chua_tra = [h for h in hoa_don if h["cong_no"] > 0]
    tt_cuoi = conn.execute("""SELECT t.ngay_thanh_toan, t.so_tien, hd.ma_hoa_don FROM thanh_toan t JOIN hoa_don hd ON hd.id=t.hoa_don_id
                              JOIN hop_dong h ON h.id=hd.hop_dong_id WHERE h.khach_thue_id=?
                              ORDER BY t.ngay_thanh_toan DESC, t.id DESC LIMIT 1""", (kh["id"],)).fetchone()
    tong_quan = {
        "con_ngay": (date.fromisoformat(hop_dong[0]["ngay_ket_thuc"]) - hom_nay).days if hop_dong else None,
        "han_ke": min((h["han_thanh_toan"] for h in chua_tra), default=None),
        "qua_han_ngay": max(((hom_nay - date.fromisoformat(h["han_thanh_toan"])).days for h in chua_tra
                             if h["han_thanh_toan"] < hom_nay.isoformat()), default=0),
        "tt_cuoi": dict(tt_cuoi) if tt_cuoi else None,
    }
    return render_template("kh_trang_chu.html", kh=kh, hop_dong=hop_dong, hoa_don=hoa_don, tq=tong_quan,
                           ds_thong_bao=thong_bao.cua_khach(conn, kh["id"])[:5],
                           moi_nhat=hoa_don[0] if hoa_don else None, cong_no=sum(h["cong_no"] for h in hoa_don),
                           sc_mo=[y for y in yeu_cau if y["trang_thai"] not in repair.KET_THUC])


@bp.route("/doi-mat-khau", methods=("GET", "POST"))
@can_dang_nhap
def doi_mat_khau():
    loi = {}
    if request.method == "POST":
        f = request.form
        if not check_password_hash(g.tk["mat_khau_ma_hoa"], f.get("mat_khau_cu", "")):
            loi["mat_khau_cu"] = "Mật khẩu hiện tại không đúng"
        moi = f.get("mat_khau_moi", "")
        if len(moi) < 8 or moi.isdigit() or moi.isalpha():
            loi["mat_khau_moi"] = "Tối thiểu 8 ký tự, gồm cả chữ và số"
        elif moi == f.get("mat_khau_cu"):
            loi["mat_khau_moi"] = "Mật khẩu mới phải khác mật khẩu cũ"
        if f.get("nhap_lai") != moi:
            loi["nhap_lai"] = "Hai lần nhập không khớp"
        if not loi:
            get_db().execute("UPDATE tai_khoan SET mat_khau_ma_hoa=?, phai_doi_mat_khau=0 WHERE id=?",
                             (generate_password_hash(moi), g.tk["id"]))
            flash("Đã đổi mật khẩu", "ok")
            return redirect(url_for("auth.trang_chu"))
        flash("Vui lòng kiểm tra lại các trường được đánh dấu", "loi")
    return render_template("doi_mat_khau.html", loi=loi)
