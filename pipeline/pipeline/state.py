"""Cursor and status per source, so a crash resumes instead of restarting."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS source_state (
    source      TEXT PRIMARY KEY,
    cursor      TEXT,
    last_status TEXT,
    last_ok_at  TEXT,
    last_run_at TEXT,
    alerted_at  TEXT,
    failures    INTEGER NOT NULL DEFAULT 0
);
"""


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class SourceState:
    """Per-source cursor, last status, failure count and alert cooldown."""

    def __init__(self, db_path: str | Path) -> None:
        self.path = Path(db_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path)
        self.conn.execute(SCHEMA)
        self.conn.commit()

    def cursor(self, source: str) -> str | None:
        row = self.conn.execute("SELECT cursor FROM source_state WHERE source = ?",
                                (source,)).fetchone()
        return row[0] if row else None

    def set_cursor(self, source: str, cursor: str | None) -> None:
        self.conn.execute(
            "INSERT INTO source_state (source, cursor, last_run_at) VALUES (?, ?, ?) "
            "ON CONFLICT(source) DO UPDATE SET cursor = excluded.cursor, "
            "last_run_at = excluded.last_run_at",
            (source, cursor, _utc_now().isoformat(timespec="seconds")),
        )
        self.conn.commit()

    def record_ok(self, source: str) -> None:
        now = _utc_now().isoformat(timespec="seconds")
        self.conn.execute(
            "INSERT INTO source_state (source, last_status, last_ok_at, last_run_at, failures) "
            "VALUES (?, 'ok', ?, ?, 0) ON CONFLICT(source) DO UPDATE SET last_status = 'ok', "
            "last_ok_at = excluded.last_ok_at, last_run_at = excluded.last_run_at, failures = 0",
            (source, now, now),
        )
        self.conn.commit()

    def record_failure(self, source: str) -> None:
        self.conn.execute(
            "INSERT INTO source_state (source, last_status, last_run_at, failures) "
            "VALUES (?, 'failed', ?, 1) ON CONFLICT(source) DO UPDATE SET "
            "last_status = 'failed', last_run_at = excluded.last_run_at, "
            "failures = source_state.failures + 1",
            (source, _utc_now().isoformat(timespec="seconds")),
        )
        self.conn.commit()

    def previous_status(self, source: str) -> str | None:
        row = self.conn.execute("SELECT last_status FROM source_state WHERE source = ?",
                                (source,)).fetchone()
        return row[0] if row else None

    def failure_count(self, source: str) -> int:
        row = self.conn.execute("SELECT failures FROM source_state WHERE source = ?",
                                (source,)).fetchone()
        return int(row[0]) if row else 0

    def may_alert(self, source: str, cooldown_hours: float) -> bool:
        row = self.conn.execute("SELECT alerted_at FROM source_state WHERE source = ?",
                                (source,)).fetchone()
        if not row or not row[0]:
            return True
        last = datetime.fromisoformat(row[0])
        return _utc_now() - last >= timedelta(hours=cooldown_hours)

    def mark_alerted(self, source: str) -> None:
        self.conn.execute(
            "INSERT INTO source_state (source, alerted_at) VALUES (?, ?) "
            "ON CONFLICT(source) DO UPDATE SET alerted_at = excluded.alerted_at",
            (source, _utc_now().isoformat(timespec="seconds")),
        )
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()
