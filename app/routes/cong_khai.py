"""Trang công khai cho khách chưa thuê: xem căn trống, hẹn xem, tra cứu, điền Bên B, xem/in hợp đồng."""
import base64
from flask import Blueprint, Response, abort, current_app, flash, redirect, render_template, request, url_for

from .. import lien_ket
from ..db import get_db
from ..services import LoiNghiepVu, LoiNhapLieu, chinh_sach, cho_thue, ho_so_thue, thanh_toan_qr, thong_bao, tu_van
from ..services.hop_dong_pdf import PHIEN_BAN_DIEU_KHOAN, dieu_khoan, doc_pdf

bp = Blueprint("cong_khai", __name__)


def trang_can_trong():
    a = request.args
    conn = get_db()
    try:
        trang = int(a.get("trang", 1))
    except ValueError:
        trang = 1
    kq = cho_thue.tim_phong(conn, a.get("toa", ""), a.get("loai", ""), a.get("gia_tu"), a.get("gia_den"), trang)
    toa = conn.execute("SELECT * FROM toa_nha ORDER BY ma").fetchall()
    loai = conn.execute("SELECT * FROM loai_phong ORDER BY toa_nha, gia_thue").fetchall()
    loc = {k: v for k, v in a.items() if k in ("toa", "loai", "gia_tu", "gia_den") and v}
    return render_template("ck_can_trong.html", kq=kq, ds=kq["ds"], toa=toa, loai=loai, loc=loc,
                           trang_url=lambda p: url_for("cong_khai.can_trong", trang=p, **loc))


@bp.route("/can-ho")
def can_trong():
    return trang_can_trong()


@bp.route("/tu-van")
def tu_van_chon_phong():
    """Tư vấn chọn phòng theo ngân sách, diện tích, khu vực, nhu cầu + câu hỏi thường gặp (không cần đăng nhập)."""
    a, kq, loi, yc = request.args, None, "", {}
    try:
        yc = tu_van.doc_yeu_cau(a)
        if a.get("ngan_sach") or a.get("tim"):
            kq = tu_van.goi_y(get_db(), yc)
    except tu_van.LoiTuVan as e:
        loi = str(e)
    return render_template("ck_tu_van.html", kq=kq, loi=loi, yc=yc, a=a, KHU_VUC=tu_van.KHU_VUC, NHU_CAU=tu_van.NHU_CAU,
                           TANG=tu_van.TANG, FAQ=tu_van.FAQ)


@bp.route("/can-ho/<int:can_ho_id>/hen-xem", methods=("GET", "POST"))
def hen_xem(can_ho_id):
    conn = get_db()
    if conn.execute("SELECT 1 FROM can_ho WHERE id=?", (can_ho_id,)).fetchone() is None:
        abort(404)
    ch = ho_so_thue.thong_tin_phong(conn, can_ho_id)
    if ch["trang_thai"] != "Trong":
        flash("Căn hộ này vừa được giữ chỗ hoặc cho thuê. Mời bạn xem các căn khác.", "canh-bao")
        return redirect(url_for("cong_khai.can_trong"))
    loi, f = {}, request.form
    if request.method == "POST":
        try:
            ma = cho_thue.tao_yeu_cau_xem(conn, can_ho_id, f.get("ho_ten"), f.get("so_dien_thoai"), f.get("thoi_gian"), f.get("ghi_chu"),
                                          email=f.get("email", ""),
                                          duong_dan_tra_cuu=lambda m: lien_ket.ngoai("cong_khai.trang_thai", ma=m))
            flash("Đã gửi yêu cầu xem căn. Mã tra cứu bên dưới cũng đã được gửi vào email của bạn.", "ok")
            return redirect(url_for("cong_khai.trang_thai", ma=ma))
        except LoiNhapLieu as e:
            loi = e.loi
            flash(e.thong_diep, "loi")
        except LoiNghiepVu as e:
            flash(e.thong_diep, "loi")
            return redirect(url_for("cong_khai.can_trong"))
    return render_template("ck_hen_xem.html", ch=ch, loi=loi, f=f)


@bp.route("/tra-cuu")
def tra_cuu():
    ma = request.args.get("ma", "").strip()
    if ma:
        yc = cho_thue.tra_cuu(get_db(), ma)
        if yc:
            return redirect(url_for("cong_khai.trang_thai", ma=yc["ma_tra_cuu"]))
        flash("Không tìm thấy yêu cầu với mã này. Kiểm tra lại mã (12 ký tự, ví dụ ABCD-EFGH-JKLM).", "loi")
    return render_template("ck_tra_cuu.html", ma=ma)


def _lay(ma):
    yc = cho_thue.tra_cuu(get_db(), ma)
    if yc is None:
        flash("Mã tra cứu không đúng hoặc đã hết hiệu lực.", "loi")
    return yc


@bp.route("/tra-cuu/<ma>")
def trang_thai(ma):
    yc = _lay(ma)
    if yc is None:
        return render_template("ck_tra_cuu.html", ma=ma), 404
    conn = get_db()
    hs = conn.execute("SELECT * FROM ho_so_thue WHERE yeu_cau_thue_id=?", (yc["id"],)).fetchone()
    qr = None
    if yc["trang_thai"] == "ChoCoc" and yc["tien_coc_dat"]:
        nh = thanh_toan_qr.cau_hinh(current_app.config)
        payload = (f"QR DEMO - KHONG CHUYEN KHOAN | Coc {yc['tien_coc_dat']} VND | {yc['noi_dung_ck_coc']}" if nh["demo"]
                   else thanh_toan_qr.payload_vietqr(nh["bin"], nh["so_tai_khoan"], yc["tien_coc_dat"], yc["noi_dung_ck_coc"]))
        qr = {**nh, "anh": "data:image/svg+xml;base64," + base64.b64encode(thanh_toan_qr.svg_qr(payload).encode()).decode()}
    return render_template("ck_trang_thai.html", yc=yc, ho_so=hs, ds_thong_bao=thong_bao.cua_yeu_cau(conn, yc["id"]),
                           link_maps=thong_bao.link_maps(yc["dia_chi_toa"]), qr=qr,
                           dieu_kien=chinh_sach.dieu_kien_thue(yc["gia_niem_yet"]))


@bp.route("/tra-cuu/<ma>/trang-thai.json")
def trang_thai_json(ma):
    """Trang chờ cọc hỏi định kỳ: ngân hàng báo có tiền → trang tự chuyển sang bước điền hồ sơ."""
    yc = cho_thue.tra_cuu(get_db(), ma)
    if yc is None:
        abort(404)
    return {"trang_thai": yc["trang_thai"], "trang_thai_coc": yc["trang_thai_coc"]}


@bp.route("/tra-cuu/<ma>/tra-loi", methods=("POST",))
def tra_loi_sau_xem(ma):
    """Khách trả lời sau buổi xem: đồng ý thuê (mở hồ sơ, gửi link) hoặc không thuê."""
    yc = _lay(ma)
    if yc is None:
        return render_template("ck_tra_cuu.html", ma=ma), 404
    dong_y = request.form.get("tra_loi") == "dong_y"
    try:
        ho_so_thue.khach_tra_loi(get_db(), yc["ma_tra_cuu"], dong_y, request.form.get("ly_do", ""),
                                 dong_y_dieu_kien=request.form.get("dong_y_dieu_kien") == "1",
                                 duong_dan_tra_cuu=lambda m: lien_ket.ngoai("cong_khai.trang_thai", ma=m),
                                 ngan_hang=thanh_toan_qr.cau_hinh(current_app.config))
        flash("Cảm ơn bạn đã đồng ý thuê! Quét mã QR bên dưới để chuyển tiền cọc giữ phòng." if dong_y
              else "Đã ghi nhận bạn không thuê phòng này. Cảm ơn bạn đã quan tâm.", "ok")
    except LoiNhapLieu as e:
        flash(next(iter(e.loi.values())), "loi")
    except LoiNghiepVu as e:
        flash(e.thong_diep, "loi")
    return redirect(url_for("cong_khai.trang_thai", ma=yc["ma_tra_cuu"]))


@bp.route("/tra-cuu/<ma>/bao-chuyen-coc", methods=("POST",))
def bao_chuyen_coc(ma):
    """Khách báo đã chuyển khoản tiền cọc – quản lý đối soát rồi xác nhận."""
    yc = _lay(ma)
    if yc is None:
        return render_template("ck_tra_cuu.html", ma=ma), 404
    try:
        ho_so_thue.khach_bao_chuyen_coc(get_db(), yc["ma_tra_cuu"])
        flash("Đã báo chuyển khoản. Khi quản lý đối soát và ghi nhận tiền cọc, bạn sẽ nhận email mời điền thông tin làm hợp đồng.", "ok")
    except LoiNghiepVu as e:
        flash(e.thong_diep, "loi")
    return redirect(url_for("cong_khai.trang_thai", ma=yc["ma_tra_cuu"]))


@bp.route("/tra-cuu/<ma>/ben-b", methods=("GET", "POST"))
def ben_b(ma):
    yc = _lay(ma)
    if yc is None:
        return render_template("ck_tra_cuu.html", ma=ma), 404
    hd = yc["hop_dong"]
    if hd is None or hd["trang_thai"] not in ("Nhap", "ChoKy"):
        flash("Chưa thể điền thông tin hợp đồng ở bước này.", "canh-bao")
        return redirect(url_for("cong_khai.trang_thai", ma=yc["ma_tra_cuu"]))
    loi, f = {}, (request.form.to_dict() if request.method == "POST" else hd)
    if request.method == "POST":
        try:
            cho_thue.luu_ben_b(get_db(), ma, request.form)
            flash("Đã lưu thông tin Bên B. Hợp đồng chuyển sang Chờ ký – vui lòng mang CCCD đến ký trực tiếp theo hẹn.", "ok")
            return redirect(url_for("cong_khai.trang_thai", ma=yc["ma_tra_cuu"]))
        except LoiNhapLieu as e:
            loi = e.loi
            flash(e.thong_diep, "loi")
        except LoiNghiepVu as e:
            flash(e.thong_diep, "loi")
            return redirect(url_for("cong_khai.trang_thai", ma=yc["ma_tra_cuu"]))
    return render_template("ck_ben_b.html", yc=yc, hd=hd, loi=loi, f=f)


@bp.route("/tra-cuu/<ma>/hop-dong")
def hop_dong(ma):
    yc = _lay(ma)
    if yc is None or yc["hop_dong"] is None:
        abort(404)
    return render_template("hop_dong_in.html", hd=yc["hop_dong"], quay_lai=url_for("cong_khai.trang_thai", ma=yc["ma_tra_cuu"]))


# ----------------------------------------------------------------- Hồ sơ thuê (mã truy cập riêng)
def _ho_so(ma):
    try:
        hs = ho_so_thue.lay_ho_so(get_db(), ma)
    except ho_so_thue.LinkHetHieuLuc as e:             # BUG-04: link hết hạn/thu hồi → 410, không lộ dữ liệu hồ sơ
        abort(410, str(e))
    if hs is None:
        abort(404)
    return hs


@bp.route("/ho-so/<ma>", methods=("GET", "POST"))
def ho_so(ma):
    hs = _ho_so(ma)
    loi, f = {}, request.form if request.method == "POST" else hs
    if request.method == "POST":
        try:
            ho_so_thue.luu_ho_so(get_db(), ma, request.form)
            return redirect(url_for("cong_khai.xac_nhan_ho_so", ma=ma))
        except LoiNhapLieu as e:
            loi = e.loi
            flash(e.thong_diep, "loi")
        except LoiNghiepVu as e:
            flash(e.thong_diep, "loi")
            return redirect(url_for("cong_khai.ho_so", ma=ma))
    return render_template("ck_ho_so.html", hs=hs, loi=loi, f=f)


@bp.route("/ho-so/<ma>/xac-nhan", methods=("GET", "POST"))
def xac_nhan_ho_so(ma):
    hs = _ho_so(ma)
    if hs["hop_dong_id"]:
        return redirect(url_for("cong_khai.ho_so", ma=ma))
    if hs["trang_thai"] != "DaDien":
        flash("Hãy điền và lưu hồ sơ trước.", "canh-bao")
        return redirect(url_for("cong_khai.ho_so", ma=ma))
    loi = {}
    if request.method == "POST":
        try:
            ho_so_thue.dong_y_dieu_khoan(get_db(), ma, request.form.get("dong_y") == "1", request.form.get("phien_ban", ""),
                                         current_app.instance_path)
            flash("Đã lưu xác nhận điều khoản và lập hợp đồng PDF (Chờ ký). Hãy in hoặc tải bản hợp đồng để hai bên ký.", "ok")
            return redirect(url_for("cong_khai.ho_so", ma=ma))
        except LoiNhapLieu as e:
            loi = e.loi
            flash(next(iter(e.loi.values())), "loi")
        except LoiNghiepVu as e:
            flash(e.thong_diep, "loi")
    return render_template("ck_dieu_khoan.html", hs=hs, loi=loi, dieu_khoan=dieu_khoan(PHIEN_BAN_DIEU_KHOAN),
                           phien_ban=PHIEN_BAN_DIEU_KHOAN)


def tra_pdf(hd: dict, tai_xuong: bool) -> Response:
    du_lieu = doc_pdf(hd, current_app.instance_path)
    kieu = "attachment" if tai_xuong else "inline"
    return Response(du_lieu, mimetype="application/pdf",
                    headers={"Content-Disposition": f'{kieu}; filename="{hd["ten_pdf"]}"', "X-Content-Type-Options": "nosniff",
                             # trang hồ sơ nhúng bản xem trước PDF bằng iframe cùng nguồn
                             "X-Frame-Options": "SAMEORIGIN"})


@bp.route("/ho-so/<ma>/hop-dong.pdf")
def pdf_ho_so(ma):
    hs = _ho_so(ma)
    if not hs["hop_dong"] or not hs["hop_dong"].get("sha256_pdf"):
        abort(404)
    return tra_pdf(hs["hop_dong"], request.args.get("tai") == "1")
