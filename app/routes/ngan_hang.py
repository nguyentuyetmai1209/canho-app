"""Webhook ngân hàng: dịch vụ đọc biến động số dư (SePay – sepay.vn, định dạng tương thích) gọi vào khi có tiền chuyển đến.
Có tiền cọc khớp nội dung → hệ thống tự ghi nhận đã cọc, giữ phòng và email mời khách điền thông tin hợp đồng."""
import hmac
import logging

from flask import Blueprint, abort, current_app, jsonify, request

from .. import lien_ket
from ..db import get_db
from ..services import ho_so_thue

bp = Blueprint("ngan_hang", __name__)
log = logging.getLogger(__name__)


def _khoa_hop_le() -> bool:
    khoa = current_app.config.get("NGAN_HANG_WEBHOOK_KEY") or ""
    if not khoa:
        abort(404)                                        # chưa cấu hình → coi như không có đường dẫn này
    gui = request.headers.get("Authorization", "")
    for tien_to in ("Apikey ", "Bearer "):
        if gui.startswith(tien_to):
            gui = gui[len(tien_to):]
    return hmac.compare_digest(gui.strip().encode(), khoa.encode())


@bp.route("/webhook/ngan-hang", methods=("POST",))
def nhan_giao_dich():
    if not _khoa_hop_le():
        return jsonify(success=False, message="Sai khóa API"), 401
    d = request.get_json(silent=True) or {}
    if (d.get("transferType") or "in") != "in":
        return jsonify(success=True, message="Bỏ qua tiền ra")
    stk = current_app.config.get("BANK_ACCOUNT")
    if stk and d.get("accountNumber") and str(d["accountNumber"]) != str(stk):
        return jsonify(success=True, message="Không phải tài khoản nhận cọc")
    try:
        so_tien = int(d.get("transferAmount") or 0)
    except (TypeError, ValueError):
        return jsonify(success=False, message="Số tiền không hợp lệ"), 400
    ma_gd = str(d.get("referenceCode") or d.get("id") or "")
    noi_dung = f"{d.get('content') or ''} {d.get('description') or ''}"
    kq = ho_so_thue.tu_dong_nhan_coc(get_db(), ma_gd, so_tien, noi_dung,
                                     duong_dan_ho_so=lambda ma: lien_ket.ngoai("cong_khai.ho_so", ma=ma))
    log.info("Webhook ngân hàng %s: %s", ma_gd, kq)
    return jsonify(success=True, **kq)        # luôn 200 để dịch vụ không gửi lặp; giao dịch không khớp quản lý xử lý tay
