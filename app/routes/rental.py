"""Routes quản lý căn hộ, khách thuê, hợp đồng và hồ sơ khách thuê (MH-QL-02..07, MH-KT-02)."""
from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from ..db import get_db
from ..services import LoiNghiepVu, rental
from ..services.phan_quyen import yeu_cau_quan_ly
from .auth import can_dang_nhap

bp = Blueprint("rental", __name__)


# ---- Căn hộ (MH-QL-02, MH-QL-03) ----

@bp.route("/can-ho/")
@can_dang_nhap
def ds_can_ho():
    tu_khoa = request.args.get("tu_khoa", "")
    trang_thai = request.args.get("trang_thai", "")
    tang = request.args.get("tang", "")
    ds = rental.danh_sach_can_ho(get_db(), g.tk, tu_khoa=tu_khoa, trang_thai=trang_thai, tang=tang)
    return render_template("ch_ds.html", can_ho=ds, tu_khoa=tu_khoa, trang_thai=trang_thai, tang=tang)


@bp.route("/can-ho/moi", methods=("GET", "POST"))
@can_dang_nhap
def tao_can_ho():
    yeu_cau_quan_ly(g.tk)
    form_data = {"toa_nha": g.tk["pham_vi"], "trang_thai": "Trong"}
    if request.method == "POST":
        form_data = request.form.to_dict()
        try:
            ch = rental.tao_can_ho(get_db(), g.tk, form_data)
            flash(f"Đã thêm căn hộ {ch['ma_can_ho']}", "ok")
            return redirect(url_for("rental.ds_can_ho"))
        except LoiNghiepVu as e:
            flash(e.thong_diep, "loi")
    return render_template("ch_form.html", ch=form_data, tao_moi=True)


@bp.route("/can-ho/<int:can_ho_id>", methods=("GET", "POST"))
@can_dang_nhap
def sua_can_ho(can_ho_id):
    conn = get_db()
    ch = rental.chi_tiet_can_ho(conn, g.tk, can_ho_id)
    if request.method == "POST":
        form_data = request.form.to_dict()
        try:
            rental.cap_nhat_can_ho(conn, g.tk, can_ho_id, form_data)
            flash("Đã cập nhật thông tin căn hộ", "ok")
            return redirect(url_for("rental.sua_can_ho", can_ho_id=can_ho_id))
        except LoiNghiepVu as e:
            flash(e.thong_diep, "loi")
            ch.update(form_data)
    return render_template("ch_form.html", ch=ch, tao_moi=False)


# ---- Khách thuê (MH-QL-04, MH-QL-05) ----

@bp.route("/khach-thue/")
@can_dang_nhap
def ds_khach_thue():
    tu_khoa = request.args.get("tu_khoa", "")
    ds = rental.danh_sach_khach_thue(get_db(), g.tk, tu_khoa=tu_khoa)
    return render_template("kt_ds.html", khach_thue=ds, tu_khoa=tu_khoa)


@bp.route("/khach-thue/moi", methods=("GET", "POST"))
@can_dang_nhap
def tao_khach_thue():
    yeu_cau_quan_ly(g.tk)
    form_data = {}
    if request.method == "POST":
        form_data = request.form.to_dict()
        try:
            kt = rental.tao_khach_thue(get_db(), g.tk, form_data)
            flash(f"Đã thêm hồ sơ khách thuê {kt['ma_khach']} – {kt['ho_ten']}", "ok")
            return redirect(url_for("rental.chi_tiet_khach_thue", khach_thue_id=kt["id"]))
        except LoiNghiepVu as e:
            flash(e.thong_diep, "loi")
    return render_template("kt_form.html", kt=form_data, tao_moi=True)


@bp.route("/khach-thue/<int:khach_thue_id>", methods=("GET", "POST"))
@can_dang_nhap
def chi_tiet_khach_thue(khach_thue_id):
    conn = get_db()
    kt = rental.chi_tiet_khach_thue(conn, g.tk, khach_thue_id)
    if request.method == "POST":
        form_data = request.form.to_dict()
        try:
            rental.cap_nhat_khach_thue(conn, g.tk, khach_thue_id, form_data)
            flash("Đã cập nhật hồ sơ khách thuê", "ok")
            return redirect(url_for("rental.chi_tiet_khach_thue", khach_thue_id=khach_thue_id))
        except LoiNghiepVu as e:
            flash(e.thong_diep, "loi")
            kt.update(form_data)
    return render_template("kt_ct.html", kt=kt)


# ---- Hợp đồng (MH-QL-06, MH-QL-07) ----

@bp.route("/hop-dong/")
@can_dang_nhap
def ds_hop_dong():
    tu_ngay = request.args.get("tu_ngay", "")
    den_ngay = request.args.get("den_ngay", "")
    trang_thai = request.args.get("trang_thai", "")
    tu_khoa = request.args.get("tu_khoa", "")
    ds = []
    try:
        ds = rental.danh_sach_hop_dong(
            get_db(), g.tk, tu_ngay=tu_ngay, den_ngay=den_ngay, trang_thai=trang_thai, tu_khoa=tu_khoa
        )
    except LoiNghiepVu as e:
        flash(e.thong_diep, "loi")
    return render_template(
        "hd_ds.html", hop_dong=ds, tu_ngay=tu_ngay, den_ngay=den_ngay, trang_thai=trang_thai, tu_khoa=tu_khoa
    )


@bp.route("/hop-dong/moi", methods=("GET", "POST"))
@can_dang_nhap
def tao_hop_dong():
    yeu_cau_quan_ly(g.tk)
    conn = get_db()
    can_ho_ds = rental.danh_sach_can_ho(conn, g.tk)
    khach_ds = rental.danh_sach_khach_thue(conn, g.tk)
    form_data = {
        "can_ho_id": request.args.get("can_ho_id", ""),
        "khach_thue_id": request.args.get("khach_thue_id", ""),
        "han_thanh_toan": "5",
    }
    if request.method == "POST":
        form_data = request.form.to_dict()
        kich_hoat = request.form.get("hanh_dong") == "hieu_luc"
        try:
            hd = rental.tao_hop_dong(conn, g.tk, form_data, kich_hoat=kich_hoat)
            flash(f"Đã lập hợp đồng {hd['ma_hop_dong']} ({rental.TRANG_THAI_HOP_DONG[hd['trang_thai']]})", "ok")
            return redirect(url_for("rental.chi_tiet_hop_dong", hop_dong_id=hd["id"]))
        except LoiNghiepVu as e:
            flash(e.thong_diep, "loi")
    return render_template("hd_form.html", form_data=form_data, can_ho_ds=can_ho_ds, khach_ds=khach_ds)


@bp.route("/hop-dong/<int:hop_dong_id>")
@can_dang_nhap
def chi_tiet_hop_dong(hop_dong_id):
    hd = rental.chi_tiet_hop_dong(get_db(), g.tk, hop_dong_id)
    return render_template("hd_ct.html", hd=hd)


@bp.route("/hop-dong/<int:hop_dong_id>/kich-hoat", methods=("POST",))
@can_dang_nhap
def kich_hoat_hop_dong(hop_dong_id):
    try:
        rental.kich_hoat_hop_dong(get_db(), g.tk, hop_dong_id)
        flash("Đã chuyển hợp đồng sang trạng thái Hiệu lực", "ok")
    except LoiNghiepVu as e:
        flash(e.thong_diep, "loi")
    return redirect(url_for("rental.chi_tiet_hop_dong", hop_dong_id=hop_dong_id))


@bp.route("/hop-dong/<int:hop_dong_id>/gia-han", methods=("POST",))
@can_dang_nhap
def gia_han_hop_dong(hop_dong_id):
    f = request.form
    try:
        rental.gia_han_hop_dong(
            get_db(), g.tk, hop_dong_id, f.get("ngay_ket_thuc_moi", ""), f.get("gia_thue_moi"), f.get("dieu_khoan_moi")
        )
        flash("Đã gia hạn hợp đồng thành công", "ok")
    except LoiNghiepVu as e:
        flash(e.thong_diep, "loi")
    return redirect(url_for("rental.chi_tiet_hop_dong", hop_dong_id=hop_dong_id))


@bp.route("/hop-dong/<int:hop_dong_id>/ket-thuc", methods=("POST",))
@can_dang_nhap
def ket_thuc_hop_dong(hop_dong_id):
    f = request.form
    try:
        rental.ket_thuc_hop_dong(
            get_db(),
            g.tk,
            hop_dong_id,
            ngay_cham_dut=f.get("ngay_cham_dut", ""),
            ly_do=f.get("ly_do_cham_dut", ""),
            trang_thai_can_ho_sau=f.get("trang_thai_can_ho_sau", "Trong"),
        )
        flash("Đã kết thúc hợp đồng và đồng bộ trạng thái căn hộ", "ok")
    except LoiNghiepVu as e:
        flash(e.thong_diep, "loi")
    return redirect(url_for("rental.chi_tiet_hop_dong", hop_dong_id=hop_dong_id))


# ---- Khách thuê: Hồ sơ & Hợp đồng của tôi (MH-KT-02, FR-KT-02) ----

@bp.route("/ho-so-cua-toi")
@can_dang_nhap
def ho_so_cua_toi():
    dl = rental.ho_so_cua_toi(get_db(), g.tk)
    return render_template("khach_ho_so.html", khach=dl["khach"], hop_dong=dl["hop_dong"])
