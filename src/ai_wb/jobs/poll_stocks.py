from __future__ import annotations

import logging

from ai_wb.jobs.job_meta import job_begin, job_end
from ai_wb.store.db import get_db, utc_now_iso
from ai_wb.wb.client import get_wb_client

logger = logging.getLogger(__name__)

JOB = "poll_stocks"


def poll_stocks() -> None:
    client = get_wb_client()
    db = get_db()
    now = utc_now_iso()
    try:
        with db.session() as conn:
            job_begin(conn, JOB)
        offset = 0
        limit = 1000
        totals: dict[int, int] = {}
        while True:
            rows = client.fetch_wb_warehouse_stocks(offset=offset, limit=limit)
            if not rows:
                break
            for r in rows:
                nm = r.get("nmId") or r.get("nm_id") or r.get("nmID")
                qty = r.get("quantity") or r.get("qty") or r.get("stock") or 0
                if nm is not None:
                    totals[int(nm)] = totals.get(int(nm), 0) + int(qty)
            if len(rows) < limit:
                break
            offset += limit
        with db.session() as conn:
            for nm_id, qty in totals.items():
                conn.execute(
                    "INSERT INTO stock_snapshots(nm_id, qty, captured_at) VALUES (?, ?, ?)",
                    (nm_id, qty, now),
                )
            db.set_meta(conn, "last_stocks_poll_at", now)
            job_end(conn, JOB, ok=True)
    except Exception as e:
        logger.exception("poll_stocks failed: %s", e)
        with db.session() as conn:
            job_end(conn, JOB, ok=False, error=str(e))
        raise
    logger.info("poll_stocks done, nms=%s", len(totals))
