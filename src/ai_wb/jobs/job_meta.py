from __future__ import annotations

import sqlite3

from ai_wb.store.db import get_db, utc_now_iso


def job_begin(conn: sqlite3.Connection, job: str, phase: str | None = None) -> None:
    db = get_db()
    now = utc_now_iso()
    db.set_meta(conn, f"{job}_state", "running")
    db.set_meta(conn, f"{job}_started_at", now)
    db.set_meta(conn, f"{job}_last_error", "")
    if phase:
        job_phase(conn, job, phase)


def job_phase(conn: sqlite3.Connection, job: str, phase: str) -> None:
    get_db().set_meta(conn, f"{job}_phase", phase)


def job_progress(
    conn: sqlite3.Connection,
    job: str,
    chunk: int,
    chunks_total: int,
) -> None:
    db = get_db()
    db.set_meta(conn, f"{job}_chunk", str(chunk))
    db.set_meta(conn, f"{job}_chunks_total", str(chunks_total))


def clear_stale_job_states() -> None:
    """After process restart, APScheduler jobs are gone but meta may still say running."""
    db = get_db()
    with db.session() as conn:
        for job in ("poll_budgets", "poll_stats", "poll_stocks", "backfill_stats"):
            if db.get_meta(conn, f"{job}_state") == "running":
                db.set_meta(conn, f"{job}_state", "idle")


def job_end(
    conn: sqlite3.Connection,
    job: str,
    ok: bool = True,
    error: str | None = None,
) -> None:
    db = get_db()
    now = utc_now_iso()
    state = "idle" if ok else "error"
    db.set_meta(conn, f"{job}_state", state)
    db.set_meta(conn, f"{job}_finished_at", now)
    if error:
        db.set_meta(conn, f"{job}_last_error", error[:500])
