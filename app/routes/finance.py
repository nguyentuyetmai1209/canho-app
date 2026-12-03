"""Hóa đơn, ghi nhận thanh toán, báo cáo (UC-HDA-02, UC-TT-01, UC-TT-02, UC-BC-01)."""
import secrets
from datetime import date

from flask import Blueprint, Response, current_app, flash, g, redirect, render_template, request, url_for

from ..db import get_db
from ..services import LoiNghiepVu, LoiNhapLieu, finance, hoa_don_thang, thanh_toan_qr
from .auth import can_dang_nhap

bp = Blueprint("finance", __name__, url_prefix="/hoa-don")


@bp.route("/")
@can_dang_nhap
def danh_sach():
    conn = get_db()
    ds = finance.danh_sach_hoa_don(conn, g.tk)
    hom_nay = date.today().isoformat()
    for h in ds:
        h["hien_thi"] = hoa_don_thang.trang_thai_hien_thi(h, hom_nay)
    ky_co = sorted({h["ky"] for h in ds}, key=lambda k: k[3:] + k[:2], reverse=True)
    loc = request.args.get("loc", "")
    ky = request.args.get("ky", "")
    if ky:
        ds = [h for h in ds if h["ky"] == ky]
    if loc == "qua_han":                                    # tên cũ của bộ lọc
        loc = "QuaHan"
    if loc == "con_no":
        ds = [h for h in ds if h["cong_no"] > 0 and h["hien_thi"] != "Nhap"]
    elif loc:
        ds = [h for h in ds if h["hien_thi"] == loc]
    # Khoảng kỳ Từ – Đến (YYYY-MM, ô chọn tháng)
    tu, den = request.args.get("tu", ""), request.args.get("den", "")
    ky_iso = lambda k: f"{k[3:]}-{k[:2]}"
    if tu:
        ds = [h for h in ds if ky_iso(h["ky"]) >= tu]
    if den:
        ds = [h for h in ds if ky_iso(h["ky"]) <= den]
    if request.args.get("xuat") == "csv":
        return _xuat_csv(ds)
    phat_hanh = [h for h in ds if h["hien_thi"] != "Nhap"]          # hóa đơn nháp không tính vào tổng
    tong = {"phat_hanh": sum(h["tong_tien"] for h in phat_hanh), "da_thu": sum(h["thuc_thu"] for h in phat_hanh),
            "con_no": sum(h["cong_no"] for h in phat_hanh), "so_hd": len(ds),
            "qua_han": sum(1 for h in phat_hanh if h["hien_thi"] == "QuaHan")}
    nhom = {}
    for h in ds:
        nhom.setdefault(h["ky"][3:], []).append(h)
    return render_template("hoa_don_ds.html", hoa_don=ds, loc=loc, ky=ky, ky_co=ky_co, tu=tu, den=den, tong=tong,
                           nhom=sorted(nhom.items(), reverse=True),
                           cho_ck=finance.ds_bao_chuyen_khoan(conn, g.tk, chi_cho=True))


def _xuat_csv(ds):
    import csv
    import io
    from .. import TRANG_THAI_HIEN_THI
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Mã hóa đơn", "Kỳ", "Căn hộ", "Khách thuê", "Hợp đồng", "Hạn thanh toán", "Tổng tiền", "Đã trả", "Còn phải trả", "Trạng thái"])
    for h in ds:
        w.writerow([h["ma_hoa_don"], h["ky"], h["ma_can_ho"], h["ho_ten"], h["ma_hop_dong"], h["han_thanh_toan"],
                    h["tong_tien"], h["thuc_thu"], h["cong_no"], TRANG_THAI_HIEN_THI.get(h["hien_thi"], h["hien_thi"])])
    return Response("\ufeff" + buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="hoa-don-{date.today().isoformat()}.csv"'})


@bp.route("/<int:hd_id>/bao-chuyen-khoan", methods=("POST",))
@can_dang_nhap
def bao_chuyen_khoan(hd_id):
    f = request.form
    try:
        finance.bao_chuyen_khoan(get_db(), g.tk, hd_id, f.get("so_tien"), f.get("ngay"), f.get("noi_dung", ""))
        flash("Đã gửi báo chuyển khoản. Số đã trả sẽ cập nhật sau khi người quản lý đối chiếu và xác nhận.", "ok")
    except LoiNghiepVu as e:
        flash(e.thong_diep, "loi")
    return redirect(url_for("finance.chi_tiet", hd_id=hd_id))


@bp.route("/<int:hd_id>")
@can_dang_nhap
def chi_tiet(hd_id):
    conn = get_db()
    ct = finance.chi_tiet_hoa_don(conn, g.tk, hd_id)
    ct["hoa_don"]["hien_thi"] = hoa_don_thang.trang_thai_hien_thi(ct["hoa_don"])
    qr = None
    if ct["hoa_don"]["trang_thai_phat_hanh"] == "DaPhatHanh" and ct["cong_no"] > 0:
        qr = thanh_toan_qr.thong_tin_qr(conn, g.tk, hd_id, current_app.config)
    return render_template("hoa_don_ct.html", ct=ct, qr=qr, ma_yeu_cau=secrets.token_urlsafe(24),
                           ma_gd_mau=f"DEMO-{ct['hoa_don']['ma_hoa_don']}-{secrets.token_hex(3).upper()}")


@bp.route("/<int:hd_id>/qr.svg")
@can_dang_nhap
def qr_svg(hd_id):
    """Ảnh QR – chỉ người có quyền xem hóa đơn. Mở QR không thay đổi trạng thái hóa đơn."""
    try:
        tt = thanh_toan_qr.thong_tin_qr(get_db(), g.tk, hd_id, current_app.config)
    except LoiNghiepVu:
        return Response(status=404)
    return Response(thanh_toan_qr.svg_qr(tt["payload"]), mimetype="image/svg+xml", headers={"Cache-Control": "no-store"})


@bp.route("/<int:hd_id>/doi-soat", methods=("POST",))
@can_dang_nhap
def doi_soat(hd_id):
    f = request.form
    try:
        kq = thanh_toan_qr.ghi_nhan_giao_dich(get_db(), g.tk, hd_id, f.get("ma_giao_dich"), f.get("so_tien"), f.get("ngay"),
                                              f.get("nguon", ""), f.get("ghi_chu", ""))
        flash("Mã giao dịch này đã được ghi nhận trước đó – không ghi thêm." if kq["da_ghi_truoc"]
              else ("Đã ghi nhận thanh toán. Hóa đơn đã thanh toán đủ." if kq["cong_no"] == 0 else "Đã ghi nhận một phần thanh toán."), "ok")
    except LoiNhapLieu as e:
        flash(next(iter(e.loi.values())), "loi")
    except LoiNghiepVu as e:
        flash(e.thong_diep, "loi")
    return redirect(url_for("finance.chi_tiet", hd_id=hd_id))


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
