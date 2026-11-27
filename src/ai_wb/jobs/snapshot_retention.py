from __future__ import annotations

from datetime import datetime, timedelta, timezone

SNAPSHOT_RETENTION_HOURS = 48


def retention_cutoff_iso() -> str:
    t = datetime.now(timezone.utc) - timedelta(hours=SNAPSHOT_RETENTION_HOURS)
    return t.isoformat()


def prune_old_snapshots(conn) -> None:
    cutoff = retention_cutoff_iso()
    conn.execute("DELETE FROM spend_intraday_snapshots WHERE captured_at < ?", (cutoff,))
    conn.execute("DELETE FROM daily_limit_snapshots WHERE captured_at < ?", (cutoff,))
