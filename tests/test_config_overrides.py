from __future__ import annotations

from ai_wb.config import get_policy
from ai_wb.config_overrides import clear_policy_override, deep_merge, set_policy_override
from ai_wb.store.db import Database
import ai_wb.settings as settings_mod


def test_deep_merge_nested():
    base = {"memory": {"enabled": True, "similar_limit": 5}, "chart_default_days": 90}
    override = {"memory": {"similar_limit": 10}}
    merged = deep_merge(base, override)
    assert merged["memory"]["enabled"] is True
    assert merged["memory"]["similar_limit"] == 10
    assert merged["chart_default_days"] == 90


def test_get_policy_with_override(tmp_path, monkeypatch):
    db_path = tmp_path / "t.sqlite"
    db = Database(db_path)
    db.migrate()
    policy_file = tmp_path / "policy.yaml"
    policy_file.write_text("stats_poll_window_days: 7\nchart_default_days: 90\n", encoding="utf-8")

    import ai_wb.store.db as db_mod

    db_mod._db = db
    monkeypatch.setattr(
        settings_mod,
        "get_settings",
        lambda: settings_mod.Settings(database_path=db_path, policy_path=policy_file),
    )

    set_policy_override({"stats_poll_window_days": 14})
    p = get_policy()
    assert p.stats_poll_window_days == 14
    assert p.chart_default_days == 90
    clear_policy_override()
