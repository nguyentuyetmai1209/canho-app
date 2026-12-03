"""Chay kiem tra thiet ke v1.0 bang Python chuan; khong sua DB dang dung."""
import argparse
from pathlib import Path
import subprocess
import sys

here=Path(__file__).resolve().parent
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--repo',type=Path)
p.add_argument('--migration',type=Path)
p.add_argument('--output',type=Path)
a=p.parse_args()
repo=a.repo
if repo is None:
    repo=here.parents[1]
if repo is None:p.error('Khong tim thay baseline; truyen --repo <thu muc repo>')
migration=a.migration
if migration is None:
    migration=here.parents[1]/'migrations/MIG_001_thiet_ke_chot_v1.sql'
    if not migration.is_file():migration=None
if migration is None:p.error('Khong tim thay migration; truyen --migration <tep sql>')
output=a.output or here.parents[1]/'reports/design_checks'
if a.output is None:
    i=1
    while output.exists():
        i+=1;output=here.parents[1]/'reports'/('design_checks_'+str(i))
command=[sys.executable,str(here/'test_thiet_ke_chot_v1.py'),'--repo',str(repo),'--migration',str(migration),'--output',str(output)]
completed=subprocess.run(command)
print('Ket qua:',output)
sys.exit(completed.returncode)
