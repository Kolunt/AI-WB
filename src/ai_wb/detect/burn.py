from __future__ import annotations



import json

from datetime import datetime, timedelta, timezone



from ai_wb.config import get_policy

from ai_wb.detect.economics import campaign_margin_today

from ai_wb.flow import enqueue_event

from ai_wb.store.db import get_db, utc_now_iso





def _fresh_budget_data(conn) -> bool:

    db = get_db()

    last = db.get_meta(conn, "last_budget_poll_at")

    if not last:

        return False

    try:

        t = datetime.fromisoformat(last.replace("Z", "+00:00"))

    except ValueError:

        return False

    if t.tzinfo is None:

        t = t.replace(tzinfo=timezone.utc)

    return datetime.now(timezone.utc) - t < timedelta(minutes=10)





def _spend_since_midnight(conn, advert_id: int, today: str) -> float:

    rows = conn.execute(

        """

        SELECT balance_rub, captured_at FROM budget_snapshots

        WHERE advert_id = ? AND captured_at >= ?

        ORDER BY captured_at ASC

        """,

        (advert_id, today),

    ).fetchall()

    if len(rows) < 2:

        return 0.0

    total = 0.0

    prev_bal = float(rows[0]["balance_rub"])

    for row in rows[1:]:

        bal = float(row["balance_rub"])

        if bal < prev_bal:

            total += prev_bal - bal

        prev_bal = bal

    return total





def _burn_rate_per_hour(conn, advert_id: int) -> float:

    rows = conn.execute(

        """

        SELECT balance_rub, captured_at FROM budget_snapshots

        WHERE advert_id = ? ORDER BY captured_at DESC LIMIT 5

        """,

        (advert_id,),

    ).fetchall()

    if len(rows) < 2:

        return 0.0

    newest, oldest = rows[0], rows[-1]

    try:

        t1 = datetime.fromisoformat(newest["captured_at"].replace("Z", "+00:00"))

        t0 = datetime.fromisoformat(oldest["captured_at"].replace("Z", "+00:00"))

    except ValueError:

        return 0.0

    if t1.tzinfo is None:

        t1 = t1.replace(tzinfo=timezone.utc)

    if t0.tzinfo is None:

        t0 = t0.replace(tzinfo=timezone.utc)

    hours = max((t1 - t0).total_seconds() / 3600, 1 / 60)

    spend = max(0.0, float(oldest["balance_rub"]) - float(newest["balance_rub"]))

    return spend / hours





def _orders_drr_today(conn, advert_id: int, today: str) -> tuple[int, float | None]:

    row = conn.execute(

        """

        SELECT SUM(orders) as o, SUM(spend_rub) as s, SUM(order_sum_rub) as os

        FROM stat_days WHERE advert_id = ? AND day = ?

        """,

        (advert_id, today),

    ).fetchone()

    orders = int(row["o"] or 0)

    spend = float(row["s"] or 0)

    order_sum = float(row["os"] or 0)

    drr = (spend / order_sum) if order_sum > 0 else None

    return orders, drr





def _latest_daily_limit(conn, advert_id: int) -> float | None:

    row = conn.execute(

        """

        SELECT daily_limit_rub FROM daily_limit_snapshots

        WHERE advert_id = ? ORDER BY captured_at DESC LIMIT 1

        """,

        (advert_id,),

    ).fetchone()

    if not row or row["daily_limit_rub"] is None:

        return None

    return float(row["daily_limit_rub"])





def _parse_ts(ts: str) -> datetime | None:

    try:

        t = datetime.fromisoformat(ts.replace("Z", "+00:00"))

        if t.tzinfo is None:

            t = t.replace(tzinfo=timezone.utc)

        return t

    except ValueError:

        return None





def _spend_window_rub(conn, advert_id: int, day: str, window_minutes: int) -> tuple[float, bool]:

    """Delta cumulative spend over window; returns (rub, data_stale)."""

    now = datetime.now(timezone.utc)

    cutoff = now - timedelta(minutes=window_minutes)

    rows = conn.execute(

        """

        SELECT spend_cumulative_rub, captured_at FROM spend_intraday_snapshots

        WHERE advert_id = ? AND day = ?

        ORDER BY captured_at ASC

        """,

        (advert_id, day),

    ).fetchall()

    if len(rows) < 2:

        return 0.0, True

    latest = rows[-1]

    latest_t = _parse_ts(latest["captured_at"])

    if latest_t is None or (now - latest_t) > timedelta(minutes=window_minutes * 2):

        return 0.0, True

    cum_now = float(latest["spend_cumulative_rub"])

    cum_then = cum_now

    for row in reversed(rows[:-1]):

        t = _parse_ts(row["captured_at"])

        if t and t <= cutoff:

            cum_then = float(row["spend_cumulative_rub"])

            break

    return max(0.0, cum_now - cum_then), False





def run_burn_detection() -> list[int]:

    policy = get_policy()

    db = get_db()

    created: list[int] = []

    today = datetime.now().strftime("%Y-%m-%d")

    window_min = int(policy.burn_window_minutes)

    with db.session() as conn:

        if not _fresh_budget_data(conn):

            return created



        active = conn.execute(

            "SELECT advert_id FROM campaigns WHERE status = 9"

        ).fetchall()

        active_ids = {int(r["advert_id"]) for r in active}

        if not active_ids:

            return created



        spend_windows: dict[int, float] = {}

        for aid in active_ids:

            sw, stale = _spend_window_rub(conn, aid, today, window_min)

            if not stale:

                spend_windows[aid] = sw

        total_window = sum(spend_windows.values())

        if total_window <= 0:

            total_window = 0.0



        adverts = conn.execute(

            "SELECT b.advert_id, b.balance_rub FROM budget_snapshots b "

            "INNER JOIN (SELECT advert_id, MAX(captured_at) AS m FROM budget_snapshots GROUP BY advert_id) x "

            "ON b.advert_id = x.advert_id AND b.captured_at = x.m"

        ).fetchall()



        for a in adverts:

            aid = int(a["advert_id"])

            if aid not in active_ids:

                continue

            balance = float(a["balance_rub"])

            spend_window, data_stale = _spend_window_rub(conn, aid, today, window_min)

            share = spend_window / total_window if total_window > 0 else 0.0

            if share < policy.burn_share_threshold and total_window > 0:

                continue



            rate = _burn_rate_per_hour(conn, aid)

            hours_left = balance / rate if rate > 0 else 999

            orders, drr = _orders_drr_today(conn, aid, today)

            spend_day = float(

                conn.execute(

                    "SELECT SUM(spend_rub) FROM stat_days WHERE advert_id = ? AND day = ?",

                    (aid, today),

                ).fetchone()[0]

                or 0

            )

            daily_limit = _latest_daily_limit(conn, aid)

            hourly_norm = (daily_limit / 24.0) if daily_limit else policy.daily_ad_budget_rub / 24.0



            pct_limit = (

                spend_window / daily_limit if daily_limit and daily_limit > 0 else None

            )

            window_burn = (

                spend_window >= policy.burn_min_spend_window_rub

                and daily_limit is not None

                and pct_limit is not None

                and pct_limit >= policy.burn_daily_limit_pct_window

            )

            hour_burst = rate > hourly_norm * policy.hourly_burst_multiplier

            empty_soon = hours_left < policy.hours_to_empty_threshold and rate > 0

            bad_efficiency = (

                spend_day >= policy.min_spend_no_orders_rub and orders == 0

            ) or (drr is not None and drr > policy.target_drr)



            margin = campaign_margin_today(conn, aid, today)

            bad_margin = (

                margin["margin_estimated"]

                and margin["margin_ratio"] is not None

                and margin["margin_ratio"] < policy.min_margin_ratio

                and margin["ad_spend_today"] >= policy.min_spend_no_orders_rub

            )



            if not (window_burn or empty_soon or hour_burst or bad_efficiency or bad_margin):

                continue



            existing = conn.execute(
                """
                SELECT id FROM anomalies
                WHERE advert_id = ? AND rule = 'burn' AND status IN ('open', 'explained')
                """,
                (aid,),
            ).fetchone()

            if existing:

                continue



            payload = {

                "advert_id": aid,

                "burn_window_minutes": window_min,

                "spend_window_rub": spend_window,

                "share_of_cabinet": share,

                "daily_limit_rub": daily_limit,

                "pct_of_daily_limit": pct_limit,

                "balance_rub": balance,

                "hours_to_empty": hours_left,

                "burn_rate_per_hour": rate,

                "orders_today": orders,

                "drr_today": drr,

                "spend_today_rub": spend_day,

                "gross_profit_today": margin["gross_profit_today"],

                "net_after_ads_today": margin["net_after_ads_today"],

                "margin_ratio": margin["margin_ratio"],

                "sku_coverage": margin["sku_coverage"],

                "margin_estimated": margin["margin_estimated"],

                "data_stale": data_stale,

            }

            now = utc_now_iso()

            cur = conn.execute(
                """
                INSERT INTO anomalies(
                    period, metric, rule, advert_id, baseline, current,
                    payload_json, status, created_at, updated_at
                )
                VALUES ('intraday', 'burn', 'burn', ?, ?, ?, ?, 'open', ?, ?)
                """,
                (
                    aid,
                    spend_window,
                    spend_window,
                    json.dumps(payload),
                    now,
                    now,
                ),
            )

            created.append(cur.lastrowid)

    for anomaly_id in created:
        enqueue_event("anomaly_opened", {"anomaly_id": anomaly_id})

    return created


