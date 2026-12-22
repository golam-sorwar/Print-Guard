import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS devices (
  id INTEGER PRIMARY KEY,
  token_hash TEXT NOT NULL UNIQUE,
  hostname TEXT NOT NULL,
  os_user TEXT NOT NULL,
  os TEXT NOT NULL DEFAULT '',
  location TEXT NOT NULL DEFAULT '',
  last_ip TEXT NOT NULL DEFAULT '',
  version TEXT NOT NULL DEFAULT '',
  last_seen REAL NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  UNIQUE (hostname, os_user)
);
-- One row per document sent to a protected printer, whatever happened to it.
-- status: pending, approved, printing, printed, denied, expired, cancelled, failed
CREATE TABLE IF NOT EXISTS jobs (
  id INTEGER PRIMARY KEY,
  cups_id INTEGER NOT NULL,
  cups_created INTEGER NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending',
  reason TEXT NOT NULL DEFAULT '',
  document TEXT NOT NULL,
  printer TEXT NOT NULL,
  printer_group TEXT NOT NULL DEFAULT '',
  printer_ip TEXT NOT NULL DEFAULT '',
  pages INTEGER,
  copies INTEGER NOT NULL DEFAULT 1,
  total_pages INTEGER,
  sides TEXT NOT NULL DEFAULT '',
  color TEXT NOT NULL DEFAULT '',
  paper TEXT NOT NULL DEFAULT '',
  size_kb INTEGER,
  docs_total INTEGER NOT NULL DEFAULT 1,
  docs_done INTEGER NOT NULL DEFAULT 0,
  origin_ip TEXT NOT NULL DEFAULT '',
  computer TEXT NOT NULL DEFAULT '',
  location TEXT NOT NULL DEFAULT '',
  os TEXT NOT NULL DEFAULT '',
  os_user TEXT NOT NULL DEFAULT '',
  erp_email TEXT NOT NULL DEFAULT '',
  erp_name TEXT NOT NULL DEFAULT '',
  verified_by TEXT NOT NULL DEFAULT '',    -- password, or session if the person had stayed signed in
  submitted_at TEXT NOT NULL,
  submitted_ts REAL NOT NULL,
  decided_at TEXT NOT NULL DEFAULT '',
  finished_at TEXT NOT NULL DEFAULT '',
  on_hold INTEGER NOT NULL DEFAULT 0,      -- kept for an investigation: never deleted
  UNIQUE (cups_id, cups_created)
);
CREATE INDEX IF NOT EXISTS jobs_status ON jobs (status);
CREATE INDEX IF NOT EXISTS jobs_submitted ON jobs (submitted_ts);
CREATE TABLE IF NOT EXISTS logins (
  id INTEGER PRIMARY KEY,
  ts REAL NOT NULL,
  at TEXT NOT NULL,
  email TEXT NOT NULL,
  result TEXT NOT NULL,          -- ok, invalid, unavailable, blocked
  source TEXT NOT NULL,          -- print or admin
  computer TEXT NOT NULL DEFAULT '',
  ip TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS logins_ts ON logins (ts);
-- Encrypted copies. The row stays, with its fingerprint, after the copy is deleted.
CREATE TABLE IF NOT EXISTS documents (
  id INTEGER PRIMARY KEY,
  job_id INTEGER NOT NULL,
  part INTEGER NOT NULL,
  path TEXT NOT NULL,
  kind TEXT NOT NULL,
  stored_at TEXT NOT NULL,
  sha256 TEXT NOT NULL,
  size INTEGER NOT NULL,
  deleted_at TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS documents_job ON documents (job_id);
CREATE TABLE IF NOT EXISTS audit (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  at TEXT NOT NULL, actor TEXT NOT NULL, ip TEXT NOT NULL, action TEXT NOT NULL,
  target TEXT NOT NULL, detail TEXT NOT NULL, hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit
  BEGIN SELECT RAISE(ABORT, 'audit entries cannot be changed'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit
  BEGIN SELECT RAISE(ABORT, 'audit entries cannot be deleted'); END;
"""

# Columns added to `jobs` after the first release, for upgrading existing databases.
ADDED_COLUMNS = {
    "printer_group": "TEXT NOT NULL DEFAULT ''",
    "printer_ip": "TEXT NOT NULL DEFAULT ''",
    "verified_by": "TEXT NOT NULL DEFAULT ''",
    "on_hold": "INTEGER NOT NULL DEFAULT 0",
}


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Database:
    def __init__(self, path):
        self.path = path
        with self.connect() as c:
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript(SCHEMA)
            have = {r["name"] for r in c.execute("PRAGMA table_info(jobs)")}
            for col, kind in ADDED_COLUMNS.items():
                if col not in have:
                    c.execute(f"ALTER TABLE jobs ADD COLUMN {col} {kind}")

    @contextmanager
    def connect(self):
        """One short-lived connection per unit of work: safe across threads."""
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def all(self, sql, *args):
        with self.connect() as c:
            return [dict(r) for r in c.execute(sql, args)]

    def one(self, sql, *args):
        with self.connect() as c:
            row = c.execute(sql, args).fetchone()
            return dict(row) if row else None

    def run(self, sql, *args):
        """Execute and return the number of rows changed."""
        with self.connect() as c:
            return c.execute(sql, args).rowcount
