"""Kiểm thử bổ sung của Thanh; không thay thế bộ test của nhóm."""
import re


def test_csrf_login_thieu_token(client):
    assert client.post('/dang-nhap', data={'ten_dang_nhap': 'ql01'}, without_csrf=True).status_code == 400


def test_csrf_token_sai(client):
    client.get('/dang-nhap')
    assert client.post('/dang-nhap', data={'csrf_token': 'sai'}).status_code == 400


def test_csrf_form_thuc_te(client):
    from app.db import MAT_KHAU_MAU
    html = client.get('/dang-nhap').get_data(as_text=True)
    token = re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)
    r = client.post('/dang-nhap', data={'ten_dang_nhap': 'ql01', 'mat_khau': MAT_KHAU_MAU, 'csrf_token': token}, without_csrf=True)
    assert r.status_code == 302
    with client.session_transaction() as sess:
        assert sess.permanent and 'tk_id' in sess and 'csrf_token' not in sess


def test_csrf_thanh_toan(login, client, hd, conn):
    login('ql01')
    h = hd('HDN-202610-101')
    before = conn.execute('SELECT COUNT(*) FROM thanh_toan WHERE hoa_don_id=?', (h,)).fetchone()[0]
    r = client.post(f'/hoa-don/{h}/thanh-toan', data={'so_tien':'100000','ngay':'2026-11-09','phuong_thuc':'TienMat'}, without_csrf=True)
    assert r.status_code == 400
    assert conn.execute('SELECT COUNT(*) FROM thanh_toan WHERE hoa_don_id=?', (h,)).fetchone()[0] == before


def test_chuyen_huong_khong_an_toan():
    from app.routes.auth import dich_an_toan
    for path in ('//example.com', '/%2fexample.com', '/%5cexample.com', 'https://example.com'):
        assert not dich_an_toan(path)
    assert dich_an_toan('/hoa-don/')


def test_cache_va_cookie(login, client):
    r = login('ql01')
    cookie = r.headers.get('Set-Cookie', '')
    assert 'HttpOnly' in cookie and 'SameSite=Lax' in cookie
    assert client.get('/').headers['Cache-Control'] == 'no-store'


def test_khoa_tai_khoan_dang_dang_nhap(login, client, conn):
    login('kt01')
    conn.execute("UPDATE tai_khoan SET trang_thai=0 WHERE ten_dang_nhap='kt01'")
    assert client.get('/hoa-don/').status_code == 302
