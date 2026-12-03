"""Apply the design migration to each disposable Flask fixture database before tests."""
import os
from pathlib import Path
import sqlite3
import pytest


@pytest.fixture(autouse=True)
def install_design_migration(request):
    app=request.getfixturevalue('app')
    conn=sqlite3.connect(app.config['DATABASE'],isolation_level=None)
    try:
        conn.execute('PRAGMA foreign_keys=ON')
        try:conn.executescript(Path(os.environ['DESIGN_MIGRATION']).read_text(encoding='utf-8'))
        except Exception:
            if conn.in_transaction:conn.rollback()
            raise
    finally:conn.close()
