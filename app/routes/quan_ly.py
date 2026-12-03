"""Chức năng người quản lý: yêu cầu thuê căn, căn hộ, khách thuê, hợp đồng, điện nước, chuyển khoản, dashboard."""
import functools
from datetime import date

from flask import Blueprint, current_app, flash, g, redirect, render_template, request, url_for

from .. import lien_ket
from ..db import get_db
from ..services import LoiNghiepVu, LoiNhapLieu, bao_cao, cho_thue, dien_nuoc, finance
from ..services import dien_nuoc_hoa_don as dnhd
from ..services import KhongCoQuyen, email_gui, ho_so, ho_so_thue, hoa_don_thang, so_do, thanh_toan_qr, thong_bao, tra_phong
from ..services.phan_quyen import ds_toa, la_nhan_vien, sql_toa, yeu_cau_quan_ly
from .auth import can_dang_nhap

bp = Blueprint("quan_ly", __name__, url_prefix="/quan-ly")


# Nhân viên (Staff) chỉ dùng được các chức năng vận hành tài chính – điện nước – thông báo trong blueprint này
NHAN_VIEN_DUOC = {"thong_bao_ds", "gui_lai_thong_bao", "dien_nuoc_ds", "ghi_chi_so", "lap_hoa_don", "xu_ly_chuyen_khoan",
                  "hoa_don_thang_form", "phat_hanh_hoa_don", "xoa_hoa_don_nhap", "dashboard", "so_do_can_ho", "so_do_phong"}


def chi_quan_ly(view):
    @can_dang_nhap
    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        yeu_cau_quan_ly(g.tk)              # khách thuê → 403
        if la_nhan_vien(g.tk) and view.__name__ not in NHAN_VIEN_DUOC:
            raise KhongCoQuyen("Chức năng dành cho quản lý tòa – tài khoản nhân viên chỉ xử lý điện nước, hóa đơn, thanh toán, sửa chữa")
        return view(*args, **kwargs)
    return wrapped


# ---------------------------------------------------------------- Sơ đồ căn hộ trực quan
@bp.route("/so-do")
@chi_quan_ly
def so_do_can_ho():
    return render_template("ql_so_do.html", sd=so_do.so_do(get_db(), g.tk, request.args.get("toa", "")))


@bp.route("/so-do/can/<int:can_ho_id>")
@chi_quan_ly
def so_do_phong(can_ho_id):
    ct = so_do.chi_tiet_phong(get_db(), g.tk, can_ho_id)
    if request.args.get("manh") == "1":                    # đoạn HTML cho bảng bên cạnh sơ đồ (fetch)
        return render_template("_so_do_phong.html", ct=ct)
    return render_template("ql_so_do_phong.html", ct=ct)


# ---------------------------------------------------------------- Yêu cầu thuê căn
@bp.route("/yeu-cau-thue")
@chi_quan_ly
def yeu_cau_thue():
    loc = request.args.get("trang_thai", "mo")
    return render_template("ql_yeu_cau_ds.html", ds=cho_thue.danh_sach_yeu_cau(get_db(), g.tk, loc), loc=loc)


@bp.route("/yeu-cau-thue/<int:yc_id>")
@chi_quan_ly
def chi_tiet_yeu_cau(yc_id):
    conn = get_db()
    yc = cho_thue.lay_yeu_cau(conn, g.tk, yc_id)
    hs = conn.execute("SELECT * FROM ho_so_thue WHERE yeu_cau_thue_id=?", (yc_id,)).fetchone()
    return render_template("ql_yeu_cau_ct.html", yc=yc, loi={}, ho_so=hs, ds_thong_bao=thong_bao.cua_yeu_cau(conn, yc_id),
                           link_tt=ho_so_thue.tinh_trang_link(hs) if hs else None, link_han=ho_so_thue.han_link(hs) if hs else None,
                           link_maps=thong_bao.link_maps(yc["can_ho"]["dia_chi_toa"]))


@bp.route("/yeu-cau-thue/<int:yc_id>/ho-so/thu-hoi", methods=("POST",))
@chi_quan_ly
def thu_hoi_link_ho_so(yc_id):
    try:
        ho_so_thue.thu_hoi_link(get_db(), g.tk, yc_id)
        flash("Đã thu hồi link hồ sơ. Khách không mở được link cũ nữa.", "ok")
    except LoiNghiepVu as e:
        flash(e.thong_diep, "loi")
    return redirect(url_for("quan_ly.chi_tiet_yeu_cau", yc_id=yc_id))


@bp.route("/yeu-cau-thue/<int:yc_id>/ho-so/cap-lai", methods=("POST",))
@chi_quan_ly
def cap_lai_link_ho_so(yc_id):
    try:
        ho_so_thue.cap_lai_link(get_db(), g.tk, yc_id, duong_dan_ho_so=lambda ma: lien_ket.ngoai("cong_khai.ho_so", ma=ma))
        flash(f"Đã cấp link hồ sơ mới (dùng {ho_so_thue.HAN_LINK_NGAY} ngày) và gửi thông báo cho khách. Link cũ hết hiệu lực.", "ok")
    except LoiNghiepVu as e:
        flash(e.thong_diep, "loi")
    return redirect(url_for("quan_ly.chi_tiet_yeu_cau", yc_id=yc_id))


@bp.route("/yeu-cau-thue/<int:yc_id>/ket-qua", methods=("POST",))
@chi_quan_ly
def ket_qua_xem(yc_id):
    kq = request.form.get("ket_qua", "")
    try:
        ho_so_thue.ghi_ket_qua_xem(get_db(), g.tk, yc_id, kq, request.form.get("ly_do", ""),
                                   duong_dan_ho_so=lambda ma: lien_ket.ngoai("cong_khai.ho_so", ma=ma),
                                   duong_dan_tra_cuu=lambda ma: lien_ket.ngoai("cong_khai.trang_thai", ma=ma),
                                   ngan_hang=thanh_toan_qr.cau_hinh(current_app.config))
        flash({"DaXem": "Đã đánh dấu đã xem. Khách nhận thông báo (kèm điều kiện thuê) hỏi có đồng ý thuê không; đồng ý → khách thấy mã QR đặt cọc.",
               "DongYThue": "Đã ghi nhận khách đồng ý thuê. Khách nhận hướng dẫn chuyển cọc; xác nhận đã nhận cọc để gửi link hồ sơ.",
               "KhongThue": "Đã ghi nhận khách không thuê.", "DaHuy": "Đã hủy lịch xem."}.get(kq, "Đã lưu."), "ok")
    except LoiNhapLieu as e:
        flash(next(iter(e.loi.values())), "loi")
    except LoiNghiepVu as e:
        flash(e.thong_diep, "loi")
    return redirect(url_for("quan_ly.chi_tiet_yeu_cau", yc_id=yc_id))


@bp.route("/yeu-cau-thue/<int:yc_id>/nhan-coc", methods=("POST",))
@chi_quan_ly
def nhan_coc(yc_id):
    """Đối soát sao kê xong → xác nhận đã nhận tiền cọc: giữ phòng, mở hồ sơ, email mời khách điền thông tin hợp đồng."""
    try:
        ho_so_thue.xac_nhan_nhan_coc(get_db(), g.tk, yc_id, request.form.get("ma_gd", ""),
                                     duong_dan_ho_so=lambda ma: lien_ket.ngoai("cong_khai.ho_so", ma=ma))
        flash("Đã ghi nhận tiền cọc và giữ phòng. Khách nhận email mời điền thông tin làm hợp đồng.", "ok")
    except LoiNghiepVu as e:
        flash(e.thong_diep, "loi")
    return redirect(url_for("quan_ly.chi_tiet_yeu_cau", yc_id=yc_id))


@bp.route("/thong-bao")
@chi_quan_ly
def thong_bao_ds():
    loai = request.args.get("loai", "")
    return render_template("ql_thong_bao.html", ds=thong_bao.cua_quan_ly(get_db(), g.tk, loai), loai=loai)


@bp.route("/thong-bao/<int:tb_id>/gui-lai", methods=("POST",))
@chi_quan_ly
def gui_lai_thong_bao(tb_id):
    conn = get_db()
    tb = thong_bao.lay_cua_quan_ly(conn, g.tk, tb_id)
    if tb is None:
        raise KhongCoQuyen("Thông báo không thuộc phạm vi tòa bạn quản lý.")
    cfg = email_gui.cau_hinh(current_app.config)
    if not cfg:
        flash("Chưa cấu hình máy chủ email (MAIL_SERVER) nên chưa gửi được.", "loi")
    elif not email_gui.gui_duoc(tb["dia_chi_nhan"]):
        flash("Người nhận không có địa chỉ email hợp lệ (dữ liệu demo dùng tên miền example.com không gửi thật).", "loi")
    else:
        tt = email_gui.gui_thong_bao(conn, cfg, tb_id, lien_ket.goc_url())
        flash(f"Đã gửi email tới {tb['dia_chi_nhan']}." if tt == "DaGuiEmail" else "Gửi email vẫn lỗi – xem lý do trong cột Trạng thái gửi.",
              "ok" if tt == "DaGuiEmail" else "loi")
    return redirect(url_for("quan_ly.thong_bao_ds", loai=request.form.get("loai", "")))


@bp.route("/yeu-cau-thue/<int:yc_id>/hen-lich", methods=("POST",))
@chi_quan_ly
def hen_lich(yc_id):
    try:
        cho_thue.hen_lich(get_db(), g.tk, yc_id, request.form.get("lich_hen", ""),
                          duong_dan_tra_cuu=lambda m: lien_ket.ngoai("cong_khai.trang_thai", ma=m))
        flash("Đã xác nhận lịch xem. Thông báo có mã phòng, thời gian, địa chỉ và link Google Maps đã được lưu để khách xem "
              "trên trang tra cứu" + ("." if email_gui.cau_hinh(current_app.config) else " (chưa cấu hình email nên chưa gửi email)."), "ok")
    except LoiNghiepVu as e:
        flash(e.thong_diep if not isinstance(e, LoiNhapLieu) else next(iter(e.loi.values())), "loi")
    return redirect(url_for("quan_ly.chi_tiet_yeu_cau", yc_id=yc_id))


@bp.route("/yeu-cau-thue/<int:yc_id>/chot", methods=("GET", "POST"))
@chi_quan_ly
def chot_can(yc_id):
    conn = get_db()
    yc = cho_thue.lay_yeu_cau(conn, g.tk, yc_id)
    loi = {}
    if request.method == "POST":
        try:
            hd_id = cho_thue.chot_can(conn, g.tk, yc_id, request.form.to_dict())
            flash("Đã chốt căn và giữ chỗ. Gửi mã tra cứu cho khách để điền thông tin Bên B.", "ok")
            return redirect(url_for("quan_ly.chi_tiet_hop_dong", hd_id=hd_id))
        except LoiNhapLieu as e:
            loi = e.loi
            flash(e.thong_diep, "loi")
        except LoiNghiepVu as e:
            flash(e.thong_diep, "loi")
            return redirect(url_for("quan_ly.chi_tiet_yeu_cau", yc_id=yc_id))
        f = request.form.to_dict()
    else:
        ch = yc["can_ho"]
        mau = conn.execute("""SELECT * FROM hop_dong h JOIN can_ho c ON c.id=h.can_ho_id WHERE c.toa_nha=? AND h.ben_a_ten IS NOT NULL
                              ORDER BY h.id DESC LIMIT 1""", (ch["toa_nha"],)).fetchone()
        f = {"ben_a_ten": mau["ben_a_ten"] if mau else "", "ben_a_so_giay_to": mau["ben_a_so_giay_to"] if mau else "",
             "ben_a_dia_chi": mau["ben_a_dia_chi"] if mau else "", "ben_a_dien_thoai": mau["ben_a_dien_thoai"] if mau else "",
             "dia_chi_can_ho": f"Căn {ch['so_can_ho']}, {ch['ten_toa']}, {ch['dia_chi_toa']}",
             "gia_thue": ch["gia_niem_yet"], "tien_coc": ch["gia_niem_yet"], "han_thanh_toan": 5,
             "phi_Dien": 3800, "phi_Nuoc": 25000, "phi_CoDinh": 150000}
    return render_template("ql_chot_can.html", yc=yc, f=f, loi=loi)


@bp.route("/yeu-cau-thue/<int:yc_id>/huy", methods=("POST",))
@chi_quan_ly
def huy_yeu_cau(yc_id):
    try:
        cho_thue.huy_yeu_cau(get_db(), g.tk, yc_id, request.form.get("ly_do", ""))
        flash("Đã hủy. Nếu căn đang được giữ, căn đã trở lại danh sách căn trống.", "ok")
    except LoiNghiepVu as e:
        flash(e.thong_diep if not isinstance(e, LoiNhapLieu) else "Nhập lý do hủy", "loi")
    return redirect(url_for("quan_ly.chi_tiet_yeu_cau", yc_id=yc_id))


# ---------------------------------------------------------------- Căn hộ, khách thuê
@bp.route("/can-ho")
@chi_quan_ly
def can_ho():
    a = request.args
    dk, ts = sql_toa(g.tk, toa=a.get("toa", ""))
    sql = f"""SELECT c.*, h.id AS hop_dong_id, h.ma_hop_dong, h.trang_thai AS tt_hd, COALESCE(k.ho_ten, h.ben_b_ho_ten) AS ten_khach
              FROM can_ho c LEFT JOIN hop_dong h ON h.can_ho_id=c.id AND h.trang_thai IN ('Nhap','ChoKy','HieuLuc')
              LEFT JOIN khach_thue k ON k.id=h.khach_thue_id WHERE {dk}"""
    if a.get("trang_thai"):
        sql += " AND c.trang_thai=?"; ts.append(a["trang_thai"])
    ds = get_db().execute(sql + " ORDER BY c.ma_can_ho", ts).fetchall()
    return render_template("ql_can_ho.html", ds=ds, loc=a, ds_toa=ds_toa(g.tk))


@bp.route("/can-ho/<int:can_ho_id>/trang-thai", methods=("POST",))
@chi_quan_ly
def doi_trang_thai_can(can_ho_id):
    try:
        cho_thue.doi_trang_thai_can(get_db(), g.tk, can_ho_id, request.form.get("trang_thai", ""))
        flash("Đã cập nhật trạng thái căn hộ", "ok")
    except LoiNghiepVu as e:
        flash(e.thong_diep, "loi")
    return redirect(url_for("quan_ly.can_ho"))


@bp.route("/can-ho/moi", methods=("GET", "POST"))
@chi_quan_ly
def them_can_ho():
    loi, f = {}, request.form
    if request.method == "POST":
        try:
            ho_so.them_can_ho(get_db(), g.tk, f)
            flash(f"Đã thêm căn {f.get('ma_can_ho', '').strip().upper()} – trạng thái Trống", "ok")
            return redirect(url_for("quan_ly.can_ho"))
        except LoiNhapLieu as e:
            loi = e.loi
            flash("Vui lòng kiểm tra lại các trường được đánh dấu", "loi")
    return render_template("ql_can_ho_form.html", ch=None, f=f, loi=loi, ds_toa=ds_toa(g.tk))


@bp.route("/can-ho/<int:can_ho_id>/sua", methods=("GET", "POST"))
@chi_quan_ly
def sua_can_ho(can_ho_id):
    conn = get_db()
    ch = ho_so.lay_can_ho(conn, g.tk, can_ho_id)
    loi, f = {}, (request.form if request.method == "POST" else ch)
    if request.method == "POST":
        try:
            ho_so.sua_can_ho(conn, g.tk, can_ho_id, request.form)
            flash("Đã lưu thông tin căn hộ", "ok")
            return redirect(url_for("quan_ly.can_ho"))
        except LoiNhapLieu as e:
            loi = e.loi
            flash("Vui lòng kiểm tra lại các trường được đánh dấu", "loi")
    return render_template("ql_can_ho_form.html", ch=ch, f=f, loi=loi, ds_toa=ds_toa(g.tk))


@bp.route("/can-ho/<int:can_ho_id>/xoa", methods=("POST",))
@chi_quan_ly
def xoa_can_ho(can_ho_id):
    try:
        ho_so.xoa_can_ho(get_db(), g.tk, can_ho_id)
        flash("Đã xóa căn hộ", "ok")
    except LoiNghiepVu as e:
        flash(e.thong_diep, "loi")
    return redirect(url_for("quan_ly.can_ho"))


@bp.route("/khach-thue/<int:kh_id>", methods=("GET", "POST"))
@chi_quan_ly
def sua_khach(kh_id):
    conn = get_db()
    kh = ho_so.lay_khach(conn, g.tk, kh_id)
    loi, f = {}, (request.form if request.method == "POST" else kh)
    if request.method == "POST":
        try:
            ho_so.sua_khach(conn, g.tk, kh_id, request.form)
            flash("Đã cập nhật thông tin khách thuê", "ok")
            return redirect(url_for("quan_ly.sua_khach", kh_id=kh_id))
        except LoiNhapLieu as e:
            loi = e.loi
            flash("Vui lòng kiểm tra lại các trường được đánh dấu", "loi")
    return render_template("ql_khach_thue_form.html", kh=kh, f=f, loi=loi)


@bp.route("/khach-thue")
@chi_quan_ly
def khach_thue():
    dk, ts = sql_toa(g.tk)
    ds = get_db().execute(f"""SELECT k.*, t.ten_dang_nhap, t.phai_doi_mat_khau,
            GROUP_CONCAT(CASE WHEN h.trang_thai='HieuLuc' THEN c.ma_can_ho END) AS can_dang_thue,
            MAX(CASE WHEN h.trang_thai='HieuLuc' THEN 1 ELSE 0 END) AS dang_thue
        FROM khach_thue k JOIN hop_dong h ON h.khach_thue_id=k.id JOIN can_ho c ON c.id=h.can_ho_id
        LEFT JOIN tai_khoan t ON t.khach_thue_id=k.id
        WHERE {dk} GROUP BY k.id ORDER BY dang_thue DESC, k.ma_khach""", ts).fetchall()
    return render_template("ql_khach_thue.html", ds=ds)


# ---------------------------------------------------------------- Hợp đồng
@bp.route("/hop-dong")
@chi_quan_ly
def hop_dong():
    loc = request.args.get("trang_thai", "")
    return render_template("ql_hop_dong_ds.html", ds=cho_thue.danh_sach_hop_dong(get_db(), g.tk, loc), loc=loc)


@bp.route("/hop-dong/<int:hd_id>")
@chi_quan_ly
def chi_tiet_hop_dong(hd_id, loi=None, f=None):
    conn = get_db()
    hd = cho_thue.xem_hop_dong(conn, g.tk, hd_id)
    yc = conn.execute("SELECT * FROM yeu_cau_thue WHERE id=?", (hd["yeu_cau_thue_id"],)).fetchone() if hd["yeu_cau_thue_id"] else None
    hoa_don = [r for r in finance.danh_sach_hoa_don(conn, g.tk) if r["ma_hop_dong"] == hd["ma_hop_dong"]]
    ket_thuc = conn.execute("""SELECT k.*, t.ten_dang_nhap FROM ket_thuc_hop_dong k JOIN tai_khoan t ON t.id=k.nguoi_xac_nhan
                               WHERE k.hop_dong_id=?""", (hd_id,)).fetchone()
    return render_template("ql_hop_dong_ct.html", hd=hd, yc=yc, hoa_don=hoa_don, loi=loi or {}, f=f or {},
                           quyet_toan=tra_phong.xem_quyet_toan(conn, hd_id), TINH_TRANG_KT=tra_phong.TINH_TRANG,
                           lich_su=cho_thue.lich_su_hop_dong(conn, hd_id), ket_thuc=ket_thuc,
                           nguoi_ky=conn.execute("SELECT ten_dang_nhap, ho_ten FROM tai_khoan WHERE id=?", (hd["nguoi_xac_nhan_ky"],)).fetchone()
                           if hd.get("nguoi_xac_nhan_ky") else None,
                           cong_no=sum(h["cong_no"] for h in hoa_don))


@bp.route("/hop-dong/<int:hd_id>/in")
@chi_quan_ly
def in_hop_dong(hd_id):
    hd = cho_thue.xem_hop_dong(get_db(), g.tk, hd_id)
    return render_template("hop_dong_in.html", hd=hd, quay_lai=url_for("quan_ly.chi_tiet_hop_dong", hd_id=hd_id))


@bp.route("/hop-dong/<int:hd_id>/xac-nhan-ky", methods=("POST",))
@chi_quan_ly
def xac_nhan_ky(hd_id):
    try:
        conn = get_db()
        kq = cho_thue.xac_nhan_da_ky(conn, g.tk, hd_id, request.form.get("ngay_ky", ""))
        if not kq["da_xac_nhan_truoc"]:
            tb_id = ho_so_thue.thong_bao_tai_khoan(conn, hd_id, kq["ten_dang_nhap"], bool(kq["mat_khau_tam"]),
                                                   lien_ket.ngoai("auth.dang_nhap"), nguoi_tao=g.tk["id"])
            if tb_id and kq["mat_khau_tam"]:
                g.setdefault("email_bo_sung", {})[tb_id] = f"Mật khẩu tạm: {kq['mat_khau_tam']}"
        if kq["da_xac_nhan_truoc"]:
            flash(f"Hợp đồng đã được xác nhận trước đó – không tạo thêm khách thuê hay tài khoản (tài khoản: {kq['ten_dang_nhap']}).", "tin")
        elif kq["mat_khau_tam"]:
            flash(f"Hợp đồng đã có hiệu lực. Đã cấp tài khoản khách thuê: {kq['ten_dang_nhap']} – mật khẩu tạm: {kq['mat_khau_tam']}. "
                  "Mật khẩu chỉ hiển thị một lần; khách phải đổi khi đăng nhập lần đầu.", "ok")
        else:
            flash(f"Hợp đồng đã có hiệu lực. Khách đã có tài khoản {kq['ten_dang_nhap']} – dùng lại tài khoản này.", "ok")
    except LoiNhapLieu as e:
        flash(next(iter(e.loi.values())), "loi")
    except LoiNghiepVu as e:
        flash(e.thong_diep, "loi")
    return redirect(url_for("quan_ly.chi_tiet_hop_dong", hd_id=hd_id))


@bp.route("/hop-dong/<int:hd_id>/ket-thuc", methods=("POST",))
@chi_quan_ly
def ket_thuc(hd_id):
    f = request.form
    try:
        cho_thue.ket_thuc_hop_dong(get_db(), g.tk, hd_id, f.get("ngay_thuc_te", ""), f.get("ly_do", ""),
                                   f.get("can_sua_chua") == "1", f.get("tien_coc_hoan", "0"))
        flash("Đã kết thúc hợp đồng. Căn hộ " + ("chuyển sang Bảo trì." if f.get("can_sua_chua") == "1" else "trở lại Trống."), "ok")
    except LoiNhapLieu as e:
        flash("Vui lòng kiểm tra lại biên bản kết thúc", "loi")
        return chi_tiet_hop_dong(hd_id, loi=e.loi, f=f), 400
    except LoiNghiepVu as e:
        flash(e.thong_diep, "loi")
    return redirect(url_for("quan_ly.chi_tiet_hop_dong", hd_id=hd_id))


@bp.route("/hop-dong/<int:hd_id>/tra-phong", methods=("GET", "POST"))
@chi_quan_ly
def tra_phong_form(hd_id):
    """UC-HD-05: biên bản kiểm tra + chốt chỉ số + quyết toán cọc. POST buoc=xem → tính thử; buoc=lap → ghi và bàn giao."""
    conn = get_db()
    kt = tra_phong.khoi_tao(conn, g.tk, hd_id)
    if kt["hop_dong"]["trang_thai"] != "HieuLuc":
        flash("Hợp đồng không còn hiệu lực – không lập quyết toán trả phòng.", "loi")
        return redirect(url_for("quan_ly.chi_tiet_hop_dong", hd_id=hd_id))
    f, qt, loi = request.form, None, {}
    if request.method == "POST":
        try:
            if f.get("buoc") == "lap":
                qt = tra_phong.lap_quyet_toan(conn, g.tk, hd_id, f)
                flash("Đã lập quyết toán trả phòng và kết thúc hợp đồng. "
                      + (f"Hoàn khách {qt['tien_hoan']:,} đ.".replace(",", ".") if qt["tien_hoan"] or not qt["khach_tra_them"]
                         else f"Khách cần trả thêm {qt['khach_tra_them']:,} đ.".replace(",", ".")), "ok")
                return redirect(url_for("quan_ly.chi_tiet_hop_dong", hd_id=hd_id))
            qt = tra_phong.tinh_quyet_toan(conn, g.tk, hd_id, f)
        except LoiNhapLieu as e:
            loi = e.loi
            flash("Vui lòng kiểm tra lại biên bản trả phòng", "loi")
        except LoiNghiepVu as e:
            flash(e.thong_diep, "loi")
    hang_muc = list(zip(f.getlist("hang_muc"), f.getlist("tinh_trang"), f.getlist("chi_phi"), f.getlist("ghi_chu_hm"))) \
        if request.method == "POST" else [(t, "Tot", "0", "") for t in tra_phong.HANG_MUC_MAU]
    return render_template("ql_tra_phong.html", kt=kt, hd=kt["hop_dong"], qt=qt, loi=loi, f=f, hang_muc=hang_muc,
                           TINH_TRANG_KT=tra_phong.TINH_TRANG), (400 if loi else 200)


@bp.route("/hop-dong/<int:hd_id>/gia-han", methods=("POST",))
@chi_quan_ly
def gia_han(hd_id):
    f = request.form
    try:
        cho_thue.gia_han(get_db(), g.tk, hd_id, f.get("den_ngay", ""), f.get("gia_thue"), f.get("ghi_chu", ""))
        flash("Đã gia hạn hợp đồng", "ok")
    except LoiNhapLieu as e:
        flash("; ".join(e.loi.values()), "loi")
    except LoiNghiepVu as e:
        flash(e.thong_diep, "loi")
    return redirect(url_for("quan_ly.chi_tiet_hop_dong", hd_id=hd_id))


# ---------------------------------------------------------------- Điện nước & dịch vụ
@bp.route("/dien-nuoc", endpoint="dien_nuoc")
@chi_quan_ly
def dien_nuoc_ds():
    ky = request.args.get("ky") or dien_nuoc.ky_hien_tai()
    try:
        ds = dien_nuoc.danh_sach(get_db(), g.tk, ky)
    except LoiNhapLieu:
        flash("Kỳ có dạng MM/YYYY", "loi")
        ky = dien_nuoc.ky_hien_tai()
        ds = dien_nuoc.danh_sach(get_db(), g.tk, ky)
    return render_template("ql_dien_nuoc.html", ds=ds, ky=ky)



@bp.route("/dien-nuoc/ghi", methods=("POST",))
@chi_quan_ly
def ghi_chi_so():
    f = request.form
    ky = f.get("ky", "")
    try:
        dnhd.ghi_chi_so(get_db(), g.tk, can_ho_id=f.get("can_ho_id", type=int) or 0, ky=ky,
                        dien_cu=f.get("dien_cu"), dien_moi=f.get("dien_moi"), nuoc_cu=f.get("nuoc_cu"), nuoc_moi=f.get("nuoc_moi"),
                        ngay_ghi=dien_nuoc.ngay_cuoi_ky(ky), ghi_chu=f.get("ghi_chu", ""),
                        xac_nhan_cung_cong_to=f.get("cung_cong_to") == "1", cho_phep_sua=True)
        flash("Đã lưu chỉ số", "ok")
    except LoiNghiepVu as e:
        flash(e.thong_diep, "loi")
    return redirect(url_for("quan_ly.dien_nuoc", ky=ky))


@bp.route("/dien-nuoc/lap-hoa-don", methods=("POST",))
@chi_quan_ly
def lap_hoa_don():
    f = request.form
    try:
        kq = dnhd.lap_hoa_don(get_db(), g.tk, hop_dong_id=f.get("hop_dong_id", type=int) or 0, ky=f.get("ky", ""),
                              ngay_lap=date.today().isoformat())
        flash(f"Đã lập hóa đơn {kq['ma_hoa_don']}", "ok")
        return redirect(url_for("finance.chi_tiet", hd_id=kq["id"]))
    except LoiNghiepVu as e:
        flash(e.thong_diep, "loi")
    return redirect(url_for("quan_ly.dien_nuoc", ky=f.get("ky", "")))


@bp.route("/dien-nuoc/don-gia", methods=("GET", "POST"))
@chi_quan_ly
def don_gia_ky():
    """Cấu hình đơn giá riêng cho hợp đồng/kỳ (khi khác đơn giá trong hợp đồng)."""
    conn = get_db()
    ky = request.values.get("ky") or dien_nuoc.ky_hien_tai()
    if request.method == "POST":
        f = request.form
        try:
            dnhd.ghi_cau_hinh_phi(conn, g.tk, hop_dong_id=f.get("hop_dong_id", type=int) or 0, ky=ky,
                                  don_gia_dien=f.get("don_gia_dien"), don_gia_nuoc=f.get("don_gia_nuoc"),
                                  phi_dich_vu=f.get("phi_dich_vu"))
            flash(f"Đã lưu đơn giá kỳ {ky}", "ok")
            return redirect(url_for("quan_ly.don_gia_ky", ky=ky))
        except LoiNghiepVu as e:
            flash(e.thong_diep, "loi")
    dk, ts = sql_toa(g.tk)
    hop_dong = conn.execute(f"""SELECT h.id, h.ma_hop_dong, c.ma_can_ho, h.trang_thai FROM hop_dong h JOIN can_ho c ON c.id=h.can_ho_id
                               WHERE {dk} AND h.trang_thai IN ('HieuLuc','DaKetThuc') ORDER BY h.trang_thai DESC, c.ma_can_ho""", ts).fetchall()
    cau_hinh = conn.execute(f"""SELECT p.*, h.ma_hop_dong, c.ma_can_ho, t.ten_dang_nhap FROM cau_hinh_phi_ky p
                               JOIN hop_dong h ON h.id=p.hop_dong_id JOIN can_ho c ON c.id=h.can_ho_id
                               JOIN tai_khoan t ON t.id=p.nguoi_xac_nhan WHERE {dk}
                               ORDER BY substr(p.ky,4)||substr(p.ky,1,2) DESC, c.ma_can_ho LIMIT 60""", ts).fetchall()
    return render_template("ql_don_gia_ky.html", ky=ky, hop_dong=hop_dong, cau_hinh=cau_hinh, f=request.form)


# ---------------------------------------------------------------- Chuyển khoản, dashboard
@bp.route("/chuyen-khoan/<int:bao_id>", methods=("POST",))
@chi_quan_ly
def xu_ly_chuyen_khoan(bao_id):
    f = request.form
    try:
        finance.xu_ly_chuyen_khoan(get_db(), g.tk, bao_id, f.get("ket_qua") == "dong_y", f.get("ly_do", ""))
        flash("Đã xác nhận – số đã trả của hóa đơn được cập nhật" if f.get("ket_qua") == "dong_y" else "Đã từ chối báo chuyển khoản", "ok")
    except LoiNghiepVu as e:
        flash(e.thong_diep, "loi")
    return redirect(request.form.get("tro_ve") if (request.form.get("tro_ve") or "").startswith("/") else url_for("finance.danh_sach"))


@bp.route("/dashboard")
@chi_quan_ly
def dashboard():
    a = request.args
    try:
        d = bao_cao.dashboard(get_db(), g.tk, a.get("toa", ""), a.get("ky", ""))
    except LoiNhapLieu:
        flash("Kỳ có dạng MM/YYYY", "loi")
        d = bao_cao.dashboard(get_db(), g.tk, a.get("toa", ""), "")
    return render_template("ql_dashboard.html", d=d)


@bp.route("/hop-dong/<int:hd_id>/pdf")
@chi_quan_ly
def pdf_hop_dong(hd_id):
    from .cong_khai import tra_pdf
    hd = ho_so_thue.kiem_tra_tai_pdf(get_db(), g.tk, hd_id)
    return tra_pdf(hd, request.args.get("tai") == "1")


@bp.route("/hop-dong/<int:hd_id>/thu-coc", methods=("POST",))
@chi_quan_ly
def thu_coc(hd_id):
    try:
        ho_so_thue.ghi_nhan_thu_coc(get_db(), g.tk, hd_id, request.form.get("ngay_thu_coc", ""))
        flash("Đã ghi nhận thu tiền cọc.", "ok")
    except LoiNhapLieu as e:
        flash(next(iter(e.loi.values())), "loi")
    except LoiNghiepVu as e:
        flash(e.thong_diep, "loi")
    return redirect(url_for("quan_ly.chi_tiet_hop_dong", hd_id=hd_id))


# ---------------------------------------------------------------- Hóa đơn tháng: tiền phòng + tiền điện
@bp.route("/hoa-don-thang", methods=("GET", "POST"))
@bp.route("/hoa-don-thang/<int:hoa_don_id>", methods=("GET", "POST"))
@chi_quan_ly
def hoa_don_thang_form(hoa_don_id=None):
    conn = get_db()
    ds_hd = hoa_don_thang.hop_dong_lap_duoc(conn, g.tk)
    loi, bang = {}, None
    nhap = None
    if hoa_don_id:
        from ..services.phan_quyen import kiem_tra_hoa_don
        nhap = dict(kiem_tra_hoa_don(conn, g.tk, hoa_don_id))
        if nhap["trang_thai_phat_hanh"] != "Nhap":
            return redirect(url_for("finance.chi_tiet", hd_id=hoa_don_id))
    if request.method == "POST":
        f = request.form.to_dict()
        try:
            if f.get("hanh_dong") == "luu":
                hid = hoa_don_thang.luu_nhap(conn, g.tk, f, hoa_don_id)
                flash("Đã lưu hóa đơn nháp. Kiểm tra lại rồi bấm Phát hành để gửi khách.", "ok")
                return redirect(url_for("finance.chi_tiet", hd_id=hid))
            bang = hoa_don_thang.xem_truoc(conn, g.tk, f)
        except LoiNhapLieu as e:
            loi = e.loi
            flash(e.thong_diep, "loi")
        except LoiNghiepVu as e:
            flash(e.thong_diep, "loi")
    else:
        if nhap:
            f = {"hop_dong_id": nhap["hop_dong_id"], "ky": nhap["ky"], "chi_so_dau": f"{nhap['chi_so_dien_dau']:g}",
                 "chi_so_cuoi": f"{nhap['chi_so_dien_cuoi']:g}", "don_gia_dien": nhap["don_gia_dien"], "han_thanh_toan": nhap["han_thanh_toan"]}
            if nhap.get("chi_so_nuoc_dau") is not None:
                f.update(chi_so_nuoc_dau=f"{nhap['chi_so_nuoc_dau']:g}", chi_so_nuoc_cuoi=f"{nhap['chi_so_nuoc_cuoi']:g}")
        else:
            f = {"ky": request.args.get("ky") or date.today().strftime("%m/%Y"), "hop_dong_id": request.args.get("hop_dong_id", ""),
                 "han_thanh_toan": hoa_don_thang.han_mac_dinh()}
            if f["hop_dong_id"]:
                try:
                    gy = hoa_don_thang.goi_y(conn, g.tk, int(f["hop_dong_id"]))
                    f["don_gia_dien"] = gy["don_gia_dien"]
                    if gy["chi_so_nuoc_dau"] is not None:
                        f["chi_so_nuoc_dau"] = f"{gy['chi_so_nuoc_dau']:g}"
                    if gy["chi_so_dau"] is not None:
                        f["chi_so_dau"] = f"{gy['chi_so_dau']:g}"
                        flash(f"Gợi ý chỉ số đầu kỳ = chỉ số cuối kỳ {gy['ky_truoc']} ({gy['chi_so_dau']:g}).", "tin")
                except (ValueError, LoiNghiepVu):
                    pass
    ky_chon = hoa_don_thang.chuan_ky(f.get("ky", "")) or ""
    co_nuoc = False
    if str(f.get("hop_dong_id") or "").isdigit():
        try:
            co_nuoc = hoa_don_thang.phi_hop_dong(cho_thue.xem_hop_dong(conn, g.tk, int(f["hop_dong_id"])))["nuoc"] > 0
        except (LoiNghiepVu, KhongCoQuyen):
            pass
    return render_template("ql_hoa_don_thang.html", ds_hd=ds_hd, f=f, loi=loi, bang=bang, nhap=nhap, co_nuoc=co_nuoc,
                           ky_input=f"{ky_chon[3:]}-{ky_chon[:2]}" if ky_chon else "")


@bp.route("/hoa-don-thang/<int:hoa_don_id>/phat-hanh", methods=("POST",))
@chi_quan_ly
def phat_hanh_hoa_don(hoa_don_id):
    try:
        moi = hoa_don_thang.phat_hanh(get_db(), g.tk, hoa_don_id, lien_ket=url_for("finance.chi_tiet", hd_id=hoa_don_id))
        flash("Đã phát hành hóa đơn và gửi thông báo trên cổng khách đang thuê." if moi else "Hóa đơn đã phát hành trước đó.", "ok")
    except LoiNghiepVu as e:
        flash(e.thong_diep, "loi")
    return redirect(url_for("finance.chi_tiet", hd_id=hoa_don_id))


@bp.route("/hoa-don-thang/<int:hoa_don_id>/xoa", methods=("POST",))
@chi_quan_ly
def xoa_hoa_don_nhap(hoa_don_id):
    try:
        hoa_don_thang.xoa_nhap(get_db(), g.tk, hoa_don_id)
        flash("Đã xóa hóa đơn nháp.", "ok")
    except LoiNghiepVu as e:
        flash(e.thong_diep, "loi")
        return redirect(url_for("finance.chi_tiet", hd_id=hoa_don_id))
    return redirect(url_for("finance.danh_sach"))
