from __future__ import annotations

from ai_wb.detect.economics import campaign_margin_today
from ai_wb.store.db import Database, utc_now_iso


def test_margin_with_full_sku_coverage(tmp_path):
    db = Database(tmp_path / "t.sqlite")
    db.migrate()
    day = "2026-10-13"
    now = utc_now_iso()
    with db.session() as conn:
        conn.execute(
            "INSERT INTO sku(nm_id, cost_rub) VALUES (100, 100.0), (200, 50.0)"
        )
        conn.execute(
            """
            INSERT INTO stat_days(day, advert_id, nm_id, spend_rub, orders, order_sum_rub)
            VALUES (?, 1, 100, 500, 2, 1000), (?, 1, 200, 300, 4, 800)
            """,
            (day, day),
        )
        m = campaign_margin_today(conn, 1, day)
    assert m["revenue_today"] == 1800
    assert m["cogs_today"] == 400
    assert m["gross_profit_today"] == 1400
    assert m["ad_spend_today"] == 800
    assert m["net_after_ads_today"] == 600
    assert m["margin_estimated"] is True
    assert m["margin_ratio"] == 600 / 1800


def test_margin_partial_sku_not_estimated(tmp_path):
    db = Database(tmp_path / "t.sqlite")
    db.migrate()
    day = "2026-10-13"
    with db.session() as conn:
        conn.execute("INSERT INTO sku(nm_id, cost_rub) VALUES (100, 100.0)")
        conn.execute(
            """
            INSERT INTO stat_days(day, advert_id, nm_id, spend_rub, orders, order_sum_rub)
            VALUES (?, 1, 100, 100, 1, 500), (?, 1, 999, 100, 1, 500)
            """,
            (day, day),
        )
        m = campaign_margin_today(conn, 1, day)
    assert m["margin_estimated"] is False
