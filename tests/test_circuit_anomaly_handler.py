from __future__ import annotations

from ai_wb.crews.review import handle_anomaly_opened
from ai_wb.llm.circuit import pause, snapshot
from ai_wb.store.db import Database, utc_now_iso


def test_handle_anomaly_opened_defers_when_paused(tmp_path, monkeypatch):
    db = Database(tmp_path / "h.sqlite")
    db.migrate()
    import ai_wb.store.db as db_mod

    db_mod._db = db
    now = utc_now_iso()
    with db.session() as conn:
        conn.execute(
            """
            INSERT INTO anomalies(id, period, metric, advert_id, status, created_at)
            VALUES (9, 'day', 'burn', 1, 'open', ?)
            """,
            (now,),
        )
    pause("paused")
    ran = False

    def fake_explain(*_a, **_k):
        nonlocal ran
        ran = True

    monkeypatch.setattr("ai_wb.crews.review._explain_anomaly", fake_explain)
    handle_anomaly_opened({"anomaly_id": 9})
    assert not ran
    assert snapshot()["deferred_count"] >= 1
