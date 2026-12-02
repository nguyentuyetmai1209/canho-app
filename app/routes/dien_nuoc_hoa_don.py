"""Giao diện QL: ghi chỉ số, cấu hình phí, lập hóa đơn (không sửa module cũ)."""
import hmac
import secrets
from datetime import date

from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for

from ..db import get_db
from ..services import LoiNghiepVu
from ..services.dien_nuoc_hoa_don import ghi_chi_so, ghi_cau_hinh_phi, lap_hoa_don
from ..services.phan_quyen import yeu_cau_quan_ly
from .auth import can_dang_nhap

bp = Blueprint('dien_nuoc_hoa_don', __name__)


def _csrf():
    if 'csrf_tai_chinh' not in session:
        session['csrf_tai_chinh'] = secrets.token_urlsafe(32)
    return session['csrf_tai_chinh']


def _kiem_tra_csrf():
    if not hmac.compare_digest(request.form.get('csrf_token', ''), _csrf()):
        raise LoiNghiepVu('Phiên nhập liệu không hợp lệ, vui lòng tải lại trang', 'CSRF')


def _can_ho(conn):
    return conn.execute('SELECT id,ma_can_ho FROM can_ho WHERE toa_nha=? ORDER BY ma_can_ho',
                        (g.tk['pham_vi'],)).fetchall()


def _hop_dong(conn):
    return conn.execute('''SELECT h.id, h.ma_hop_dong, c.ma_can_ho
        FROM hop_dong h JOIN can_ho c ON c.id=h.can_ho_id
        WHERE c.toa_nha=? AND h.trang_thai!='Nhap'
        ORDER BY c.ma_can_ho, h.id''', (g.tk['pham_vi'],)).fetchall()


@bp.route('/dien-nuoc', methods=('GET', 'POST'))
@can_dang_nhap
def dien_nuoc():
    yeu_cau_quan_ly(g.tk)
    conn = get_db()
    if request.method == 'POST':
        f = request.form
        try:
            _kiem_tra_csrf()
            ghi_chi_so(conn, g.tk, can_ho_id=f.get('can_ho_id'), ky=f.get('ky'),
                        dien_cu=f.get('dien_cu'), dien_moi=f.get('dien_moi'),
                        nuoc_cu=f.get('nuoc_cu'), nuoc_moi=f.get('nuoc_moi'),
                        ngay_ghi=f.get('ngay_ghi'), ghi_chu=f.get('ghi_chu', ''),
                        xac_nhan_cung_cong_to=f.get('xac_nhan_cung_cong_to') == '1')
            flash('Đã lưu chỉ số điện nước', 'ok')
            return redirect(url_for('.dien_nuoc'))
        except (LoiNghiepVu, ValueError, TypeError) as e:
            flash(str(e), 'loi')
    bang = conn.execute('''SELECT cs.*, c.ma_can_ho FROM chi_so_dien_nuoc cs
        JOIN can_ho c ON c.id=cs.can_ho_id WHERE c.toa_nha=?
        ORDER BY substr(cs.ky,4,4) DESC, substr(cs.ky,1,2) DESC, c.ma_can_ho LIMIT 50''',
        (g.tk['pham_vi'],)).fetchall() if _co_bang(conn,'chi_so_dien_nuoc') else []
    return render_template('dien_nuoc_nhap.html', can_ho=_can_ho(conn), bang=bang,
                           hom_nay=date.today().isoformat(), csrf_token=_csrf())


@bp.route('/cau-hinh-phi', methods=('GET', 'POST'))
@can_dang_nhap
def cau_hinh_phi():
    yeu_cau_quan_ly(g.tk)
    conn = get_db()
    if request.method == 'POST':
        f = request.form
        try:
            _kiem_tra_csrf()
            ghi_cau_hinh_phi(conn, g.tk, hop_dong_id=f.get('hop_dong_id'), ky=f.get('ky'),
                              don_gia_dien=f.get('don_gia_dien'), don_gia_nuoc=f.get('don_gia_nuoc'),
                              phi_dich_vu=f.get('phi_dich_vu'))
            flash('Đã lưu cấu hình phí theo hợp đồng/kỳ', 'ok')
            return redirect(url_for('.cau_hinh_phi'))
        except (LoiNghiepVu, ValueError, TypeError) as e:
            flash(str(e), 'loi')
    return render_template('cau_hinh_phi_nhap.html', hop_dong=_hop_dong(conn), csrf_token=_csrf())


@bp.route('/hoa-don/lap', methods=('GET', 'POST'))
@can_dang_nhap
def lap():
    yeu_cau_quan_ly(g.tk)
    conn = get_db()
    if request.method == 'POST':
        try:
            _kiem_tra_csrf()
            result = lap_hoa_don(conn, g.tk, hop_dong_id=int(request.form.get('hop_dong_id', '')),
                                ky=request.form.get('ky'), ngay_lap=request.form.get('ngay_lap'))
            flash('Đã lập hóa đơn: ' + result['ma_hoa_don'], 'ok')
            return redirect(url_for('finance.chi_tiet', hd_id=result['id']))
        except (LoiNghiepVu, ValueError, TypeError) as e:
            flash(str(e), 'loi')
    return render_template('hoa_don_lap.html', hop_dong=_hop_dong(conn),
                           hom_nay=date.today().isoformat(), csrf_token=_csrf())


def _co_bang(conn, ten):
    return conn.execute('SELECT 1 FROM sqlite_master WHERE type="table" AND name=?', (ten,)).fetchone() is not None
