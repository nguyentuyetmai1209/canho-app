"""Yêu cầu sửa chữa (UC-SC-01 … UC-SC-10)."""
import uuid
from pathlib import Path

from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, send_from_directory, url_for

from ..db import get_db
from ..services import LoiNghiepVu, repair
from ..services.phan_quyen import la_quan_ly, sql_toa
from .auth import can_dang_nhap

bp = Blueprint("repair", __name__, url_prefix="/sua-chua")


def _can_ho_cua_toi(conn):
    if la_quan_ly(g.tk):
        dk, ts = sql_toa(g.tk)
        return conn.execute(f"""SELECT c.* FROM can_ho c JOIN hop_dong h ON h.can_ho_id=c.id AND h.trang_thai='HieuLuc'
                               WHERE {dk} ORDER BY c.ma_can_ho""", ts).fetchall()
    return conn.execute("""SELECT c.* FROM can_ho c JOIN hop_dong h ON h.can_ho_id=c.id
                           WHERE h.khach_thue_id=? AND h.trang_thai='HieuLuc'""", (g.tk["khach_thue_id"],)).fetchall()


@bp.route("/")
@can_dang_nhap
def danh_sach():
    a = request.args
    ds = repair.danh_sach(get_db(), g.tk, a.get("trang_thai", ""), a.get("can_ho", type=int), a.get("uu_tien", ""))
    tu_khoa = a.get("q", "").strip().lower()
    if tu_khoa:
        ds = [y for y in ds if tu_khoa in " ".join(str(y[k] or "") for k in ("ma_yeu_cau", "tieu_de", "ma_can_ho", "ho_ten",
                                                                            "nguoi_thuc_hien_sua")).lower()]
    # Bảng Kanban cho người quản lý / nhân viên; khách thuê xem dạng danh sách
    xem = a.get("xem") or ("bang" if g.tk["vai_tro"] == "QuanLy" else "ds")
    cot = [(ten, [y for y in ds if y["trang_thai"] in tt]) for ten, tt in repair.COT_KANBAN]
    return render_template("sc_ds.html", ds=ds, loc=a, can_ho=_can_ho_cua_toi(get_db()), xem=xem, cot=cot)


@bp.route("/moi", methods=("GET", "POST"))
@can_dang_nhap
def tao_moi():
    conn = get_db()

    if not _can_ho_cua_toi(conn):
        abort(
            403,
            description="Không có hợp đồng thuê đang hiệu lực "
                    "để gửi yêu cầu sửa chữa mới."
          )
    
    if request.method == "POST":
        f = request.form
        tep = [t for t in request.files.getlist("anh") if t and t.filename]
        anh = []
        for t in tep:
            du_lieu = t.read()
            anh.append((t.filename, len(du_lieu), du_lieu))
        da_ghi = []
        try:
            repair.kiem_tra_anh([(ten, kt) for ten, kt, _ in anh])
            for ten, _, du_lieu in anh:
                repair.kiem_tra_noi_dung_anh(ten, du_lieu)
            ten_luu = []
            for ten, _, du_lieu in anh:
                moi = f"{uuid.uuid4().hex}{Path(ten).suffix.lower()}"      # tên ngẫu nhiên, không dùng tên tệp của người gửi
                duong_dan = Path(current_app.config["UPLOAD_FOLDER"]) / moi
                duong_dan.write_bytes(du_lieu)
                da_ghi.append(duong_dan)
                ten_luu.append((moi, len(du_lieu)))
            yc = repair.tao_yeu_cau(conn, g.tk, f.get("can_ho_id", type=int) or 0, f.get("tieu_de"), f.get("noi_dung"),
                                    f.get("muc_uu_tien", "Thuong"), f.get("thoi_gian_co_mat"), f.get("nguon", "Web"),
                                    anh=ten_luu, xac_nhan_trung=bool(f.get("xac_nhan_trung")))
            flash(f"Đã tạo yêu cầu {yc['ma_yeu_cau']} – trạng thái Chờ tiếp nhận", "ok")
            return redirect(url_for("repair.chi_tiet", yc_id=yc["id"]))
        except LoiNghiepVu as e:
            for duong_dan in da_ghi:                               # yêu cầu không được tạo: không để lại tệp mồ côi
                duong_dan.unlink(missing_ok=True)
            flash(e.thong_diep, "loi")
            return render_template("sc_moi.html", can_ho=_can_ho_cua_toi(conn), f=f, trung=(e.ma == "EX-SC-02"))
    return render_template("sc_moi.html", can_ho=_can_ho_cua_toi(conn), f={}, trung=False)


@bp.route("/<int:yc_id>")
@can_dang_nhap
def chi_tiet(yc_id):
    conn = get_db()
    yc = repair.lay_yeu_cau(conn, g.tk, yc_id)
    return render_template("sc_ct.html", yc=yc, buoc=repair.buoc_tiep(conn, g.tk, yc), con_hd=repair.con_hop_dong(conn, yc))


@bp.route("/<int:yc_id>/anh/<int:anh_id>")
@can_dang_nhap
def xem_anh(yc_id, anh_id):
    """Ảnh đính kèm chỉ mở được khi người xem có quyền với yêu cầu (không phục vụ thư mục uploads công khai)."""
    yc = repair.lay_yeu_cau(get_db(), g.tk, yc_id)
    anh = next((a for a in yc["anh"] if a["id"] == anh_id), None)
    if anh is None or Path(anh["ten_tep"]).name != anh["ten_tep"]:
        abort(404)
    if not (Path(current_app.config["UPLOAD_FOLDER"]) / anh["ten_tep"]).is_file():
        abort(404, description="Ảnh minh họa của dữ liệu mẫu không có tệp thật")
    resp = send_from_directory(current_app.config["UPLOAD_FOLDER"], anh["ten_tep"])
    resp.headers["Content-Disposition"] = "inline"
    return resp


@bp.route("/<int:yc_id>/trang-thai", methods=("POST",))
@can_dang_nhap
def cap_nhat(yc_id):
    f = request.form
    try:
        repair.chuyen_trang_thai(get_db(), g.tk, yc_id, f.get("trang_thai_moi", ""), f.get("noi_dung", ""),
                                 f.get("phien_ban", type=int), f.get("ket_qua", ""), f.get("chi_phi"), f.get("ben_chiu", ""))
        flash("Đã cập nhật trạng thái", "ok")
    except LoiNghiepVu as e:
        flash(e.thong_diep, "loi")
    return redirect(url_for("repair.chi_tiet", yc_id=yc_id))


@bp.route("/<int:yc_id>/phan-loai", methods=("POST",))
@can_dang_nhap
def phan_loai(yc_id):
    try:
        repair.phan_loai(get_db(), g.tk, yc_id, request.form.get("muc_uu_tien", ""), request.form.get("nguoi_thuc_hien_sua", ""))
        flash("Đã lưu phân loại", "ok")
    except LoiNghiepVu as e:
        flash(e.thong_diep, "loi")
    return redirect(url_for("repair.chi_tiet", yc_id=yc_id))


@bp.route("/can-ho/<int:can_ho_id>")
@can_dang_nhap
def lich_su_can_ho(can_ho_id):
    conn = get_db()
    ds = repair.lich_su_can_ho(conn, g.tk, can_ho_id)
    ch = conn.execute("SELECT * FROM can_ho WHERE id=?", (can_ho_id,)).fetchone()
    return render_template("sc_lich_su.html", ds=ds, ch=ch)
