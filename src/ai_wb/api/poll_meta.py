from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from typing import Any

from ai_wb.config import get_policy
from ai_wb.store.db import get_db

STOCKS_STALE_SEC = 3600


def budget_stale_sec() -> float:
    p = get_policy()
    return max(600.0, p.poll_budgets_interval_minutes * 60 * p.stats_stale_multiplier)


def stats_stale_sec() -> float:
    p = get_policy()
    return p.poll_stats_interval_minutes * 60 * p.stats_stale_multiplier


def poll_interval_minutes() -> dict[str, int]:
    p = get_policy()
    return {
        "poll_budgets": int(p.poll_budgets_interval_minutes),
        "poll_stats": int(p.poll_stats_interval_minutes),
        "poll_stocks": 30,
    }


def parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        t = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        if t.tzinfo is None:
            t = t.replace(tzinfo=timezone.utc)
        return t
    except ValueError:
        return None


def freshness(last_at: str | None, stale_sec: float) -> dict[str, Any]:
    t = parse_iso(last_at)
    now = datetime.now(timezone.utc)
    if t is None:
        return {"last_at": last_at, "age_sec": None, "stale": True}
    age = (now - t).total_seconds()
    return {"last_at": last_at, "age_sec": int(age), "stale": age > stale_sec}


def job_snapshot(conn: sqlite3.Connection, job: str) -> dict[str, Any]:
    db = get_db()

    def m(key: str) -> str | None:
        return db.get_meta(conn, f"{job}_{key}")

    chunk = m("chunk")
    chunks_total = m("chunks_total")
    return {
        "state": m("state") or "idle",
        "phase": m("phase"),
        "chunk": int(chunk) if chunk else None,
        "chunks_total": int(chunks_total) if chunks_total else None,
        "started_at": m("started_at"),
        "finished_at": m("finished_at"),
        "last_error": m("last_error") or None,
    }
