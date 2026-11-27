from __future__ import annotations

import logging
from datetime import date, timedelta

from ai_wb.config import get_policy
from ai_wb.jobs.job_meta import job_begin, job_end
from ai_wb.jobs.spend_snapshots import write_spend_intraday_snapshots
from ai_wb.jobs.stats_ingest import ingest_fullstats_camps
from ai_wb.store.db import get_db, utc_now_iso
from ai_wb.wb.client import get_wb_client

logger = logging.getLogger(__name__)

JOB = "poll_stats"


def poll_stats() -> None:
    client = get_wb_client()
    db = get_db()
    try:
        with db.session() as conn:
            job_begin(conn, JOB)
            rows = conn.execute(
                "SELECT advert_id FROM campaigns WHERE status IN (7, 9, 11)"
            ).fetchall()
        ids = [r["advert_id"] for r in rows]
        if not ids:
            with db.session() as conn:
                job_end(conn, JOB, ok=True)
            return
        policy = get_policy()
        end = date.today()
        begin = end - timedelta(days=policy.stats_poll_window_days)
        begin_s, end_s = begin.isoformat(), end.isoformat()
        for chunk_start in range(0, len(ids), 50):
            chunk = ids[chunk_start : chunk_start + 50]
            stats = client.get_fullstats(chunk, begin_s, end_s)
            with db.session() as conn:
                ingest_fullstats_camps(conn, stats, end_s)
                write_spend_intraday_snapshots(conn, end_s)
                db.set_meta(conn, "last_stats_poll_at", utc_now_iso())
        with db.session() as conn:
            job_end(conn, JOB, ok=True)
    except Exception as e:
        logger.exception("poll_stats failed: %s", e)
        with db.session() as conn:
            job_end(conn, JOB, ok=False, error=str(e))
        raise
    logger.info("poll_stats done")
