from __future__ import annotations

from ai_wb.detect.metrics import campaign_stat_rollups
from ai_wb.store.db import Database, utc_now_iso


def test_campaign_stat_rollups_aggregates_and_rates(tmp_path):
    db = Database(tmp_path / "t.sqlite")
    db.migrate()
    now = utc_now_iso()
    with db.session() as conn:
        conn.execute(
            "INSERT INTO campaigns(advert_id, name, status, updated_at) VALUES (1, 'A', 9, ?)",
            (now,),
        )
        conn.execute(
            """
            INSERT INTO stat_days(day, advert_id, nm_id, views, clicks, orders, spend_rub, order_sum_rub)
            VALUES ('2026-01-01', 1, 100, 100, 10, 2, 50, 200),
                   ('2026-01-02', 1, 100, 0, 0, 0, 0, 0)
            """
        )
        r = campaign_stat_rollups(conn, 1, "2026-01-01", "2026-01-02")
    assert r["views"] == 100
    assert r["clicks"] == 10
    assert r["orders"] == 2
    assert r["spend"] == 50.0
    assert r["order_sum"] == 200.0
    assert r["ctr"] == 0.1
    assert r["drr"] == 0.25

    with db.session() as conn:
        empty = campaign_stat_rollups(conn, 1, "2025-01-01", "2025-01-01")
    assert empty["ctr"] is None
    assert empty["drr"] is None

