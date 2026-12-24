"""Durable, atomic daily request caps for anonymous public traffic."""

from __future__ import annotations

import hashlib
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path


class DailyQuota:
    def __init__(self, path: Path, global_limit: int = 3, per_ip_limit: int = 2):
        if global_limit < 1 or per_ip_limit < 1:
            raise ValueError("quota limits must be positive")
        self.path = path
        self.global_limit = global_limit
        self.per_ip_limit = per_ip_limit
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as database, database:
            database.execute(
                "CREATE TABLE IF NOT EXISTS daily_usage "
                "(day TEXT NOT NULL, visitor TEXT NOT NULL, count INTEGER NOT NULL, "
                "PRIMARY KEY (day, visitor))"
            )

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path, timeout=5)

    def consume(self, remote_addr: str, now: datetime | None = None) -> tuple[bool, str, int]:
        """Reserve one API call before transmission. Fail closed on database errors."""
        timestamp = now or datetime.now(UTC)
        day = timestamp.astimezone(UTC).date().isoformat()
        next_day = datetime.combine(timestamp.astimezone(UTC).date() + timedelta(days=1),
                                    datetime.min.time(), tzinfo=UTC)
        retry_after = max(1, int((next_day - timestamp.astimezone(UTC)).total_seconds()))
        visitor = hashlib.sha256(remote_addr.encode("utf-8")).hexdigest()
        with closing(self._connect()) as database, database:
            database.execute("BEGIN IMMEDIATE")
            database.execute("DELETE FROM daily_usage WHERE day < ?", (day,))
            global_count = database.execute(
                "SELECT count FROM daily_usage WHERE day = ? AND visitor = '*'", (day,)
            ).fetchone()
            visitor_count = database.execute(
                "SELECT count FROM daily_usage WHERE day = ? AND visitor = ?", (day, visitor)
            ).fetchone()
            if global_count and global_count[0] >= self.global_limit:
                return False, "global daily limit reached", retry_after
            if visitor_count and visitor_count[0] >= self.per_ip_limit:
                return False, "visitor daily limit reached", retry_after
            for key in ("*", visitor):
                database.execute(
                    "INSERT INTO daily_usage (day, visitor, count) VALUES (?, ?, 1) "
                    "ON CONFLICT(day, visitor) DO UPDATE SET count = count + 1",
                    (day, key),
                )
        return True, "accepted", 0
