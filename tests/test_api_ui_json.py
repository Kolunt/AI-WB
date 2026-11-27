from __future__ import annotations

from datetime import date

from fastapi.testclient import TestClient

from ai_wb.api.app import app
from ai_wb.store.db import Database, utc_now_iso


def test_api_campaigns_with_name(tmp_path, monkeypatch):
    db_path = tmp_path / "t.sqlite"
    db = Database(db_path)
    db.migrate()
    now = utc_now_iso()
    with db.session() as conn:
        conn.execute(
            "INSERT INTO campaigns(advert_id, name, status, updated_at) VALUES (42, 'Test Camp', 9, ?)",
            (now,),
        )
    import ai_wb.store.db as db_mod

    db_mod._db = db
    client = TestClient(app)
    r = client.get("/api/campaigns")
    assert r.status_code == 200
    data = r.json()
    assert len(data) == 1
    assert data[0]["name"] == "Test Camp"
    assert data[0]["status_label"]
    assert "stats_today" in data[0]
    assert "stats_7d" in data[0]


def test_api_campaigns_stats_rollups(tmp_path, monkeypatch):
    db_path = tmp_path / "t2.sqlite"
    db = Database(db_path)
    db.migrate()
    today = date.today().isoformat()
    now = utc_now_iso()
    with db.session() as conn:
        conn.execute(
            "INSERT INTO campaigns(advert_id, name, status, updated_at) VALUES (7, 'Roll', 9, ?)",
            (now,),
        )
        conn.execute(
            """
            INSERT INTO stat_days(day, advert_id, nm_id, views, clicks, orders, spend_rub, order_sum_rub)
            VALUES (?, 7, 1, 200, 20, 4, 100, 400)
            """,
            (today,),
        )
    import ai_wb.store.db as db_mod

    db_mod._db = db
    client = TestClient(app)
    r = client.get("/api/campaigns")
    assert r.status_code == 200
    row = next(x for x in r.json() if x["advert_id"] == 7)
    st = row["stats_today"]
    assert st["views"] == 200
    assert st["orders"] == 4
    assert abs(st["ctr"] - 0.1) < 1e-9
    assert abs(st["drr"] - 0.25) < 1e-9
    assert row["stats_7d"]["orders"] == 4


def test_api_chart_spend_daily_by_campaign(tmp_path, monkeypatch):
    db_path = tmp_path / "chart.sqlite"
    db = Database(db_path)
    db.migrate()
    today = date.today().isoformat()
    now = utc_now_iso()
    with db.session() as conn:
        conn.execute(
            "INSERT INTO campaigns(advert_id, name, status, updated_at) VALUES (1, 'A', 9, ?), (2, 'B', 9, ?)",
            (now, now),
        )
        conn.execute(
            """
            INSERT INTO stat_days(day, advert_id, nm_id, spend_rub)
            VALUES (?, 1, 10, 100), (?, 2, 20, 50)
            """,
            (today, today),
        )
    import ai_wb.store.db as db_mod

    db_mod._db = db
    client = TestClient(app)
    r = client.get("/api/charts/spend-daily?days=7")
    assert r.status_code == 200
    body = r.json()
    assert len(body["campaigns"]) == 2
    assert body["points"][-1]["total"] == 150.0
    assert body["points"][-1]["1"] == 100.0
    assert body["points"][-1]["2"] == 50.0


def test_api_incidents_shape():
    client = TestClient(app)
    r = client.get("/api/incidents")
    assert r.status_code == 200
    assert isinstance(r.json(), list)
