from __future__ import annotations

import json

from fastapi.testclient import TestClient

from ai_wb.api.app import app
from ai_wb.store.db import Database, utc_now_iso


def test_anomalies_api_review_flow(tmp_path, monkeypatch):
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
            VALUES ('1d', 'drr', 'drr', 9, 1, 2, '{}', 'explained', ?, ?)
            """,
            (now, now),
        )
        aid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            """
            INSERT INTO explanations(incident_id, anomaly_id, text, action, payload_json, created_at)
            VALUES (NULL, ?, 'explain', 'pause', '{}', ?)
            """,
            (aid, now),
        )

    import ai_wb.store.db as db_mod
    import ai_wb.settings as settings_mod

    db_mod._db = db
    monkeypatch.setattr(settings_mod, "get_settings", lambda: settings_mod.Settings(database_path=db_path))

    client = TestClient(app)
    g = client.get("/api/anomalies")
    assert g.status_code == 200
    body = g.json()
    assert len(body) == 1
    assert body[0]["explanation"] == "explain"

    bad = client.post(f"/api/anomalies/{aid}/review", json={"verdict": "confirmed", "comment": ""})
    assert bad.status_code == 400

    ok = client.post(
        f"/api/anomalies/{aid}/review",
        json={"verdict": "confirmed", "comment": "Да, пауза нужна"},
    )
    assert ok.status_code == 200
    assert ok.json()["incident_id"] is not None

    dup = client.post(
        f"/api/anomalies/{aid}/review",
        json={"verdict": "rejected", "comment": "again"},
    )
    assert dup.status_code == 409
