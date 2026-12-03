"""Sinh docs/ERD.md từ lược đồ SQLite THẬT (sau migrate) – sơ đồ không bao giờ lệch với CSDL.

Chạy:  .venv/bin/python scripts/tao_erd.py            (dùng CSDL tạm, không đụng instance/)
"""
import os
import re
import sqlite3
import sys
import tempfile

GOC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, GOC)


def tao_csdl_tam() -> str:
    from app.db import SCHEMA
    from app.migrate import migrate
    duong = os.path.join(tempfile.mkdtemp(), "erd.sqlite3")
    conn = sqlite3.connect(duong)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA.read_text(encoding="utf-8"))
    migrate(conn)
    conn.commit()
    conn.close()
    return duong


def kieu(t: str) -> str:
    return (t or "ANY").split("(")[0].replace(" ", "_") or "ANY"


def main():
    conn = sqlite3.connect(tao_csdl_tam())
    conn.row_factory = sqlite3.Row
    bang = [r["name"] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    phien_ban = conn.execute("SELECT MAX(phien_ban) FROM phien_ban_csdl").fetchone()[0]

    dong = ["# ERD – Cơ sở dữ liệu CNPM-PSE.G202", "",
            f"> Sinh tự động bởi `scripts/tao_erd.py` từ lược đồ thật ở **phiên bản migration {phien_ban}**. "
            "Không sửa tay – chạy lại script sau mỗi migration.", "",
            f"Tổng cộng **{len(bang)} bảng**.", "", "## Sơ đồ quan hệ", "", "```mermaid", "erDiagram"]
    quan_he, rang_buoc = [], []
    for b in bang:
        cot = conn.execute(f"PRAGMA table_info({b})").fetchall()
        fk = {r["from"]: (r["table"], r["to"]) for r in conn.execute(f"PRAGMA foreign_key_list({b})")}
        duy_nhat = set()
        for ix in conn.execute(f"PRAGMA index_list({b})"):
            if ix["unique"]:
                cs = [c["name"] for c in conn.execute(f"PRAGMA index_info('{ix['name']}')")]
                if len(cs) == 1:
                    duy_nhat.add(cs[0])
        dong.append(f"    {b} {{")
        for c in cot:
            nhan = ",".join(x for x, co in (("PK", c["pk"]), ("FK", c["name"] in fk), ("UK", c["name"] in duy_nhat)) if co)
            dong.append(f"        {kieu(c['type'])} {c['name']}{' ' + nhan if nhan else ''}")
        dong.append("    }")
        for tu, (den, _) in fk.items():
            bat_buoc = any(c["name"] == tu and c["notnull"] for c in cot)
            quan_he.append(f"    {den} ||--{'|{' if bat_buoc else 'o{'} {b} : \"{tu}\"")
        sql = conn.execute("SELECT sql FROM sqlite_master WHERE name=?", (b,)).fetchone()[0] or ""
        rang_buoc.append((b, len(cot), len(fk), sql.upper().count("CHECK"), len(duy_nhat) + sql.upper().count("UNIQUE (")))
    dong += sorted(set(quan_he)) + ["```", "", "Ký hiệu: `PK` khóa chính, `FK` khóa ngoại, `UK` duy nhất. "
                                    "`||--|{` khóa ngoại bắt buộc (NOT NULL), `||--o{` khóa ngoại tùy chọn.", "",
                                    "## Ràng buộc theo bảng", "", "| Bảng | Số cột | FK | CHECK | UNIQUE |", "|---|---|---|---|---|"]
    dong += [f"| `{b}` | {n} | {f} | {c} | {u} |" for b, n, f, c, u in rang_buoc]

    chi_muc = conn.execute("SELECT name, tbl_name FROM sqlite_master WHERE type='index' AND sql IS NOT NULL ORDER BY tbl_name, name").fetchall()
    dong += ["", f"## Chỉ mục ({len(chi_muc)})", "", "| Chỉ mục | Bảng |", "|---|---|"]
    dong += [f"| `{r['name']}` | `{r['tbl_name']}` |" for r in chi_muc]

    trigger = conn.execute("SELECT name, tbl_name, sql FROM sqlite_master WHERE type='trigger' ORDER BY tbl_name, name").fetchall()
    dong += ["", f"## Trigger bảo vệ dữ liệu ({len(trigger)})", "",
             "Dữ liệu tài chính và nhật ký không được xóa/sửa tùy tiện – được ép ở mức CSDL, không chỉ ở giao diện.", "",
             "| Trigger | Bảng | Thông điệp chặn |", "|---|---|---|"]
    for r in trigger:
        m = re.search(r"RAISE\s*\(\s*ABORT\s*,\s*'([^']*)'", r["sql"] or "", re.I)
        dong.append(f"| `{r['name']}` | `{r['tbl_name']}` | {m.group(1) if m else '—'} |")

    with open(os.path.join(GOC, "docs", "ERD.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(dong) + "\n")
    print(f"docs/ERD.md: {len(bang)} bảng, {len(quan_he)} quan hệ, {len(chi_muc)} chỉ mục, {len(trigger)} trigger")


if __name__ == "__main__":
    main()
