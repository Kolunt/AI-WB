from __future__ import annotations

import json

from ai_wb.store.db import Database, utc_now_iso
from ai_wb.wb.execute import WriteBlockedError, execute_create_draft, execute_pause


def test_pause_blocked_by_policy(tmp_path, monkeypatch):
    db_path = tmp_path / "t.sqlite"
    db = Database(db_path)
    db.migrate()
    import ai_wb.wb.execute as ex_mod
    from ai_wb.config import Policy, WbWritePolicy
    import ai_wb.settings as settings_mod

    monkeypatch.setattr(ex_mod, "get_db", lambda: db)
    monkeypatch.setattr(
        ex_mod,
        "get_policy",
        lambda: Policy(wb_write=WbWritePolicy(pause=False)),
    )
    monkeypatch.setattr(
        settings_mod,
        "get_settings",
        lambda: settings_mod.Settings(database_path=db_path, policy_path=settings_mod.Settings().policy_path),
    )
    try:
        execute_pause(1)
        assert False
    except WriteBlockedError:
        pass


def test_create_draft_idempotent(tmp_path, monkeypatch):
    db_path = tmp_path / "t.sqlite"
    db = Database(db_path)
    db.migrate()
    now = utc_now_iso()
    with db.session() as conn:
        conn.execute(
            """
            INSERT INTO campaign_drafts(id, name, body_json, status, wb_advert_id, created_at, updated_at)
            VALUES (1, 'n', '{}', 'proposed', 999, ?, ?)
            """,
            (now, now),
        )
    import ai_wb.wb.execute as ex_mod
    from ai_wb.config import Policy, WbWritePolicy
    import ai_wb.settings as settings_mod

    monkeypatch.setattr(ex_mod, "get_db", lambda: db)
    monkeypatch.setattr(
        ex_mod,
        "get_policy",
        lambda: Policy(wb_write=WbWritePolicy(create_campaign=True)),
    )
    monkeypatch.setattr(
        settings_mod,
        "get_settings",
        lambda: settings_mod.Settings(database_path=db_path, policy_path=settings_mod.Settings().policy_path),
    )
    r = execute_create_draft(1)
    assert r.get("idempotent") is True
