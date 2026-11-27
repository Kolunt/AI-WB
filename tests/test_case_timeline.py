from __future__ import annotations

from ai_wb.cases.messages import insert_case_message
from ai_wb.cases.timeline import build_timeline
from ai_wb.store.db import Database, utc_now_iso


def test_timeline_merges_explanations_and_messages(tmp_path):
    db = Database(tmp_path / "tl.sqlite")
    db.migrate()
    now = utc_now_iso()
    with db.session() as conn:
        conn.execute(
            """
            INSERT INTO anomalies(id, period, metric, advert_id, payload_json, status, created_at, updated_at, rule)
            VALUES (1, 'legacy', 'burn', 10, '{}', 'explained', ?, ?, 'burn')
            """,
            (now, now),
        )
        conn.execute(
            """
            INSERT INTO explanations(incident_id, anomaly_id, text, action, payload_json, created_at)
            VALUES (NULL, 1, 'Первая', 'no_action', NULL, ?),
                   (NULL, 1, 'Вторая', 'pause', NULL, ?)
            """,
            (now, now),
        )
        insert_case_message(conn, "anomaly", 1, "user", "Уточнение от продавца")
        timeline = build_timeline(conn, "anomaly", 1)
    roles = [m["role"] for m in timeline]
    assert roles.count("assistant") == 2
    assert "user" in roles
    bodies = [m["body"] for m in timeline]
    assert "Первая" in bodies and "Вторая" in bodies
