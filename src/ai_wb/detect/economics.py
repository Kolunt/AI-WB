from __future__ import annotations

import sqlite3

from ai_wb.config import get_policy


def campaign_margin_today(conn: sqlite3.Connection, advert_id: int, day: str) -> dict:
    """Estimate gross profit and net after ads from stat_days + sku costs."""
    policy = get_policy()
    rows = conn.execute(
        """
        SELECT nm_id, orders, order_sum_rub, spend_rub
        FROM stat_days
        WHERE advert_id = ? AND day = ? AND nm_id > 0
        """,
        (advert_id, day),
    ).fetchall()
    revenue = 0.0
    cogs = 0.0
    revenue_with_cost = 0.0
    ad_spend = 0.0
    orders_total = 0
    for r in rows:
        orders = int(r["orders"] or 0)
        order_sum = float(r["order_sum_rub"] or 0)
        spend = float(r["spend_rub"] or 0)
        ad_spend += spend
        orders_total += orders
        revenue += order_sum
        sku = conn.execute(
            "SELECT cost_rub FROM sku WHERE nm_id = ?", (int(r["nm_id"]),)
        ).fetchone()
        if sku and orders > 0:
            cogs += orders * float(sku["cost_rub"])
            revenue_with_cost += order_sum

    agg = conn.execute(
        """
        SELECT SUM(spend_rub) AS s, SUM(orders) AS o, SUM(order_sum_rub) AS os
        FROM stat_days WHERE advert_id = ? AND day = ?
        """,
        (advert_id, day),
    ).fetchone()
    if agg:
        ad_spend = float(agg["s"] or ad_spend)
        if orders_total == 0:
            orders_total = int(agg["o"] or 0)
        if revenue == 0:
            revenue = float(agg["os"] or 0)

    gross_profit = revenue - cogs
    net_after_ads = gross_profit - ad_spend
    margin_ratio = net_after_ads / revenue if revenue > 0 else None
    sku_coverage = revenue_with_cost / revenue if revenue > 0 else 0.0
    margin_estimated = sku_coverage >= policy.margin_sku_coverage_min and revenue > 0

    return {
        "revenue_today": revenue,
        "cogs_today": cogs,
        "gross_profit_today": gross_profit,
        "ad_spend_today": ad_spend,
        "net_after_ads_today": net_after_ads,
        "margin_ratio": margin_ratio,
        "sku_coverage": sku_coverage,
        "margin_estimated": margin_estimated,
        "orders_today": orders_total,
    }
