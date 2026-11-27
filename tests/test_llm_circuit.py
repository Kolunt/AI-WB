from __future__ import annotations

from ai_wb.llm.circuit import (
    defer_anomaly,
    drain_deferred,
    is_openrouter_rate_limit,
    is_paused,
    pause,
    resume,
    snapshot,
)
from ai_wb.store.db import Database


def test_is_openrouter_rate_limit():
    assert is_openrouter_rate_limit("Error 429 foo")
    assert is_openrouter_rate_limit("free-models-per-day")
    assert is_openrouter_rate_limit("Rate limit exceeded")
    assert not is_openrouter_rate_limit("connection timeout")


def test_pause_resume_defer_roundtrip(tmp_path):
    db = Database(tmp_path / "c.sqlite")
    db.migrate()
    import ai_wb.store.db as db_mod

    db_mod._db = db
    assert not is_paused()
    pause("test 429")
    assert is_paused()
    snap = snapshot()
    assert snap["paused"] is True
    assert snap["reason"] == "test 429"
    defer_anomaly(10)
    defer_anomaly(10)
    defer_anomaly(20)
    assert snapshot()["deferred_count"] == 2
    got = drain_deferred(1)
    assert got == [10]
    assert snapshot()["deferred_count"] == 1
    resume()
    assert not is_paused()
