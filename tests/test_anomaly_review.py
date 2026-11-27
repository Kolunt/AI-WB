from __future__ import annotations

import json

from ai_wb.anomalies.review import submit_anomaly_review
from ai_wb.store.db import Database, utc_now_iso


def test_review_confirmed_creates_incident_and_memory_queue(tmp_path):
    db_path = tmp_path / "t.sqlite"
    db = Database(db_path)
    db.migrate()
    now = utc_now_iso()
    with db.session() as conn:
        conn.execute(
            """
            INSERT INTO anomalies(
                period, metric, rule, advert_id, baseline, current,
                payload_json, status, created_at, updated_at
            )
            VALUES ('intraday', 'burn', 'burn', 1, 100, 500, ?, 'explained', ?, ?)
            """,
            (json.dumps({"spend_window_rub": 500}), now, now),
        )
        aid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            """
            INSERT INTO explanations(incident_id, anomaly_id, text, action, payload_json, created_at)
            VALUES (NULL, ?, 'agent text', 'no_action', '{}', ?)
            """,
            (aid, now),
        )

    import ai_wb.anomalies.review as rev_mod
    import ai_wb.store.db as db_mod

    db_mod._db = db
    result = submit_anomaly_review(aid, "confirmed", "Реальный слив, снижаем лимит")
    assert result["incident_id"] is not None
    with db.session() as conn:
        rev = conn.execute("SELECT verdict FROM case_reviews WHERE anomaly_id = ?", (aid,)).fetchone()
        assert rev["verdict"] == "confirmed"
        q = conn.execute(
            "SELECT source_type FROM memory_index_queue WHERE source_type = 'labeled_case'"
        ).fetchone()
        assert q is not None


def test_review_rejected_no_incident(tmp_path):
    db_path = tmp_path / "t.sqlite"
    db = Database(db_path)
    db.migrate()
    now = utc_now_iso()
    with db.session() as conn:
        conn.execute(
            """
            INSERT INTO anomalies(
                period, metric, rule, advert_id, baseline, current,
                payload_json, status, created_at, updated_at
            )
            VALUES ('7d', 'cpc_spike', 'cpc_spike', 2, 1, 2, '{}', 'explained', ?, ?)
            """,
            (now, now),
        )
        aid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

    import ai_wb.store.db as db_mod

    db_mod._db = db
    result = submit_anomaly_review(aid, "rejected", "Сезонный всплеск CPC")
    assert result["incident_id"] is None
    with db.session() as conn:
        n = conn.execute("SELECT COUNT(*) c FROM incidents").fetchone()["c"]
        assert n == 0
