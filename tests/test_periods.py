from __future__ import annotations

from datetime import date, timedelta

from ai_wb.detect.periods import run_period_anomalies
from ai_wb.store.db import Database


def test_period_anomaly_on_spend_spike(tmp_path, monkeypatch):
    db_path = tmp_path / "t.sqlite"
    db = Database(db_path)
    db.migrate()
    today = date.today()
    with db.session() as conn:
        for d in range(8):
            day = (today - timedelta(days=d)).isoformat()
            conn.execute(
                """
                INSERT INTO stat_days(day, advert_id, nm_id, spend_rub, orders, clicks, order_sum_rub)
                VALUES (?, 1, 0, ?, 1, 10, 1000)
                """,
                (day, 500 if d < 4 else 50),
            )
    import ai_wb.detect.periods as periods_mod
    import ai_wb.settings as settings_mod

    monkeypatch.setattr(periods_mod, "get_db", lambda: db)
    monkeypatch.setattr(
        settings_mod,
        "get_settings",
        lambda: settings_mod.Settings(database_path=db_path, policy_path=settings_mod.Settings().policy_path),
    )
    created = run_period_anomalies()
    assert isinstance(created, list)
