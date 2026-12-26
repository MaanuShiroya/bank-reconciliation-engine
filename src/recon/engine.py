"""Run the SQL matching passes against a SQLite database."""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path

SQL_DIR = Path(__file__).parent / "sql"
PASSES = ["01_prepare.sql", "02_match.sql", "03_duplicates.sql", "04_match_loose.sql", "05_breaks.sql"]


def norm_ref(reference: str | None) -> str:
    """Reduce a reference to what identifies it.

    Upper-cased, a leading REF label dropped, everything that is not a
    letter or digit removed, and leading zeros stripped from the number
    part, so 'ref: fa-00012345' and 'FA12345' compare equal.
    """
    if not reference:
        return ""
    text = reference.upper().strip()
    text = re.sub(r"^REF[\s:.\-]*", "", text)
    text = re.sub(r"[^A-Z0-9]", "", text)
    match = re.match(r"^([A-Z]*)0*(\d.*)$", text)
    return match.group(1) + match.group(2) if match else text


def connect(db_path: Path | str) -> sqlite3.Connection:
    con = sqlite3.connect(db_path)
    con.create_function("norm_ref", 1, norm_ref, deterministic=True)
    return con


def reconcile(con: sqlite3.Connection) -> None:
    for name in PASSES:
        con.executescript((SQL_DIR / name).read_text())
    con.commit()


def report_queries() -> dict[str, str]:
    text = (SQL_DIR / "06_reports.sql").read_text()
    parts = re.split(r"^-- name: (\w+)\s*$", text, flags=re.MULTILINE)
    return {parts[i]: parts[i + 1].strip() for i in range(1, len(parts), 2)}
