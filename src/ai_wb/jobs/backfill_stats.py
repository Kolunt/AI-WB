from __future__ import annotations

import logging
import threading
from datetime import date, timedelta

from ai_wb.config import get_policy
from ai_wb.jobs.job_meta import job_begin, job_end, job_phase, job_progress
from ai_wb.jobs.stats_ingest import ingest_fullstats_camps
from ai_wb.settings import get_settings
from ai_wb.store.db import get_db, utc_now_iso
from ai_wb.wb.client import get_wb_client

logger = logging.getLogger(__name__)

JOB = "backfill_stats"
_backfill_lock = threading.Lock()
_backfill_running = False

SAFE_MAX_DAYS = 730
AUTO_START_DELAY_SEC = 45.0


def _backfill_earliest_day(max_days: int) -> date:
    capped = max_days if max_days > 0 else SAFE_MAX_DAYS
    capped = min(capped, SAFE_MAX_DAYS)
    return date.today() - timedelta(days=capped)


def stats_backfill_pending(conn) -> bool:
    """True while history backfill should continue toward stats_backfill_max_days."""
    db = get_db()
    if db.get_meta(conn, "stats_backfill_api_limit") == "1":
        return False
    policy = get_policy()
    earliest = _backfill_earliest_day(policy.stats_backfill_max_days)
    cursor_s = db.get_meta(conn, "stats_backfill_cursor_end")
    if not cursor_s:
        row = conn.execute("SELECT MIN(day) AS mn FROM stat_days").fetchone()
        if not row or not row["mn"]:
            return True
        try:
            min_day = date.fromisoformat(str(row["mn"])[:10])
        except ValueError:
            return True
        return min_day > earliest
    try:
        cursor_day = date.fromisoformat(cursor_s[:10])
    except ValueError:
        return True
    return cursor_day > earliest


def build_backfill_snapshot(conn) -> dict:
    from ai_wb.api.poll_meta import job_snapshot

    db = get_db()
    policy = get_policy()
    earliest = _backfill_earliest_day(policy.stats_backfill_max_days)
    api_limit_raw = db.get_meta(conn, "stats_backfill_api_limit")
    return {
        "cursor_end": db.get_meta(conn, "stats_backfill_cursor_end"),
        "completed_at": db.get_meta(conn, "stats_backfill_completed_at"),
        "api_limit": api_limit_raw == "1",
        "pending": stats_backfill_pending(conn),
        "target_earliest_day": earliest.isoformat(),
        "job": job_snapshot(conn, JOB),
    }


def maybe_auto_start_stats_backfill() -> tuple[bool, str]:
    policy = get_policy()
    if not policy.stats_backfill_auto_on_startup:
        return False, "auto backfill disabled"
    db = get_db()
    with db.session() as conn:
        if not _campaign_ids(conn):
            return False, "no campaigns"
        if not stats_backfill_pending(conn):
            return False, "backfill up to date"
    ok, msg = start_backfill_stats_async()
    if ok:
        logger.info("auto stats backfill: %s", msg)
    return ok, msg


def schedule_auto_start_stats_backfill(delay_sec: float = AUTO_START_DELAY_SEC) -> None:
    def _run() -> None:
        try:
            ok, msg = maybe_auto_start_stats_backfill()
            if not ok:
                logger.info("auto stats backfill skipped: %s", msg)
        except Exception:
            logger.exception("auto stats backfill failed")

    threading.Timer(delay_sec, _run).start()


def _campaign_ids(conn) -> list[int]:
    rows = conn.execute(
        "SELECT advert_id FROM campaigns WHERE status IN (7, 9, 11)"
    ).fetchall()
    return [int(r["advert_id"]) for r in rows]


def run_backfill_stats() -> None:
    global _backfill_running
    policy = get_policy()
    chunk_days = max(1, policy.stats_backfill_chunk_days)
    client = get_wb_client()
    db = get_db()
    today = date.today()
    earliest = _backfill_earliest_day(policy.stats_backfill_max_days)

    try:
        with db.session() as conn:
            cursor_s = db.get_meta(conn, "stats_backfill_cursor_end")
            if cursor_s:
                window_end = date.fromisoformat(cursor_s) - timedelta(days=1)
            else:
                window_end = today
            job_begin(conn, JOB, phase="window")
            ids = _campaign_ids(conn)
        if not ids:
            with db.session() as conn:
                job_end(conn, JOB, ok=True)
            return

        total_windows = max(1, (window_end - earliest).days // chunk_days + 1)
        window_idx = 0
        api_limit_reached = False

        while window_end >= earliest and not api_limit_reached:
            window_start = max(earliest, window_end - timedelta(days=chunk_days - 1))
            begin_s, end_s = window_start.isoformat(), window_end.isoformat()
            window_idx += 1
            with db.session() as conn:
                job_phase(conn, JOB, "window")
                job_progress(conn, JOB, window_idx, total_windows)

            chunk_total = (len(ids) + 49) // 50
            got_data = False
            for ci, chunk_start in enumerate(range(0, len(ids), 50)):
                chunk = ids[chunk_start : chunk_start + 50]
                with db.session() as conn:
                    job_phase(conn, JOB, "campaigns")
                    job_progress(conn, JOB, ci + 1, chunk_total)
                stats = client.get_fullstats(chunk, begin_s, end_s)
                if stats:
                    got_data = True
                    with db.session() as conn:
                        ingest_fullstats_camps(conn, stats, end_s)
                elif window_end < today - timedelta(days=7):
                    api_limit_reached = True
                    logger.info("backfill: API limit near %s..%s", begin_s, end_s)
                    break

            with db.session() as conn:
                db.set_meta(conn, "stats_backfill_cursor_end", window_start.isoformat())

            if not got_data and window_end < today - timedelta(days=14):
                api_limit_reached = True
                break
            window_end = window_start - timedelta(days=1)

        with db.session() as conn:
            db.set_meta(conn, "stats_backfill_completed_at", utc_now_iso())
            if api_limit_reached:
                db.set_meta(conn, "stats_backfill_api_limit", "1")
            job_end(conn, JOB, ok=True)
        logger.info("backfill_stats done")
    except Exception as e:
        logger.exception("backfill_stats failed: %s", e)
        with db.session() as conn:
            job_end(conn, JOB, ok=False, error=str(e))
        raise
    finally:
        with _backfill_lock:
            _backfill_running = False


def start_backfill_stats_async() -> tuple[bool, str]:
    global _backfill_running
    db = get_db()
    with db.session() as conn:
        if db.get_meta(conn, "poll_stats_state") == "running":
            return False, "poll_stats is running"
        if db.get_meta(conn, "backfill_stats_state") == "running":
            return False, "backfill already running"
    with _backfill_lock:
        if _backfill_running:
            return False, "backfill already running"
        _backfill_running = True
    t = threading.Thread(target=run_backfill_stats, daemon=True, name="backfill-stats")
    t.start()
    return True, "started"
