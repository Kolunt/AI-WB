from __future__ import annotations

import sqlite3

from ai_wb.config import get_policy
from ai_wb.detect.burn import _latest_daily_limit, _spend_window_rub
from ai_wb.detect.economics import campaign_margin_today


def campaign_stat_rollups(
    conn: sqlite3.Connection, advert_id: int, day_from: str, day_to: str
) -> dict:
    row = conn.execute(
        """
        SELECT
          COALESCE(SUM(views), 0) AS views,
          COALESCE(SUM(clicks), 0) AS clicks,
          COALESCE(SUM(orders), 0) AS orders,
          COALESCE(SUM(spend_rub), 0) AS spend,
          COALESCE(SUM(order_sum_rub), 0) AS order_sum
        FROM stat_days
        WHERE advert_id = ? AND day >= ? AND day <= ?
        """,
        (advert_id, day_from, day_to),
    ).fetchone()
    views = int(row["views"] or 0)
    clicks = int(row["clicks"] or 0)
    orders = int(row["orders"] or 0)
    spend = float(row["spend"] or 0)
    order_sum = float(row["order_sum"] or 0)
    ctr = (clicks / views) if views > 0 else None
    drr = (spend / order_sum) if order_sum > 0 else None
    return {
        "views": views,
        "clicks": clicks,
        "orders": orders,
        "spend": spend,
        "order_sum": order_sum,
        "ctr": ctr,
        "drr": drr,
    }


def campaign_dashboard_metrics(conn: sqlite3.Connection, advert_id: int, day: str) -> dict:
    policy = get_policy()
    window = int(policy.burn_window_minutes)
    spend_window, _stale = _spend_window_rub(conn, advert_id, day, window)
    margin = campaign_margin_today(conn, advert_id, day)
    daily_limit = _latest_daily_limit(conn, advert_id)
    return {
        "daily_limit_rub": daily_limit,
        "spend_window_rub": spend_window,
        "burn_window_minutes": window,
        "margin_ratio_today": margin["margin_ratio"],
        "net_after_ads_today": margin["net_after_ads_today"],
        "margin_estimated": margin["margin_estimated"],
    }
