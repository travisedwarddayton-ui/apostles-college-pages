"""SQLite ledger — one row per college. Idempotent + resumable: re-runs skip DONE rows."""
import json
import sqlite3
import time

from config import LEDGER_DB

SCHEMA = """
CREATE TABLE IF NOT EXISTS colleges (
  crm_id      TEXT PRIMARY KEY,
  slug        TEXT UNIQUE,
  name        TEXT,
  status      TEXT DEFAULT 'pending',   -- pending|researched|synthesized|rendered|done|failed
  tier        TEXT,                     -- full|facts_only (groundedness downgrade)
  n_evidence  INTEGER DEFAULT 0,
  n_usecases  INTEGER DEFAULT 0,
  error       TEXT,
  page_path   TEXT,
  updated_at  REAL
);
"""


def conn():
    c = sqlite3.connect(LEDGER_DB, timeout=30)
    c.execute(SCHEMA)
    return c


def upsert(crm_id: str, **fields):
    c = conn()
    fields["updated_at"] = time.time()
    cols = ", ".join(fields)
    placeholders = ", ".join("?" for _ in fields)
    updates = ", ".join(f"{k}=excluded.{k}" for k in fields)
    c.execute(
        f"INSERT INTO colleges (crm_id, {cols}) VALUES (?, {placeholders}) "
        f"ON CONFLICT(crm_id) DO UPDATE SET {updates}",
        [crm_id, *fields.values()],
    )
    c.commit()
    c.close()


def status_of(crm_id: str) -> str | None:
    c = conn()
    row = c.execute("SELECT status FROM colleges WHERE crm_id=?", (crm_id,)).fetchone()
    c.close()
    return row[0] if row else None


def summary() -> dict:
    c = conn()
    rows = c.execute("SELECT status, COUNT(*) FROM colleges GROUP BY status").fetchall()
    c.close()
    return dict(rows)


def done_rows() -> list[dict]:
    c = conn()
    c.row_factory = sqlite3.Row
    rows = [dict(r) for r in c.execute(
        "SELECT * FROM colleges WHERE status='done' ORDER BY name").fetchall()]
    c.close()
    return rows


if __name__ == "__main__":
    print(json.dumps(summary(), indent=2))
