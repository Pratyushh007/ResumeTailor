"""Local application snapshots and pinned project preferences."""

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from tailor import DATA

DATABASE = DATA / "applications.sqlite3"


@contextmanager
def database():
    connection = sqlite3.connect(DATABASE, timeout=5)
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            connection.execute("""CREATE TABLE IF NOT EXISTS applications (
                id TEXT PRIMARY KEY, saved_at TEXT NOT NULL, company TEXT NOT NULL,
                role TEXT NOT NULL, job TEXT NOT NULL, pdf BLOB NOT NULL)""")
            connection.execute("CREATE TABLE IF NOT EXISTS pins (profile TEXT PRIMARY KEY, projects TEXT NOT NULL)")
            yield connection
    finally:
        connection.close()


def save_application(company, role, job, pdf):
    company, role = company.strip(), role.strip()
    digest = hashlib.sha256(json.dumps([company, role, job]).encode())
    digest.update(pdf)
    with database() as conn:
        saved = conn.execute("INSERT OR IGNORE INTO applications VALUES (?, ?, ?, ?, ?, ?)",
                             (digest.hexdigest(), datetime.now(timezone.utc).isoformat(), company, role, job, pdf))
        return bool(saved.rowcount)


def applications():
    with database() as conn:
        return conn.execute("SELECT id, saved_at, company, role FROM applications ORDER BY saved_at DESC").fetchall()


def application(key):
    with database() as conn:
        return conn.execute("SELECT * FROM applications WHERE id = ?", (key,)).fetchone()


def delete_application(key):
    with database() as conn:
        deleted = conn.execute("DELETE FROM applications WHERE id = ?", (key,))
        return deleted.rowcount == 1


def compact_history():
    with database() as conn:
        conn.execute("VACUUM")


def pinned_projects(profile):
    with database() as conn:
        row = conn.execute("SELECT projects FROM pins WHERE profile = ?", (profile,)).fetchone()
    return json.loads(row[0]) if row else []


def save_pins(profile, ids):
    with database() as conn:
        conn.execute("INSERT OR REPLACE INTO pins VALUES (?, ?)", (profile, json.dumps(ids)))
