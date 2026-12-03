"""Du lieu gia lap cho bo kiem tra v1.0. Khong phai du lieu khao sat."""
import sqlite3
import unittest

class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(':memory:', isolation_level=None)
        self.c.execute('PRAGMA foreign_keys=ON')
        self.c.executescript(SCHEMA.read_text(encoding='utf-8'))
        self.c.executescript("""
        INSERT INTO khach_thue VALUES(1,'KT-QA-01','Khach gia lap','2000-01-01','GIAYTO-DEMO','0900000000',NULL,'Dia chi gia lap');
        INSERT INTO can_ho VALUES(1,'CH-QA-01','101','A',1,25,3000000,'Trong');
        INSERT INTO can_ho VALUES(2,'CH-QA-02','102','A',1,25,3000000,'Trong');
        INSERT INTO tai_khoan VALUES(1,'ql_qa','HASH-DEMO','QuanLy',1,NULL,'A');
        INSERT INTO hop_dong VALUES(1,'HD-QA-01',1,1,'2026-01-01','2026-01-01','2026-12-31',3000000,0,5,'Nhap');
        INSERT INTO hoa_don VALUES(1,'HDN-QA-01',1,'10/2026','2026-11-01','2026-11-05',3000000,'ChuaThanhToan');
        INSERT INTO chi_tiet_hoa_don VALUES(1,1,'TienThue',1,3000000,3000000);
        INSERT INTO thanh_toan VALUES(1,1,'2026-11-02',1000000,'TienMat',NULL,1,'2026-11-02T10:00:00');
        INSERT INTO yeu_cau_sua_chua(id,ma_yeu_cau,can_ho_id,khach_thue_id,tieu_de,noi_dung,nguon_tiep_nhan,nguoi_tao,ngay_gui)
          VALUES(1,'YC-QA-01',1,1,'Su co gia lap','Noi dung su co gia lap','DienThoai',1,'2026-11-02T10:00:00');
        INSERT INTO anh_dinh_kem VALUES(1,1,'anh-gia-lap.png','SuCo');
        INSERT INTO lich_su_xu_ly VALUES(1,1,'2026-11-02T10:00:00',NULL,'ChoTiepNhan','Du lieu thu',1);
        """)

    def tearDown(self):
        self.c.close()

    def test_foreign_keys_enabled(self):
        self.assertEqual(self.c.execute('PRAGMA foreign_keys').fetchone()[0], 1)
