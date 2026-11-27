from __future__ import annotations

import logging

from ai_wb.config import get_policy
from ai_wb.flow import enqueue_event
from ai_wb.store.db import get_db

logger = logging.getLogger(__name__)


def enqueue_pending_anomaly_explains(limit: int) -> int:
    """Queue crew explain for open anomalies without explanation (retry if last run failed)."""
    if limit <= 0:
        return 0
    db = get_db()
    n = 0
    with db.session() as conn:
        rows = conn.execute(
            """
            SELECT a.id FROM anomalies a
            WHERE a.status = 'open'
              AND NOT EXISTS (
                SELECT 1 FROM explanations e WHERE e.anomaly_id = a.id
              )
              AND NOT EXISTS (
                SELECT 1 FROM crew_runs cr
                WHERE cr.crew_name IN ('review_anomaly', 'review_anomaly_lite')
                  AND CAST(json_extract(cr.inputs_json, '$.anomaly_id') AS INTEGER) = a.id
                  AND cr.ok = 1
              )
            ORDER BY a.id ASC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    for row in rows:
        enqueue_event("anomaly_opened", {"anomaly_id": int(row["id"])})
        n += 1
    if n:
        logger.info("enqueued %s anomaly_opened explain jobs", n)
    return n


def enqueue_open_anomaly_explains() -> int:
    """Queue crew explain on startup (policy.bootstrap_anomaly_explain_limit)."""
    limit = get_policy().crew.bootstrap_anomaly_explain_limit
    return enqueue_pending_anomaly_explains(limit)
