from __future__ import annotations

from datetime import date, timedelta

from ai_wb.api.data_snapshot import build_coverage, build_readiness, humanize_wb_error
from ai_wb.store.db import Database, utc_now_iso


def test_humanize_ssl():
    h = humanize_wb_error("_ssl.c:993: handshake timed out")
    assert h is not None
    assert "SSL" in h["title"]


def test_coverage_and_readiness(tmp_path):
    db_path = tmp_path / "t.sqlite"
    db = Database(db_path)
    db.migrate()
    now = utc_now_iso()
    today = date.today().isoformat()
    old = (date.today() - timedelta(days=10)).isoformat()
    with db.session() as conn:
        conn.execute(
            "INSERT INTO campaigns(advert_id, name, status, updated_at) VALUES (1, 'A', 9, ?)",
            (now,),
        )
        conn.execute(
            "INSERT INTO budget_snapshots(advert_id, balance_rub, captured_at) VALUES (1, 100, ?)",
            (now,),
        )
        conn.execute(
            "INSERT INTO budget_snapshots(advert_id, balance_rub, captured_at) VALUES (1, 90, ?)",
            (now,),
        )
        conn.execute(
            """
            INSERT INTO stat_days(day, advert_id, nm_id, spend_rub)
            VALUES (?, 1, 0, 100), (?, 1, 0, 50)
            """,
            (today, old),
        )
        db.set_meta(conn, "last_budget_poll_at", now)
        db.set_meta(conn, "last_stats_poll_at", now)
        cov = build_coverage(conn)
        assert cov["stats"]["min_day"] == old
        assert cov["budgets"]["snapshot_count"] == 2
        jobs = {"poll_budgets": {"state": "idle", "last_error": None}}
        fresh_b = {"stale": False}
        fresh_s = {"stale": False}
        r = build_readiness(conn, fresh_b, fresh_s, jobs)
        assert r["launch"]["ready"] is True
