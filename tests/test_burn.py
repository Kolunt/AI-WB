from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from ai_wb.config import Policy
from ai_wb.detect.burn import _orders_drr_today, run_burn_detection
from ai_wb.store.db import Database, utc_now_iso


def _iso_ago(minutes: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat()


def test_burn_window_limit_incident(tmp_path, monkeypatch):
    db_path = tmp_path / "t.sqlite"
    db = Database(db_path)
    db.migrate()
    now = utc_now_iso()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    t0 = _iso_ago(20)
    t1 = _iso_ago(5)
    with db.session() as conn:
        db.set_meta(conn, "last_budget_poll_at", now)
        conn.execute(
            "INSERT INTO campaigns(advert_id, name, status, updated_at) VALUES (1, 't', 9, ?)",
            (now,),
        )
        conn.execute(
            "INSERT INTO budget_snapshots(advert_id, balance_rub, captured_at, campaign_status) "
            "VALUES (1, 5000, ?, 9)",
            (now,),
        )
        conn.execute(
            """
            INSERT INTO daily_limit_snapshots(advert_id, daily_limit_rub, captured_at)
            VALUES (1, 10000, ?)
            """,
            (now,),
        )
        conn.execute(
            """
            INSERT INTO spend_intraday_snapshots(
                advert_id, day, spend_cumulative_rub, orders, order_sum_rub, clicks, captured_at
            ) VALUES (1, ?, 500, 0, 0, 0, ?), (1, ?, 2000, 0, 0, 0, ?)
            """,
            (today, t0, today, t1),
        )
        conn.execute(
            """
            INSERT INTO spend_intraday_snapshots(
                advert_id, day, spend_cumulative_rub, orders, order_sum_rub, clicks, captured_at
            ) VALUES (2, ?, 100, 0, 0, 0, ?)
            """,
            (today, t1),
        )
        conn.execute(
            "INSERT INTO campaigns(advert_id, name, status, updated_at) VALUES (2, 'o', 9, ?)",
            (now,),
        )

    import ai_wb.detect.burn as burn_mod
    import ai_wb.settings as settings_mod

    policy = Policy(
        burn_share_threshold=0.3,
        burn_window_minutes=15,
        burn_min_spend_window_rub=500,
        burn_daily_limit_pct_window=0.15,
        hours_to_empty_threshold=100,
        hourly_burst_multiplier=100,
    )
    monkeypatch.setattr(burn_mod, "get_policy", lambda: policy)
    monkeypatch.setattr(burn_mod, "enqueue_event", lambda *a, **k: None)
    monkeypatch.setattr(settings_mod, "get_settings", lambda: settings_mod.Settings(database_path=db_path))
    monkeypatch.setattr(burn_mod, "get_db", lambda: db)

    created = run_burn_detection()
    assert len(created) == 1
    with db.session() as conn:
        row = conn.execute(
            "SELECT payload_json, rule FROM anomalies WHERE id = ?", (created[0],)
        ).fetchone()
        assert row["rule"] == "burn"
        payload = json.loads(row["payload_json"])
    assert payload["spend_window_rub"] == 1500
    assert payload["pct_of_daily_limit"] == 0.15


def test_orders_drr_today_null_without_order_sum(tmp_path):
    db = Database(tmp_path / "drr.sqlite")
    db.migrate()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    with db.session() as conn:
        conn.execute(
            """
            INSERT INTO stat_days(day, advert_id, nm_id, spend_rub, orders, order_sum_rub)
            VALUES (?, 1, 10, 100, 0, 0)
            """,
            (today,),
        )
        orders, drr = _orders_drr_today(conn, 1, today)
    assert orders == 0
    assert drr is None
