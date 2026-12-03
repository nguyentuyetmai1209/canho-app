"""Xuất ảnh giao diện phục vụ báo cáo: render trang bằng test client (CSDL mẫu), chụp bằng Chrome/Edge headless."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

from app import create_app


def _tim_trinh_duyet() -> str:
    ung_vien = [
        os.environ.get("CHROME_BIN", ""),
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        shutil.which("google-chrome") or "",
        shutil.which("chromium") or "",
        shutil.which("msedge") or "",
    ]
    for p in ung_vien:
        if p and Path(p).exists():
            return p
    raise FileNotFoundError("Không tìm thấy Chrome hoặc Edge; đặt biến môi trường CHROME_BIN.")


CHROME = _tim_trinh_duyet()
OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
CSS_PATH = Path(__file__).resolve().parents[1] / "app/static/style.css"
CSS = CSS_PATH.as_uri()
app = create_app()

TRANG = [  # (tài khoản, đường dẫn, tên tệp, kích thước cửa sổ)
    (None, "/dang-nhap", "01_dang_nhap", (1280, 620)),
    ("ql01", "/", "02_trang_chu_quan_ly", (1280, 520)),
    ("ql01", "/hoa-don/", "03_ds_hoa_don_quan_ly", (1280, 620)),
    ("ql01", "/hoa-don/3", "04_hoa_don_ghi_nhan_thanh_toan", (1280, 1250)),
    ("ql01", "/hoa-don/bao-cao?ky=10/2026", "05_bao_cao_ky", (1280, 760)),
    ("ql01", "/sua-chua/", "06_ds_sua_chua_quan_ly", (1280, 640)),
    ("ql01", "/sua-chua/2", "07_tiep_nhan_yeu_cau", (1280, 1000)),
    ("kt01", "/sua-chua/1", "08_khach_xac_nhan_ket_qua", (1280, 1100)),
    ("kt02", "/sua-chua/moi", "09_khach_gui_yeu_cau", (1280, 900)),
    ("kt02", "/hoa-don/2", "10_khach_xem_hoa_don", (1280, 1050)),
    ("kt02", "/hoa-don/", "11_mobile_hoa_don_khach", (390, 900)),
    ("kt02", "/sua-chua/moi", "12_mobile_gui_yeu_cau", (390, 1100)),
    ("kt01", "/hoa-don/2", "13_khach_truy_cap_trai_quyen", (1280, 420)),
]
for ten_tk, url, ten, (w, h) in TRANG:
    c = app.test_client()
    if ten_tk:
        c.post("/dang-nhap", data={"ten_dang_nhap": ten_tk, "mat_khau": "Matkhau@123"})
    html = c.get(url).get_data(as_text=True).replace("/static/style.css", CSS)
    mobile = w < 600
    if mobile:  # giả lập màn hình điện thoại: áp dụng quy tắc @media (max-width: 600px) và khóa chiều rộng 390 px
        css = CSS_PATH.read_text(encoding="utf-8")
        khoi = css[css.index("@media (max-width: 600px) {") + len("@media (max-width: 600px) {"):css.index("@media print")].rstrip().rstrip("}")
        html = html.replace("</head>", f"<style>html,body{{width:{w}px;overflow:hidden}} {khoi}</style></head>")
    f = OUT / f"{ten}.html"; f.write_text(html, encoding="utf-8")
    png = OUT / (ten + ".png")
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=2",
                    f"--window-size={max(w, 800)},{h}", f"--screenshot={png}", f.as_uri()],
                   check=True, capture_output=True, timeout=60)
    from PIL import Image, ImageChops
    im = Image.open(png).convert("RGB")
    if mobile:
        im = im.crop((0, 0, w * 2, im.height))
    nen = Image.new("RGB", im.size, (245, 247, 251))
    bbox = ImageChops.difference(im, nen).getbbox()
    if bbox:
        im = im.crop((0, 0, im.width, min(im.height, bbox[3] + 30)))
    im.save(png)
    print("chụp", ten)
# Bản in hóa đơn (giao diện in)
c = app.test_client(); c.post("/dang-nhap", data={"ten_dang_nhap": "ql01", "mat_khau": "Matkhau@123"})
f = OUT / "14_ban_in_hoa_don.html"; f.write_text(c.get("/hoa-don/3").get_data(as_text=True).replace("/static/style.css", CSS), encoding="utf-8")
subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", f"--print-to-pdf={OUT / '14_ban_in_hoa_don.pdf'}", f.as_uri()],
               check=True, capture_output=True, timeout=60)
print("in", "14_ban_in_hoa_don.pdf")
