from __future__ import annotations

import sqlite3
from datetime import date

from ai_wb.jobs.snapshot_retention import prune_old_snapshots
from ai_wb.store.db import utc_now_iso


def write_spend_intraday_snapshots(conn: sqlite3.Connection, day: str | None = None) -> int:
    """Record cumulative today spend per advert from stat_days after poll_stats."""
    day = day or date.today().isoformat()
    now = utc_now_iso()
    rows = conn.execute(
        """
        SELECT advert_id,
               SUM(spend_rub) AS spend,
               SUM(orders) AS orders,
               SUM(order_sum_rub) AS order_sum,
               SUM(clicks) AS clicks
        FROM stat_days
        WHERE day = ?
        GROUP BY advert_id
        """,
        (day,),
    ).fetchall()
    written = 0
    for r in rows:
        conn.execute(
            """
            INSERT INTO spend_intraday_snapshots(
                advert_id, day, spend_cumulative_rub, orders, order_sum_rub, clicks, captured_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                int(r["advert_id"]),
                day,
                float(r["spend"] or 0),
                int(r["orders"] or 0),
                float(r["order_sum"] or 0),
                int(r["clicks"] or 0),
                now,
            ),
        )
        written += 1
    prune_old_snapshots(conn)
    return written
