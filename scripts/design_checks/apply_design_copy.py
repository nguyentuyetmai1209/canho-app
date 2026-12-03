"""Thu migration tren BAN SAO moi. Khong sua CSDL nguon, khong ghi de tep dich."""
import argparse
import hashlib
import json
from pathlib import Path
import sqlite3
from datetime import date


def snapshot(conn, definitions=None):
    if definitions is None:
        names=[r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        definitions={name:[r[1] for r in conn.execute(f'PRAGMA table_info("{name}")')] for name in names}
    result={}
    for table,columns in definitions.items():
        cols=','.join('"'+c+'"' for c in columns)
        rows=list(conn.execute(f'SELECT {cols} FROM "{table}" ORDER BY rowid'))
        result[table]={'rows':len(rows),'sha256':hashlib.sha256(json.dumps(rows,ensure_ascii=False,default=str).encode('utf-8')).hexdigest()}
    return definitions,result


def preflight(conn):
    if conn.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise ValueError('Integrity check failed')
    if list(conn.execute('PRAGMA foreign_key_check')):raise ValueError('Existing foreign-key violations')
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='lich_su_migration'").fetchone():
        raise ValueError('Database already has a migration history; use a clean baseline copy, not a previous draft.')
    for table,column in [('hop_dong','ngay_lap'),('hop_dong','ngay_bat_dau'),('hop_dong','ngay_ket_thuc'),('hoa_don','ngay_lap'),('hoa_don','han_thanh_toan'),('thanh_toan','ngay_thanh_toan')]:
        for (value,) in conn.execute(f'SELECT "{column}" FROM "{table}"'):
            if not isinstance(value,str) or date.fromisoformat(value).isoformat()!=value:raise ValueError(f'Invalid existing date: {table}.{column}')
    for table,cols in [('can_ho',['gia_niem_yet']),('hop_dong',['gia_thue','tien_coc']),('hoa_don',['tong_tien']),('chi_tiet_hoa_don',['don_gia','thanh_tien']),('thanh_toan',['so_tien'])]:
        for col in cols:
            if conn.execute(f'SELECT 1 FROM "{table}" WHERE typeof("{col}")!=\'integer\' OR "{col}"<0 OR "{col}">999999999999 LIMIT 1').fetchone():raise ValueError(f'Invalid existing amount: {table}.{col}')
    if conn.execute("SELECT 1 FROM hop_dong h JOIN can_ho c ON c.id=h.can_ho_id WHERE h.trang_thai='HieuLuc' AND c.trang_thai!='DangThue' LIMIT 1").fetchone():raise ValueError('Existing occupied-state mismatch; fix on a separate reviewed copy first.')
    if conn.execute('SELECT 1 FROM hoa_don h WHERE h.tong_tien!=(SELECT COALESCE(SUM(d.thanh_tien),0) FROM chi_tiet_hoa_don d WHERE d.hoa_don_id=h.id) LIMIT 1').fetchone():raise ValueError('Existing invoice/detail total mismatch')
    if conn.execute('SELECT 1 FROM hoa_don h WHERE h.tong_tien<(SELECT COALESCE(SUM(t.so_tien),0) FROM thanh_toan t WHERE t.hoa_don_id=h.id) LIMIT 1').fetchone():raise ValueError('Existing negative debt')


def apply_copy(source,output,migration):
    source=Path(source).resolve();output=Path(output).resolve();migration=Path(migration).resolve()
    if not source.is_file():raise ValueError('Source database does not exist')
    if output==source or output.exists():raise ValueError('Output must be a new file different from source')
    output.parent.mkdir(parents=True,exist_ok=True)
    src=sqlite3.connect(source.as_uri()+'?mode=ro',uri=True,isolation_level=None)
    try:
        preflight(src);definitions,before=snapshot(src)
        dst=sqlite3.connect(output,isolation_level=None)
        try:
            src.backup(dst);dst.execute('PRAGMA foreign_keys=ON')
            try:dst.executescript(migration.read_text(encoding='utf-8'))
            except Exception:
                if dst.in_transaction:dst.rollback()
                raise
            _,after=snapshot(dst,definitions)
            if before!=after:raise ValueError('Baseline data changed during migration')
            if list(dst.execute('PRAGMA foreign_key_check')):raise ValueError('Foreign-key check failed after migration')
            if dst.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise ValueError('Integrity check failed after migration')
            _,source_after=snapshot(src,definitions)
            if source_after!=before:raise ValueError('Source changed concurrently; repeat from a stable snapshot')
            return dict(source=str(source),output=str(output),migration_sha256=hashlib.sha256(migration.read_bytes()).hexdigest(),source_unchanged=True,baseline_columns_preserved=True,before=before,after=after,integrity_check='ok',foreign_key_check=[])
        finally:dst.close()
    finally:src.close()


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',required=True,type=Path);p.add_argument('--output',required=True,type=Path);p.add_argument('--migration',required=True,type=Path);p.add_argument('--report',required=True,type=Path)
    a=p.parse_args()
    result=apply_copy(a.source,a.output,a.migration)
    a.report.parent.mkdir(parents=True,exist_ok=True);a.report.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print('OK: migration applied only to a new copy; all baseline columns/data preserved.')
