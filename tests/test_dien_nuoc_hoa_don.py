"""BĂ i kiá»ƒm tra service trĂªn CSDL demo má»›i vĂ  MIG-001 cá»§a Äá»©c.

Cháº¡y trong repo gá»‘c sau khi bá»• sung file theo README. KhĂ´ng Ä‘á»¥ng DB tháº­t.
"""
from pathlib import Path

import pytest

from app.services import KhongCoQuyen, LoiNghiepVu
from app.services import dien_nuoc_hoa_don as S


@pytest.fixture
def migrated_conn(conn):
    truoc = conn.execute('SELECT COUNT(*) FROM hoa_don').fetchone()[0]
    migration = Path(__file__).resolve().parents[1] / 'migrations' / 'MIG_001_thiet_ke_chot_v1.sql'
    conn.executescript(migration.read_text(encoding='utf-8'))
    assert conn.execute('SELECT COUNT(*) FROM hoa_don').fetchone()[0] == truoc
    return conn


def chi_so(migrated_conn, tk, *, ma_can_ho='CH-302', ky='11/2026',
           dien_cu='100', dien_moi='130', nuoc_cu='20', nuoc_moi='21',
           ngay_ghi='2026-11-30', ghi_chu='Chá»‰ sá»‘ bĂ n giao ká»³ Ä‘áº§u', quyen='ql02'):
    canho = migrated_conn.execute('SELECT id FROM can_ho WHERE ma_can_ho=?', (ma_can_ho,)).fetchone()[0]
    return S.ghi_chi_so(migrated_conn, tk(quyen), can_ho_id=canho, ky=ky,
                        dien_cu=dien_cu, dien_moi=dien_moi, nuoc_cu=nuoc_cu, nuoc_moi=nuoc_moi,
                        ngay_ghi=ngay_ghi, ghi_chu=ghi_chu, xac_nhan_cung_cong_to=True)


def phi(migrated_conn, tk, *, ma_hop_dong='HD-2026-06', ky='11/2026', quyen='ql02'):
    hop = migrated_conn.execute('SELECT id FROM hop_dong WHERE ma_hop_dong=?', (ma_hop_dong,)).fetchone()[0]
    return S.ghi_cau_hinh_phi(migrated_conn, tk(quyen), hop_dong_id=hop, ky=ky,
                               don_gia_dien=4000, don_gia_nuoc=30000, phi_dich_vu=100000)


def hop_id(conn, ma='HD-2026-06'):
    return conn.execute('SELECT id FROM hop_dong WHERE ma_hop_dong=?', (ma,)).fetchone()[0]


def test_migration_khong_mat_hoa_don_cu(migrated_conn):
    assert migrated_conn.execute('SELECT COUNT(*) FROM hoa_don').fetchone()[0] == 6
    assert migrated_conn.execute('SELECT COUNT(*) FROM nguon_lap_hoa_don').fetchone()[0] == 0


def test_ghi_chi_so_va_cau_hinh_phi(migrated_conn, tk):
    assert chi_so(migrated_conn, tk) > 0
    assert phi(migrated_conn, tk) > 0
    row = migrated_conn.execute("SELECT dien_moi,nuoc_moi FROM chi_so_dien_nuoc WHERE ky='11/2026'").fetchone()
    assert (row[0], row[1]) == (130, 21)


def test_ky_dau_phai_co_chu_thich(migrated_conn, tk):
    with pytest.raises(LoiNghiepVu, match='Ká»³ Ä‘áº§u'):
        chi_so(migrated_conn, tk, ghi_chu='')
    assert migrated_conn.execute('SELECT COUNT(*) FROM chi_so_dien_nuoc').fetchone()[0] == 0


def test_chi_so_moi_khong_duoc_nho_hon_cu(migrated_conn, tk):
    with pytest.raises(LoiNghiepVu, match='nhá» hÆ¡n'):
        chi_so(migrated_conn, tk, dien_moi='99')


def test_chi_so_khong_duoc_trung(migrated_conn, tk):
    chi_so(migrated_conn, tk)
    with pytest.raises(LoiNghiepVu, match='ÄĂ£ cĂ³'):
        chi_so(migrated_conn, tk)
    assert migrated_conn.execute('SELECT COUNT(*) FROM chi_so_dien_nuoc').fetchone()[0] == 1


def test_noi_tiep_chi_so_ky_lien_ke(migrated_conn, tk):
    chi_so(migrated_conn, tk, ky='10/2026', ngay_ghi='2026-10-31')
    with pytest.raises(LoiNghiepVu, match='ká»³ trÆ°á»›c'):
        chi_so(migrated_conn, tk, dien_cu='101')
    chi_so(migrated_conn, tk, ghi_chu='', dien_cu='130', dien_moi='160', nuoc_cu='21', nuoc_moi='22')
    assert migrated_conn.execute('SELECT COUNT(*) FROM chi_so_dien_nuoc').fetchone()[0] == 2


def test_thieu_ky_truoc_chang_lap_hoa_don_tu_dong(migrated_conn, tk):
    chi_so(migrated_conn, tk, ky='10/2026', ngay_ghi='2026-10-31')
    with pytest.raises(LoiNghiepVu, match='Thiáº¿u chá»‰ sá»‘'):
        chi_so(migrated_conn, tk, ky='12/2026', ngay_ghi='2026-12-31')


def test_pham_vi_va_quyen(migrated_conn, tk):
    with pytest.raises(KhongCoQuyen):
        chi_so(migrated_conn, tk, quyen='ql01')
    with pytest.raises(KhongCoQuyen):
        chi_so(migrated_conn, tk, quyen='kt06')
    with pytest.raises(KhongCoQuyen):
        phi(migrated_conn, tk, quyen='ql01')


def test_lap_hoa_don_tu_dong_rollback_khi_thieu_du_lieu(migrated_conn, tk):
    with pytest.raises(LoiNghiepVu, match='ChÆ°a Ä‘á»§'):
        S.lap_hoa_don(migrated_conn, tk('ql02'), hop_dong_id=hop_id(migrated_conn),
                       ky='11/2026', ngay_lap='2026-12-01')
    assert migrated_conn.execute('SELECT COUNT(*) FROM hoa_don').fetchone()[0] == 6


def test_lap_hoa_don_4_dong_tong_khop_va_nguon(migrated_conn, tk):
    chi_so(migrated_conn, tk)
    phi(migrated_conn, tk)
    res = S.lap_hoa_don(migrated_conn, tk('ql02'), hop_dong_id=hop_id(migrated_conn),
                        ky='11/2026', ngay_lap='2026-12-01')
    assert res['tong_tien'] == 3_850_000  # 3.6m + 120k + 30k + 100k
    dong = migrated_conn.execute('SELECT SUM(thanh_tien),COUNT(*) FROM chi_tiet_hoa_don WHERE hoa_don_id=?',
                                  (res['id'],)).fetchone()
    assert (dong[0], dong[1]) == (3_850_000, 4)
    assert migrated_conn.execute('SELECT COUNT(*) FROM nguon_lap_hoa_don WHERE hoa_don_id=?',
                                 (res['id'],)).fetchone()[0] == 1
    assert migrated_conn.execute('SELECT trang_thai FROM hoa_don WHERE id=?', (res['id'],)).fetchone()[0] == 'ChuaThanhToan'
    with pytest.raises(LoiNghiepVu, match='Ä‘Ă£ cĂ³ hĂ³a Ä‘Æ¡n'):
        S.lap_hoa_don(migrated_conn, tk('ql02'), hop_dong_id=hop_id(migrated_conn),
                       ky='11/2026', ngay_lap='2026-12-01')
    assert migrated_conn.execute('SELECT COUNT(*) FROM hoa_don').fetchone()[0] == 7


def test_hoa_don_da_phat_hanh_khoa_nguon(migrated_conn, tk):
    chi_so(migrated_conn, tk)
    phi(migrated_conn, tk)
    res = S.lap_hoa_don(migrated_conn, tk('ql02'), hop_dong_id=hop_id(migrated_conn),
                        ky='11/2026', ngay_lap='2026-12-01')
    import sqlite3
    with pytest.raises(sqlite3.IntegrityError):
        migrated_conn.execute('UPDATE chi_so_dien_nuoc SET dien_moi=150 WHERE can_ho_id=6')
    with pytest.raises(sqlite3.IntegrityError):
        migrated_conn.execute('DELETE FROM hoa_don WHERE id=?', (res['id'],))


def test_chua_duoc_lap_truoc_ngay_dau_thang_sau(migrated_conn, tk):
    with pytest.raises(LoiNghiepVu, match='thĂ¡ng sau'):
        S.lap_hoa_don(migrated_conn, tk('ql02'), hop_dong_id=hop_id(migrated_conn),
                       ky='11/2026', ngay_lap='2026-11-30')


def test_cau_hinh_phi_khong_trung(migrated_conn, tk):
    phi(migrated_conn, tk)
    with pytest.raises(LoiNghiepVu, match='ÄĂ£ cĂ³ cáº¥u hĂ¬nh'):
        phi(migrated_conn, tk)
    assert migrated_conn.execute('SELECT COUNT(*) FROM cau_hinh_phi_ky').fetchone()[0] == 1


def test_block_khi_2_hop_dong_cho_cung_can_ho_trong_ky(migrated_conn, tk):
    chi_so(migrated_conn, tk)
    phi(migrated_conn, tk)
    # Má»™t há»£p Ä‘á»“ng lá»‹ch sá»­ khĂ¡c cÅ©ng giao thĂ¡ng 11 -> khĂ´ng tá»± tĂ¡ch má»™t bá»™ chá»‰ sá»‘.
    migrated_conn.execute("""INSERT INTO hop_dong
      (ma_hop_dong,can_ho_id,khach_thue_id,ngay_lap,ngay_bat_dau,ngay_ket_thuc,
       gia_thue,tien_coc,han_thanh_toan,trang_thai)
       VALUES ('HD-KY-TRUNG',6,7,'2026-11-01','2026-11-01','2026-11-15',
               3000000,0,5,'DaKetThuc')""")
    with pytest.raises(LoiNghiepVu, match='nhiá»u há»£p Ä‘á»“ng'):
        S.lap_hoa_don(migrated_conn, tk('ql02'), hop_dong_id=hop_id(migrated_conn),
                       ky='11/2026', ngay_lap='2026-12-01')
