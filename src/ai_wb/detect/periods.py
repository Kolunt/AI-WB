from __future__ import annotations

import json
from datetime import date, timedelta

from ai_wb.config import get_policy
from ai_wb.settings import get_settings
from ai_wb.store.db import get_db, utc_now_iso


def _window_sums(conn, advert_id: int | None, start: date, end: date) -> dict[str, float]:
    q = """
        SELECT SUM(spend_rub) s, SUM(orders) o, SUM(clicks) c, SUM(order_sum_rub) os
        FROM stat_days WHERE day >= ? AND day <= ?
    """
    params: list = [start.isoformat(), end.isoformat()]
    if advert_id is not None:
        q += " AND advert_id = ?"
        params.append(advert_id)
    row = conn.execute(q, params).fetchone()
    spend = float(row["s"] or 0)
    orders = float(row["o"] or 0)
    clicks = float(row["c"] or 0)
    order_sum = float(row["os"] or 0)
    cpc = spend / clicks if clicks else 0
    drr = spend / order_sum if order_sum else 1.0
    return {"spend": spend, "orders": orders, "cpc": cpc, "drr": drr}


def run_period_anomalies() -> list[int]:
    policy = get_policy()
    db = get_db()
    created: list[int] = []
    today = date.today()
    windows = [
        ("1d", today, today, today - timedelta(days=1), today - timedelta(days=1)),
        ("7d", today - timedelta(days=6), today, today - timedelta(days=13), today - timedelta(days=7)),
        ("28d", today - timedelta(days=27), today, today - timedelta(days=55), today - timedelta(days=28)),
    ]
    with db.session() as conn:
        adverts = conn.execute("SELECT DISTINCT advert_id FROM stat_days").fetchall()
        for adv in adverts:
            aid = adv["advert_id"]
            for period, cs, ce, ps, pe in windows:
                cur = _window_sums(conn, aid, cs, ce)
                base = _window_sums(conn, aid, ps, pe)
                if cur["spend"] < 100:
                    continue
                cpc_spike = base["cpc"] > 0 and cur["cpc"] > base["cpc"] * policy.cpc_spike_vs_7d
                drr_bad = cur["drr"] > policy.target_drr and cur["orders"] <= base["orders"]
                spend_up = base["spend"] > 0 and cur["spend"] > base["spend"] * 1.3
                if not (cpc_spike or drr_bad or spend_up):
                    continue
                metric = "cpc_spike" if cpc_spike else ("drr" if drr_bad else "spend_up")
                payload = {"current": cur, "baseline": base, "advert_id": aid}
                now = utc_now_iso()
                cur_ins = conn.execute(
                    """
                    INSERT INTO anomalies(
                        period, metric, rule, advert_id, baseline, current,
                        payload_json, status, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, 'open', ?, ?)
                    """,
                    (
                        period,
                        metric,
                        metric,
                        aid,
                        base.get("spend"),
                        cur.get("spend"),
                        json.dumps(payload),
                        now,
                        now,
                    ),
                )
                created.append(cur_ins.lastrowid)
    return created
