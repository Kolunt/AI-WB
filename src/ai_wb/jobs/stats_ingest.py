from __future__ import annotations

import sqlite3
from typing import Any


def ingest_stats_row(
    conn: sqlite3.Connection, day: str, advert_id: int, nm_id: int | None, row: dict
) -> None:
    views = int(row.get("views") or row.get("shows") or 0)
    clicks = int(row.get("clicks") or 0)
    spend = float(row.get("sum") or row.get("spend") or row.get("sum_price") or 0)
    orders = int(row.get("orders") or row.get("atbs") or 0)
    order_sum = float(row.get("sum_price") or row.get("orderSum") or 0)
    conn.execute(
        """
        INSERT INTO stat_days(day, advert_id, nm_id, views, clicks, spend_rub, orders, order_sum_rub)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(day, advert_id, nm_id) DO UPDATE SET
          views=excluded.views, clicks=excluded.clicks, spend_rub=excluded.spend_rub,
          orders=excluded.orders, order_sum_rub=excluded.order_sum_rub
        """,
        (day, advert_id, nm_id or 0, views, clicks, spend, orders, order_sum),
    )


def ingest_fullstats_camps(conn: sqlite3.Connection, stats: list[dict[str, Any]], end_fallback: str) -> None:
    for camp in stats:
        advert_id = int(camp.get("advertId") or camp.get("id") or 0)
        days = camp.get("days") or camp.get("stats") or []
        if isinstance(days, dict):
            days = [days]
        for d in days:
            day = (d.get("date") or d.get("day") or end_fallback)[:10]
            apps = d.get("apps") or d.get("nms") or []
            if not apps:
                ingest_stats_row(conn, day, advert_id, None, d)
            else:
                for app in apps:
                    nm = app.get("nmId") or app.get("nm_id")
                    ingest_stats_row(conn, day, advert_id, int(nm) if nm else None, app)
