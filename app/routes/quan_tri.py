"""Quản trị hệ thống: tài khoản và nhật ký thao tác (chỉ chức vụ Quản trị)."""
import csv
import io

from flask import Blueprint, Response, flash, g, redirect, render_template, request, url_for

from ..db import get_db
from ..services import LoiNghiepVu, LoiNhapLieu, nhat_ky, quan_tri
from ..services.phan_quyen import yeu_cau_quan_tri
from .auth import can_dang_nhap

bp = Blueprint("quan_tri", __name__, url_prefix="/quan-tri")


@bp.before_request
@can_dang_nhap
def chi_quan_tri():
    yeu_cau_quan_tri(g.tk)


@bp.route("/tai-khoan")
def tai_khoan():
    return render_template("qt_tai_khoan.html", d=quan_tri.danh_sach(get_db(), g.tk), f={}, loi={})


@bp.route("/tai-khoan", methods=("POST",))
def tao_tai_khoan():
    f = request.form.to_dict()
    f["pham_vi"] = request.form.getlist("pham_vi")
    try:
        ten, mk = quan_tri.tao_nhan_vien(get_db(), g.tk, f)
        flash(f"Đã tạo tài khoản nhân viên {ten} – mật khẩu tạm: {mk}. Mật khẩu chỉ hiển thị một lần; "
              "nhân viên phải đổi khi đăng nhập lần đầu.", "ok")
        return redirect(url_for("quan_tri.tai_khoan"))
    except LoiNhapLieu as e:
        flash(e.thong_diep, "loi")
        return render_template("qt_tai_khoan.html", d=quan_tri.danh_sach(get_db(), g.tk), f=f, loi=e.loi), 400


@bp.route("/tai-khoan/<int:tk_id>/khoa-mo", methods=("POST",))
def khoa_mo(tk_id):
    try:
        moi = quan_tri.khoa_mo(get_db(), g.tk, tk_id)
        flash("Đã mở khóa tài khoản." if moi else "Đã khóa tài khoản – phiên đang đăng nhập của tài khoản này bị đăng xuất.", "ok")
    except LoiNghiepVu as e:
        flash(e.thong_diep, "loi")
    return redirect(url_for("quan_tri.tai_khoan"))


@bp.route("/tai-khoan/<int:tk_id>/dat-lai-mat-khau", methods=("POST",))
def dat_lai_mat_khau(tk_id):
    try:
        ten, mk = quan_tri.dat_lai_mat_khau(get_db(), g.tk, tk_id)
        flash(f"Đã đặt lại mật khẩu cho {ten} – mật khẩu tạm: {mk} (hiển thị một lần, phải đổi khi đăng nhập).", "ok")
    except LoiNghiepVu as e:
        flash(e.thong_diep, "loi")
    return redirect(url_for("quan_tri.tai_khoan"))


@bp.route("/nhat-ky")
def nhat_ky_ds():
    a = request.args
    loc = {"ten": a.get("ten", ""), "hanh_dong": a.get("hanh_dong", ""), "tu_ngay": a.get("tu_ngay", ""),
           "den_ngay": a.get("den_ngay", ""), "ket_qua": a.get("ket_qua", "")}
    if a.get("xuat") == "csv":
        d = nhat_ky.danh_sach(get_db(), g.tk, **loc, trang=1, moi_trang=100_000)
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["Thời điểm", "Tài khoản", "Vai trò", "Hành động", "Đối tượng", "Mã đối tượng", "Kết quả", "Chi tiết", "IP"])
        for r in d["ds"]:
            w.writerow([r["thoi_diem"], r["ten_dang_nhap"], r["vai_tro"], r["hanh_dong"], r["doi_tuong"], r["doi_tuong_id"],
                        nhat_ky.KET_QUA.get(r["ket_qua"], r["ket_qua"]), r["chi_tiet"], r["dia_chi_ip"]])
        return Response("﻿" + buf.getvalue(), mimetype="text/csv",
                        headers={"Content-Disposition": 'attachment; filename="nhat-ky-thao-tac.csv"'})
    try:
        trang = int(a.get("trang", 1))
    except ValueError:
        trang = 1
    d = nhat_ky.danh_sach(get_db(), g.tk, **loc, trang=trang)
    return render_template("qt_nhat_ky.html", d=d, loc=loc, KET_QUA=nhat_ky.KET_QUA,
                           trang_url=lambda t: url_for("quan_tri.nhat_ky_ds", **{**loc, "trang": t}))


@bp.route("/lich-su-du-lieu")
def lich_su_du_lieu():
    a = request.args
    loc = {"ma_yeu_cau": a.get("ma_yeu_cau", "")[:32], "bang": a.get("bang", ""), "ban_ghi_id": a.get("ban_ghi_id", "")}
    try:
        trang = int(a.get("trang", 1))
    except ValueError:
        trang = 1
    d = nhat_ky.lich_su_du_lieu(get_db(), g.tk, **loc, trang=trang)
    return render_template("qt_lich_su_du_lieu.html", d=d, loc=loc, TEN_BANG=nhat_ky.TEN_BANG, THAO_TAC=nhat_ky.THAO_TAC,
                           trang_url=lambda t: url_for("quan_tri.lich_su_du_lieu", **{**loc, "trang": t}))
