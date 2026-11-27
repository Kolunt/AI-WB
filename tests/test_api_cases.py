from __future__ import annotations

from unittest.mock import patch

from fastapi.testclient import TestClient

from ai_wb.api.app import app
from ai_wb.store.db import Database, utc_now_iso


def _seed_anomaly(db: Database) -> int:
    now = utc_now_iso()
    with db.session() as conn:
        conn.execute(
            "INSERT INTO campaigns(advert_id, name, status, updated_at) VALUES (5, 'C', 9, ?)",
            (now,),
        )
        cur = conn.execute(
            """
            INSERT INTO anomalies(period, metric, advert_id, payload_json, status, created_at, updated_at, rule)
            VALUES ('legacy', 'burn', 5, '{}', 'explained', ?, ?, 'burn')
            """,
            (now, now),
        )
        aid = int(cur.lastrowid)
        conn.execute(
            """
            INSERT INTO explanations(incident_id, anomaly_id, text, action, payload_json, created_at)
            VALUES (NULL, ?, 'Объяснение', 'pause', NULL, ?)
            """,
            (aid, now),
        )
    return aid


def test_api_anomaly_detail_and_message(tmp_path, monkeypatch):
    db_path = tmp_path / "cases.sqlite"
    db = Database(db_path)
    db.migrate()
    aid = _seed_anomaly(db)
    import ai_wb.store.db as db_mod

    db_mod._db = db
    client = TestClient(app)
    r = client.get(f"/api/anomalies/{aid}")
    assert r.status_code == 200
    data = r.json()
    assert data["can_review"] is True
    assert len(data["messages"]) >= 1

    with patch("ai_wb.api.routes_cases.enqueue_event") as enq:
        r2 = client.post(f"/api/anomalies/{aid}/messages", json={"text": "Проверь ещё раз"})
        assert r2.status_code == 200
        enq.assert_not_called()

        r3 = client.post(
            f"/api/anomalies/{aid}/messages",
            json={"text": "Переобъясни", "reexplain": True},
        )
        assert r3.status_code == 200
        enq.assert_called_once()
        assert enq.call_args[0][0] == "case_reexplain"


def test_api_anomaly_detail_404_when_confirmed(tmp_path, monkeypatch):
    db_path = tmp_path / "c2.sqlite"
    db = Database(db_path)
    db.migrate()
    now = utc_now_iso()
    with db.session() as conn:
        conn.execute(
            """
            INSERT INTO anomalies(period, metric, advert_id, payload_json, status, created_at, updated_at, rule)
            VALUES ('legacy', 'burn', 1, '{}', 'confirmed', ?, ?, 'burn')
            """,
            (now, now),
        )
        aid = conn.execute("SELECT id FROM anomalies").fetchone()[0]
    import ai_wb.store.db as db_mod

    db_mod._db = db
    client = TestClient(app)
    assert client.get(f"/api/anomalies/{aid}").status_code == 404
