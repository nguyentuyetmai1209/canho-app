import argparse
from datetime import date
from decimal import Decimal
import importlib.util
import io
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

import quy_tac_tham_chieu_v1 as Q
from apply_design_copy import apply_copy


class Rules(unittest.TestCase):
    def example(self,**kw):
        data=dict(ky='10/2026',start='2026-01-01',end='2026-12-31',rent=4500000,fee=200000,electric_old=1200,electric_new=1350,water_old=80,water_new=88,electric_price=3800,water_price=25000)
        data.update(kw);return Q.lap_hoa_don(**data)
    def test_full_month(self):
        """TC-Q01: full-month invoice matches the sample 5,470,000 VND."""
        self.assertEqual(self.example()['tong_tien'],5470000)
    def test_round_half_up(self):
        """TC-Q02: 0.5 rounds to 1 dong, not banker's rounding."""
        self.assertEqual(Q.lam_tron('0.5'),1);self.assertEqual(Q.lam_tron('2.5'),3)
    def test_decimal_meter(self):
        """TC-Q03: decimal readings are multiplied with Decimal."""
        self.assertEqual(self.example(electric_old='1.1',electric_new='1.2',electric_price=5)['cac_khoan']['Dien'],1)
    def test_entry_partial_month(self):
        """TC-Q04: October 16-31 is 16 of 31 days for rent and fixed fee."""
        x=self.example(start='2026-10-16',rent=3100000,fee=310000)
        self.assertEqual(x['so_ngay_thue'],16);self.assertEqual(x['cac_khoan']['TienThue'],1600000);self.assertEqual(x['cac_khoan']['DichVuKhac'],160000)
    def test_exit_partial_month(self):
        """TC-Q05: actual end date limits billable days, not utility quantity."""
        x=self.example(closed_end='2026-10-10',rent=3100000)
        self.assertEqual(x['so_ngay_thue'],10);self.assertEqual(x['cac_khoan']['TienThue'],1000000);self.assertEqual(x['cac_khoan']['Dien'],570000)
    def test_leap_february(self):
        """TC-Q06: leap-year month contains 29 days."""
        x=self.example(ky='02/2028',start='2028-01-01',end='2028-12-31')
        self.assertEqual(x['so_ngay_thang'],29)
    def test_due_date_clamp(self):
        """TC-Q07: day 31 due-date is clamped to February's last day."""
        x=self.example(ky='01/2027',start='2027-01-01',end='2027-12-31',payday=31)
        self.assertEqual(x['han_thanh_toan'],'2027-02-28')
    def test_invalid_calendar_date(self):
        """TC-Q08: a nonexistent calendar date is rejected."""
        with self.assertRaises(Q.RuleError):Q.ngay('2026-02-30')
    def test_invalid_period(self):
        """TC-Q09: invalid or unpadded month is rejected."""
        for x in ['00/2026','13/2026','1/2026','10/0000']:
            with self.subTest(x=x),self.assertRaises(Q.RuleError):Q.ky_thang(x)
    def test_non_integer_money(self):
        """TC-Q10: fractional amounts cannot be entered as dong prices."""
        with self.assertRaises(Q.RuleError):self.example(rent='3000000.5')
    def test_non_finite_meter(self):
        """TC-Q11: NaN, infinity, None and negative readings are rejected."""
        for x in ['NaN','Infinity',None,-1]:
            with self.subTest(x=x),self.assertRaises(Q.RuleError):self.example(electric_new=x)
    def test_decreasing_meter(self):
        """TC-Q12: a decreasing meter reading is blocked without guessing a reset."""
        with self.assertRaises(Q.RuleError):self.example(electric_new=1100)
    def test_missing_reading(self):
        """TC-Q13: missing initial readings are not silently filled with zero."""
        with self.assertRaises(Q.RuleError):self.example(water_old=None)
    def test_outside_period(self):
        """TC-Q14: no occupancy in month means no invoice."""
        with self.assertRaises(Q.RuleError):self.example(start='2026-11-01')
    def test_turnover_blocked(self):
        """TC-Q15: same-month tenant turnover is explicitly outside automatic v1 billing."""
        with self.assertRaises(Q.RuleError):self.example(contracts_in_month=2)
    def test_activation_future(self):
        """TC-Q16: future draft cannot be activated before its start date."""
        with self.assertRaises(Q.RuleError):Q.kich_hoat('2027-01-01','2027-12-31','2026-12-02','Trong',0)
    def test_activation_success(self):
        """TC-Q17: activation changes the contract and apartment states together."""
        self.assertEqual(Q.kich_hoat('2026-01-01','2026-12-31','2026-12-02','Trong',0),('HieuLuc','DangThue'))
    def test_activation_unavailable(self):
        """TC-Q18: unavailable apartment or existing active contract blocks activation."""
        for status,count in [('DangSuaChua',0),('DangThue',1),('Trong',1)]:
            with self.subTest(status=status),self.assertRaises(Q.RuleError):Q.kich_hoat('2026-01-01','2026-12-31','2026-12-02',status,count)
    def test_extension(self):
        """TC-Q19: extend only an active, not-yet-expired contract to a later date."""
        self.assertEqual(Q.gia_han('HieuLuc','2026-12-31','2027-12-31','2026-12-02'),'2027-12-31')
        with self.assertRaises(Q.RuleError):Q.gia_han('DaKetThuc','2026-12-31','2027-12-31','2026-12-02')
    def test_end_and_repair(self):
        """TC-Q20: ending with maintenance returns the apartment to repair state."""
        self.assertEqual(Q.ket_thuc('HieuLuc','2026-01-01','2026-12-31','2026-12-02','2026-12-02',True),('DaKetThuc','DangSuaChua'))
    def test_end_future_date(self):
        """TC-Q21: actual termination date cannot be in the future."""
        with self.assertRaises(Q.RuleError):Q.ket_thuc('HieuLuc','2026-01-01','2026-12-31','2026-12-03','2026-12-02')
    def test_payment_sample(self):
        """TC-Q22: 3,000,000 invoice less 1,000,000 and 500,000 leaves 1,500,000."""
        a=Q.thanh_toan(3000000,0,1000000);b=Q.thanh_toan(3000000,a['thuc_thu'],500000)
        self.assertEqual(b['cong_no'],1500000)
    def test_overpayment(self):
        """TC-Q23: 600,000 payment against 500,000 debt is rejected."""
        with self.assertRaises(Q.RuleError):Q.thanh_toan(3000000,2500000,600000)
    def test_report(self):
        """TC-Q24: sample totals reconcile by invoice period."""
        sample=[(5470000,5470000),(3000000,1500000),(4500000,4500000),(6550000,0),(4830400,4500000)]
        self.assertEqual(Q.bao_cao([dict(tong_tien=a,da_thu=b) for a,b in sample]),dict(phai_thu=24350400,thuc_thu=15970000,cong_no=8380400))


class FinalDatabase(unittest.TestCase):
    def setUp(self):
        self.fixture=OLD.DatabaseTests('test_foreign_keys_enabled');self.fixture.setUp();self.c=self.fixture.c
        self.columns={r[0]:[x[1] for x in self.c.execute(f'PRAGMA table_info({r[0]})')] for r in self.c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
        self.before=self.snapshot()
        self.c.executescript(MIGRATION.read_text(encoding='utf-8'))
    def tearDown(self):self.fixture.tearDown()
    def snapshot(self):
        result={}
        for table,cols in self.columns.items():
            names=','.join('"'+x+'"' for x in cols);result[table]=list(self.c.execute(f'SELECT {names} FROM "{table}" ORDER BY rowid'))
        return result
    def reject(self,sql,params=()):
        with self.assertRaises(sqlite3.IntegrityError):self.c.execute(sql,params)
    def source(self):
        cs=self.c.execute("INSERT INTO chi_so_dien_nuoc(can_ho_id,ky,dien_cu,dien_moi,nuoc_cu,nuoc_moi,ngay_ghi,nguoi_ghi) VALUES(1,'10/2026',0,0,0,0,'2026-10-31',1)").lastrowid
        cp=self.c.execute("INSERT INTO cau_hinh_phi_ky(hop_dong_id,ky,don_gia_dien,don_gia_nuoc,phi_dich_vu,nguoi_xac_nhan) VALUES(1,'10/2026',3800,25000,0,1)").lastrowid
        self.c.execute("INSERT INTO nguon_lap_hoa_don(hoa_don_id,chi_so_id,cau_hinh_phi_id,tu_ngay,den_ngay,so_ngay_thue,so_ngay_thang) VALUES(1,?,?,'2026-10-01','2026-10-31',31,31)",(cs,cp))
    def close(self,repair=0):
        self.c.execute("INSERT INTO ket_thuc_hop_dong(hop_dong_id,ngay_thuc_te,ly_do,can_sua_chua,nguoi_xac_nhan) VALUES(1,'2026-12-02','Tra can',?,1)",(repair,))
        self.c.execute("UPDATE hop_dong SET trang_thai='DaKetThuc' WHERE id=1")
    def test_preserve_original_data(self):
        """TC-S01: all original columns and rows survive schema extension."""
        self.assertEqual(self.before,self.snapshot())
        self.assertEqual(list(self.c.execute('PRAGMA foreign_key_check')),[])
        self.assertEqual(self.c.execute('PRAGMA integrity_check').fetchone()[0],'ok')
    def test_scope_backfill(self):
        """TC-S02: initial tenant scope follows the real historical contract only."""
        self.assertEqual(self.c.execute('SELECT khach_thue_id,toa_nha,nguoi_gan,nguon FROM pham_vi_khach_thue').fetchall(),[(1,'A',None,'MigrationHopDong')])
    def test_future_customer_grant(self):
        """TC-S03: unassigned tenant has no inferred universal scope; explicit grant is unique."""
        self.c.execute("INSERT INTO khach_thue VALUES(2,'KT-NEW','Gia lap','2000-01-01','DEMO-2','0900000002',NULL,'Gia lap')")
        self.assertEqual(self.c.execute('SELECT COUNT(*) FROM pham_vi_khach_thue WHERE khach_thue_id=2').fetchone()[0],0)
        self.c.execute("INSERT INTO pham_vi_khach_thue(khach_thue_id,toa_nha,nguoi_gan,nguon) VALUES(2,'A',1,'CapMoi')")
        self.reject("INSERT INTO pham_vi_khach_thue(khach_thue_id,toa_nha,nguoi_gan,nguon) VALUES(2,'A',1,'CapMoi')")
    def test_state_sync(self):
        """TC-S04: SQL activation also synchronizes apartment status."""
        self.c.execute("UPDATE hop_dong SET trang_thai='HieuLuc' WHERE id=1")
        self.assertEqual(self.c.execute('SELECT trang_thai FROM can_ho WHERE id=1').fetchone()[0],'DangThue')
        self.reject("UPDATE can_ho SET trang_thai='Trong' WHERE id=1")
    def test_calendar_guard(self):
        """TC-S05: DB guards reject impossible dates, not merely string order."""
        self.reject("UPDATE hop_dong SET ngay_bat_dau='2026-02-30' WHERE id=1")
    def test_integer_guard(self):
        """TC-S06: DB guards reject fractional contract money."""
        self.reject('UPDATE hop_dong SET gia_thue=3000000.5 WHERE id=1')
    def test_close_record_required(self):
        """TC-S07: close-out requires actual date and reason before ending."""
        self.c.execute("UPDATE hop_dong SET trang_thai='HieuLuc' WHERE id=1")
        self.reject("UPDATE hop_dong SET trang_thai='DaKetThuc' WHERE id=1")
        self.close()
        self.assertEqual(self.c.execute('SELECT trang_thai FROM can_ho WHERE id=1').fetchone()[0],'Trong')
    def test_close_repair(self):
        """TC-S08: maintenance close-out synchronizes apartment repair state."""
        self.c.execute("UPDATE hop_dong SET trang_thai='HieuLuc' WHERE id=1");self.close(1)
        self.assertEqual(self.c.execute('SELECT trang_thai FROM can_ho WHERE id=1').fetchone()[0],'DangSuaChua')
    def test_cannot_reopen(self):
        """TC-S09: ended contracts cannot be reopened."""
        self.c.execute("UPDATE hop_dong SET trang_thai='HieuLuc' WHERE id=1");self.close()
        self.reject("UPDATE hop_dong SET trang_thai='HieuLuc' WHERE id=1")
    def test_cannot_move_active_contract(self):
        """TC-S10: active contract identities cannot be moved to another apartment."""
        self.c.execute("UPDATE hop_dong SET trang_thai='HieuLuc' WHERE id=1")
        self.reject('UPDATE hop_dong SET can_ho_id=2 WHERE id=1')
    def test_active_price_immutable(self):
        """TC-S19: renewal cannot rewrite the activated rent/deposit or shorten the term."""
        self.c.execute("UPDATE hop_dong SET trang_thai='HieuLuc' WHERE id=1")
        self.reject('UPDATE hop_dong SET gia_thue=4000000 WHERE id=1')
        self.reject("UPDATE hop_dong SET ngay_ket_thuc='2026-12-01' WHERE id=1")
    def test_version_conflict(self):
        """TC-S20: stale contract version cannot overwrite a newer update."""
        self.assertEqual(self.c.execute('UPDATE hop_dong SET phien_ban=phien_ban+1 WHERE id=1 AND phien_ban=1').rowcount,1)
        self.assertEqual(self.c.execute('UPDATE hop_dong SET phien_ban=phien_ban+1 WHERE id=1 AND phien_ban=1').rowcount,0)
    def test_atomic_failure(self):
        """TC-S11: nested apartment failure rolls back activation."""
        self.c.execute("CREATE TRIGGER force_failure BEFORE UPDATE ON can_ho BEGIN SELECT RAISE(ABORT,'injected'); END")
        self.reject("UPDATE hop_dong SET trang_thai='HieuLuc' WHERE id=1")
        self.assertEqual(self.c.execute('SELECT trang_thai FROM hop_dong WHERE id=1').fetchone()[0],'Nhap')
    def test_cannot_edit_paid_invoice(self):
        """TC-S12: paid legacy invoice and details cannot be silently edited."""
        self.reject('UPDATE hoa_don SET tong_tien=4000000 WHERE id=1')
        self.reject('UPDATE chi_tiet_hoa_don SET thanh_tien=4000000 WHERE hoa_don_id=1')
    def test_source_freeze(self):
        """TC-S13: readings and fee source become immutable after invoice finalization."""
        self.source();self.reject('UPDATE chi_so_dien_nuoc SET dien_moi=100');self.reject('DELETE FROM cau_hinh_phi_ky')
    def test_total_guard_on_seal(self):
        """TC-S14: source cannot finalize an invoice with mismatching details."""
        self.c.execute("INSERT INTO hoa_don VALUES(2,'HDN-NEW',1,'11/2026','2026-12-01','2026-12-05',3000000,'ChuaThanhToan')")
        cs=self.c.execute("INSERT INTO chi_so_dien_nuoc(can_ho_id,ky,dien_cu,dien_moi,nuoc_cu,nuoc_moi,ngay_ghi,nguoi_ghi) VALUES(1,'11/2026',0,0,0,0,'2026-11-30',1)").lastrowid
        cp=self.c.execute("INSERT INTO cau_hinh_phi_ky(hop_dong_id,ky,don_gia_dien,don_gia_nuoc,phi_dich_vu,nguoi_xac_nhan) VALUES(1,'11/2026',3800,25000,0,1)").lastrowid
        self.reject("INSERT INTO nguon_lap_hoa_don(hoa_don_id,chi_so_id,cau_hinh_phi_id,tu_ngay,den_ngay,so_ngay_thue,so_ngay_thang) VALUES(2,?,?,'2026-11-01','2026-11-30',30,30)",(cs,cp))
    def test_request_unique(self):
        """TC-S15: payment request key cannot be attached twice."""
        self.c.execute("INSERT INTO khoa_ghi_nhan_thanh_toan(ma_yeu_cau,thanh_toan_id,hoa_don_id,nguoi_ghi) VALUES('request-00000001',1,1,1)")
        self.reject("INSERT INTO khoa_ghi_nhan_thanh_toan(ma_yeu_cau,thanh_toan_id,hoa_don_id,nguoi_ghi) VALUES('request-00000001',1,1,1)")
        self.reject("UPDATE khoa_ghi_nhan_thanh_toan SET ma_yeu_cau='request-00000002'")
    def test_contract_history_append_only(self):
        """TC-S16: rental history records are retained and immutable."""
        self.c.execute("INSERT INTO lich_su_hop_dong(hop_dong_id,su_kien,trang_thai_moi,ly_do,nguoi_thuc_hien) VALUES(1,'Tao','Nhap','Tao ho so',1)")
        self.reject('DELETE FROM lich_su_hop_dong');self.reject("UPDATE lich_su_hop_dong SET ly_do='Sua'")
    def test_migration_rollback(self):
        """TC-S17: failed migration rolls back DDL, columns and versions."""
        self.fixture.tearDown();self.fixture.setUp();self.c=self.fixture.c
        with self.assertRaises(sqlite3.OperationalError):
            try:self.c.executescript(MIGRATION.read_text(encoding='utf-8').rsplit('COMMIT;',1)[0]+'INSERT INTO missing_table VALUES(1); COMMIT;')
            finally:
                if self.c.in_transaction:self.c.rollback()
        self.assertEqual(self.before,self.snapshot());self.assertNotIn('so_phong_ngu',[r[1] for r in self.c.execute('PRAGMA table_info(can_ho)')])
    def test_copy_tool(self):
        """TC-S18: migration tool writes only a new copy and rejects overwrites."""
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/'source.sqlite3';dest=Path(tmp)/'copy.sqlite3'
            fresh=OLD.DatabaseTests('test_foreign_keys_enabled');fresh.setUp()
            try:
                legacy=sqlite3.connect(source,isolation_level=None);fresh.c.backup(legacy);legacy.close()
            finally:fresh.tearDown()
            report=apply_copy(source,dest,MIGRATION)
            self.assertTrue(report['source_unchanged']);self.assertTrue(report['baseline_columns_preserved'])
            with self.assertRaises(ValueError):apply_copy(source,dest,MIGRATION)


class Result(unittest.TextTestResult):
    def startTest(self,test):
        self.rows=getattr(self,'rows',[]);super().startTest(test)
    def addSuccess(self,test):self.rows.append(dict(test=test.id(),description=test.shortDescription(),result='PASS'));super().addSuccess(test)
    def addFailure(self,test,err):self.rows.append(dict(test=test.id(),description=test.shortDescription(),result='FAIL',detail=self._exc_info_to_string(err,test)));super().addFailure(test,err)
    def addError(self,test,err):self.rows.append(dict(test=test.id(),description=test.shortDescription(),result='ERROR',detail=self._exc_info_to_string(err,test)));super().addError(test,err)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--repo',type=Path,required=True);p.add_argument('--migration',type=Path,required=True);p.add_argument('--output',type=Path,required=True);args=p.parse_args()
    spec=importlib.util.spec_from_file_location('old_checks',Path(__file__).with_name('fixtures_database.py'));OLD=importlib.util.module_from_spec(spec);spec.loader.exec_module(OLD);OLD.SCHEMA=args.repo/'app/schema.sql';MIGRATION=args.migration
    suite=unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(Rules),unittest.defaultTestLoader.loadTestsFromTestCase(FinalDatabase)])
    stream=io.StringIO();r=unittest.TextTestRunner(stream=stream,verbosity=2,resultclass=Result).run(suite)
    args.output.mkdir(parents=True,exist_ok=True);(args.output/'test_chot_v1.log').write_text(stream.getvalue(),encoding='utf-8');(args.output/'test_chot_v1.json').write_text(json.dumps(dict(tests=r.testsRun,failures=len(r.failures),errors=len(r.errors),results=r.rows),ensure_ascii=False,indent=2),encoding='utf-8')
    print(stream.getvalue());sys.exit(not r.wasSuccessful())
