from __future__ import annotations

from fastapi.testclient import TestClient

from ai_wb.api.app import app
from ai_wb.store.db import Database


def test_webhook_secret_required(tmp_path, monkeypatch):
    db_path = tmp_path / "t.sqlite"
    db = Database(db_path)
    db.migrate()
    import ai_wb.max.webhook as wh_mod
    import ai_wb.settings as settings_mod
    import ai_wb.store.db as db_mod

    db_mod._db = db
    s = settings_mod.Settings(database_path=db_path, max_webhook_secret="s3cret")
    monkeypatch.setattr(wh_mod, "get_settings", lambda: s)
    client = TestClient(app)
    r = client.post("/api/max/webhook", json={"update_type": "bot_started"})
    assert r.status_code == 403
    r2 = client.post(
        "/api/max/webhook",
        json={"update_type": "bot_started", "user": {"user_id": 1}, "chat_id": 1},
        headers={"X-Max-Bot-Api-Secret": "s3cret"},
    )
    assert r2.status_code == 200


def test_webhook_redeem_code(tmp_path, monkeypatch):
    db_path = tmp_path / "t.sqlite"
    db = Database(db_path)
    db.migrate()
    import ai_wb.max.invites as inv_mod
    import ai_wb.max.webhook as wh_mod
    import ai_wb.settings as settings_mod
    import ai_wb.store.db as db_mod

    db_mod._db = db
    monkeypatch.setattr(wh_mod, "get_settings", lambda: settings_mod.Settings(database_path=db_path))
    created = inv_mod.create_invite("webhook user")
    sent = []
    import ai_wb.max.webhook as wh_mod

    monkeypatch.setattr(
        wh_mod,
        "send_message",
        lambda chat_id, user_id, text: sent.append(text),
    )
    client = TestClient(app)
    update = {
        "update_type": "message_created",
        "chat_id": 42,
        "message": {
            "body": {"text": created["code"]},
            "sender": {"user_id": 99},
        },
    }
    r = client.post("/api/max/webhook", json=update)
    assert r.status_code == 200
    assert sent and "Подписка активна" in sent[0]
