"""Storage layer: SQLite upserts keyed by a content hash, so reruns never duplicate."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Mapping

SCHEMA = """
CREATE TABLE IF NOT EXISTS records (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    record_key  TEXT NOT NULL UNIQUE,
    source      TEXT NOT NULL,
    payload     TEXT NOT NULL,
    first_seen  TEXT NOT NULL,
    last_seen   TEXT NOT NULL,
    seen_count  INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS idx_records_source ON records(source);
CREATE TABLE IF NOT EXISTS runs (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    ended_at   TEXT,
    status     TEXT NOT NULL,
    notes      TEXT,
    new_rows   INTEGER NOT NULL DEFAULT 0,
    updated_rows INTEGER NOT NULL DEFAULT 0
);
"""


def make_key(source: str, payload: Mapping[str, object]) -> str:
    """Stable identity for a record: hash of source + sorted payload."""
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(f"{source}|{canonical}".encode("utf-8")).hexdigest()


class Store:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path)
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> "Store":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def upsert(self, source: str, payload: Mapping[str, object]) -> bool:
        """Insert or refresh one record. Returns True when the row was new."""
        key = make_key(source, payload)
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        body = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        existed = self.conn.execute(
            "SELECT 1 FROM records WHERE record_key = ?", (key,)
        ).fetchone() is not None
        self.conn.execute(
            "INSERT INTO records (record_key, source, payload, first_seen, last_seen, seen_count)"
            " VALUES (?, ?, ?, ?, ?, 1)"
            " ON CONFLICT(record_key) DO UPDATE SET"
            "   last_seen = excluded.last_seen,"
            "   seen_count = records.seen_count + 1",
            (key, source, body, now, now),
        )
        self.conn.commit()
        return not existed

    def upsert_many(self, source: str, rows: Iterable[Mapping[str, object]]) -> int:
        """Upsert a batch; returns how many rows were new."""
        return sum(1 for row in rows if self.upsert(source, row))

    def count(self, source: str | None = None, record_key: str | None = None) -> int:
        if record_key is not None:
            sql, args = "SELECT COUNT(*) FROM records WHERE record_key = ?", (record_key,)
        elif source is not None:
            sql, args = "SELECT COUNT(*) FROM records WHERE source = ?", (source,)
        else:
            sql, args = "SELECT COUNT(*) FROM records", ()
        return int(self.conn.execute(sql, args).fetchone()[0])

    def rows(self, source: str | None = None) -> list[dict]:
        sql = "SELECT payload FROM records"
        args: tuple = ()
        if source is not None:
            sql += " WHERE source = ?"
            args = (source,)
        return [json.loads(r[0]) for r in self.conn.execute(sql, args)]

    def start_run(self, notes: str = "") -> int:
        cur = self.conn.execute(
            "INSERT INTO runs (started_at, status, notes) VALUES (?, 'running', ?)",
            (datetime.now(timezone.utc).isoformat(timespec="seconds"), notes),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def finish_run(self, run_id: int, status: str, new_rows: int = 0,
                   updated_rows: int = 0, notes: str | None = None) -> None:
        self.conn.execute(
            "UPDATE runs SET ended_at = ?, status = ?, new_rows = ?, updated_rows = ?,"
            " notes = COALESCE(?, notes) WHERE id = ?",
            (datetime.now(timezone.utc).isoformat(timespec="seconds"), status,
             new_rows, updated_rows, notes, run_id),
        )
        self.conn.commit()
