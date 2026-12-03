"""Đường dẫn tuyệt đối gửi cho khách (email, thông báo).

Khi chạy trên máy cá nhân, request.host_url là http://localhost:5050 – điện thoại không mở được. Đặt URL_CONG_KHAI
(instance/config.py hoặc biến môi trường CANHO_URL_CONG_KHAI) = địa chỉ công khai, ví dụ đường hầm ngrok
https://ten.ngrok-free.app hoặc tên miền khi triển khai, để mọi link gửi đi đều mở được từ thiết bị bất kỳ, mạng bất kỳ.
"""
from flask import current_app, request, url_for


def goc_url() -> str:
    return (current_app.config.get("URL_CONG_KHAI") or request.host_url).rstrip("/") + "/"


def ngoai(endpoint: str, **kw) -> str:
    return goc_url().rstrip("/") + url_for(endpoint, **kw)
