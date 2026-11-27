from __future__ import annotations

from ai_wb.config import Policy
from ai_wb.max.notify import broadcast_max
from ai_wb.store.db import Database, utc_now_iso


def test_broadcast_skips_when_disabled(tmp_path, monkeypatch):
    db_path = tmp_path / "t.sqlite"
    db = Database(db_path)
    db.migrate()
    import ai_wb.config as cfg_mod
    import ai_wb.max.notify as notify_mod
    import ai_wb.settings as settings_mod
    import ai_wb.store.db as db_mod

    db_mod._db = db
    policy = Policy()
    policy.max.enabled = False
    monkeypatch.setattr(cfg_mod, "get_policy", lambda: policy)
    monkeypatch.setattr(
        settings_mod,
        "get_settings",
        lambda: settings_mod.Settings(database_path=db_path, max_bot_token="tok"),
    )
    sent = []
    monkeypatch.setattr(notify_mod, "send_message", lambda *a, **k: sent.append(a))
    with db.session() as conn:
        conn.execute(
            """
            INSERT INTO max_subscribers(max_user_id, chat_id, label, linked_at, revoked_at)
            VALUES (1, 2, 'a', ?, NULL)
            """,
            (utc_now_iso(),),
        )
    assert broadcast_max("hi", "test:1") == 0
    assert sent == []


def test_broadcast_dedupe_cooldown(tmp_path, monkeypatch):
    db_path = tmp_path / "t.sqlite"
    db = Database(db_path)
    db.migrate()
    import ai_wb.config as cfg_mod
    import ai_wb.max.notify as notify_mod
    import ai_wb.settings as settings_mod
    import ai_wb.store.db as db_mod

    db_mod._db = db
    policy = Policy()
    policy.max.cooldown_minutes = 9999
    monkeypatch.setattr(cfg_mod, "get_policy", lambda: policy)
    monkeypatch.setattr(
        settings_mod,
        "get_settings",
        lambda: settings_mod.Settings(database_path=db_path, max_bot_token="tok"),
    )
    calls = []
    monkeypatch.setattr(
        notify_mod,
        "send_message",
        lambda chat_id, user_id, text: calls.append(text),
    )
    with db.session() as conn:
        conn.execute(
            """
            INSERT INTO max_subscribers(max_user_id, chat_id, label, linked_at, revoked_at)
            VALUES (1, 2, 'a', ?, NULL)
            """,
            (utc_now_iso(),),
        )
        conn.execute(
            """
            INSERT INTO max_notify_log(kind, ref_key, sent_at)
            VALUES ('max', 'dup:key', ?)
            """,
            (utc_now_iso(),),
        )
    assert broadcast_max("first", "dup:key") == 0
    assert calls == []
