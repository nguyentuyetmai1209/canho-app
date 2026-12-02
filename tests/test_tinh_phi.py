"""Các bài kiểm thử phần lõi tính phí theo Pha 1, Pha 2, QD-01..QD-05."""
import importlib.util
from pathlib import Path
import pytest

p = Path(__file__).resolve().parents[1] / 'app' / 'services' / 'tinh_phi.py'
spec = importlib.util.spec_from_file_location('tinh_phi', p)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
tinh_phi_ky = module.tinh_phi_ky
LoiTinhPhi = module.LoiTinhPhi


def du_lieu_mau():
    return dict(ky='10/2026', tu_ngay='2026-10-01', den_ngay='2026-10-31',
                dien_cu='4179', dien_moi='4209', nuoc_cu='162', nuoc_moi='163',
                don_gia_dien='4000', don_gia_nuoc='30000', gia_thue='2500000',
                phi_dich_vu='300000')


def test_mau_bang_thu_tien_2950000():
    kq = tinh_phi_ky(**du_lieu_mau())
    assert kq['dien_tieu_thu'] == '30'
    assert kq['nuoc_tieu_thu'] == '1'
    assert kq['khoan'] == {'TienThue': 2_500_000, 'Dien': 120_000,
                           'Nuoc': 30_000, 'DichVuKhac': 300_000}
    assert kq['tong_tien'] == 2_950_000


def test_tien_thue_le_thang_15_tren_30_ngay():
    x = du_lieu_mau() | {'ky':'04/2026', 'tu_ngay':'2026-04-16',
                            'den_ngay':'2026-04-30'}
    r = tinh_phi_ky(**x)
    assert r['so_ngay_thue'] == 15 and r['so_ngay_thang'] == 30
    assert r['khoan']['TienThue'] == 1_250_000
    assert r['khoan']['DichVuKhac'] == 150_000
    assert r['khoan']['Dien'] == 120_000
    assert r['tong_tien'] == 1_550_000


def test_lam_tron_half_up_tung_khoan():
    x = du_lieu_mau() | {'ky':'04/2026', 'tu_ngay':'2026-04-01',
                            'den_ngay':'2026-04-15', 'gia_thue':'101',
                            'phi_dich_vu':'3', 'dien_moi':'4179', 'nuoc_moi':'162'}
    r = tinh_phi_ky(**x)
    assert r['khoan']['TienThue'] == 51  # 101 * 15 / 30 = 50.5 -> 51
    assert r['khoan']['DichVuKhac'] == 2  # 3 * 15 / 30 = 1.5 -> 2
    assert r['tong_tien'] == 53


@pytest.mark.parametrize('field,bad', [
    ('dien_moi', '4170'), ('nuoc_moi', '161'), ('dien_cu', '-1'),
    ('dien_moi', ''), ('dien_moi', 'abc'), ('dien_moi', '1e6'),
    ('nuoc_moi', None), ('don_gia_dien', '-100'),
    ('don_gia_nuoc', '25000.5'), ('gia_thue', '0'),
    ('ky', '13/2026'), ('ky', '10-2026'),
    ('tu_ngay', '2026-09-30'), ('den_ngay', '2026-11-01'),
    ('tu_ngay', '2026-10-32')
])
def test_du_lieu_sai_khong_duoc_tinh(field, bad):
    x = du_lieu_mau()
    x[field] = bad
    with pytest.raises(LoiTinhPhi):
        tinh_phi_ky(**x)


def test_chi_so_bang_nhau_hop_le():
    x = du_lieu_mau() | {'dien_moi':'4179', 'nuoc_moi':'162'}
    r = tinh_phi_ky(**x)
    assert r['khoan']['Dien'] == 0 and r['khoan']['Nuoc'] == 0
