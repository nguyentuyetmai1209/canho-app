"""Hóa đơn, ghi nhận thanh toán, báo cáo (UC-HDA-02, UC-TT-01, UC-TT-02, UC-BC-01)."""
import secrets

from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from ..db import get_db
from ..services import LoiNghiepVu, finance
from .auth import can_dang_nhap

bp = Blueprint("finance", __name__, url_prefix="/hoa-don")


@bp.route("/")
@can_dang_nhap
def danh_sach():
    return render_template("hoa_don_ds.html", hoa_don=finance.danh_sach_hoa_don(get_db(), g.tk))


@bp.route("/<int:hd_id>")
@can_dang_nhap
def chi_tiet(hd_id):
    return render_template("hoa_don_ct.html", ct=finance.chi_tiet_hoa_don(get_db(), g.tk, hd_id), ma_yeu_cau=secrets.token_urlsafe(24))


@bp.route("/<int:hd_id>/thanh-toan", methods=("POST",))
@can_dang_nhap
def thanh_toan(hd_id):
    f = request.form
    try:
        finance.ghi_nhan_thanh_toan(get_db(), g.tk, hd_id, f.get("so_tien"), f.get("ngay"), f.get("phuong_thuc"), f.get("ghi_chu"), ma_yeu_cau=f.get("ma_yeu_cau") or None)
        flash("Ghi nhận thanh toán thành công", "ok")
    except LoiNghiepVu as e:
        flash(e.thong_diep, "loi")
    return redirect(url_for("finance.chi_tiet", hd_id=hd_id))


@bp.route("/bao-cao")
@can_dang_nhap
def bao_cao():
    ky = request.args.get("ky", "10/2026")
    return render_template("bao_cao.html", bc=finance.bao_cao_ky(get_db(), g.tk, ky))
