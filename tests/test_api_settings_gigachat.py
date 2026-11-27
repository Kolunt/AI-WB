from __future__ import annotations

from fastapi.testclient import TestClient

from ai_wb.api.app import app
from ai_wb.store.db import Database


def test_test_gigachat_mock(tmp_path, monkeypatch):
    db_path = tmp_path / "t.sqlite"
    db = Database(db_path)
    db.migrate()
    import ai_wb.api.routes_settings as rs_mod
    import ai_wb.settings as settings_mod
    import ai_wb.store.db as db_mod

    db_mod._db = db
    s = settings_mod.Settings(database_path=db_path, gigachat_credentials="auth-key-xyz")
    monkeypatch.setattr(rs_mod, "get_settings", lambda: s)
    monkeypatch.setattr(rs_mod, "ping_gigachat", lambda: {"model": "GigaChat", "reply": "ок"})
    client = TestClient(app)
    r = client.post("/api/settings/test/gigachat")
    assert r.status_code == 200
    assert r.json()["ok"] is True
    assert r.json()["reply"] == "ок"


def test_test_gigachat_without_credentials(tmp_path, monkeypatch):
    db_path = tmp_path / "t.sqlite"
    db = Database(db_path)
    db.migrate()
    import ai_wb.api.routes_settings as rs_mod
    import ai_wb.settings as settings_mod
    import ai_wb.store.db as db_mod

    db_mod._db = db
    monkeypatch.setattr(rs_mod, "get_settings", lambda: settings_mod.Settings(database_path=db_path))
    client = TestClient(app)
    r = client.post("/api/settings/test/gigachat")
    assert r.status_code == 400
