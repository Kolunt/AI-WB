from __future__ import annotations

from ai_wb.jobs.openrouter_probe import openrouter_probe
from ai_wb.llm.circuit import pause, snapshot
from ai_wb.store.db import Database


def test_probe_resumes_and_enqueues(tmp_path, monkeypatch):
    db = Database(tmp_path / "p.sqlite")
    db.migrate()
    import ai_wb.store.db as db_mod

    db_mod._db = db
    pause("429 test")

    monkeypatch.setattr("ai_wb.jobs.openrouter_probe.embed_texts", lambda texts: [[0.0] * 3])

    enqueued: list[int] = []

    def fake_pending(limit):
        enqueued.append(limit)
        return 2

    monkeypatch.setattr(
        "ai_wb.jobs.openrouter_probe.enqueue_pending_anomaly_explains",
        fake_pending,
    )
    monkeypatch.setattr("ai_wb.jobs.openrouter_probe.drain_deferred", lambda limit: [5, 6])
    events: list[int] = []
    monkeypatch.setattr(
        "ai_wb.jobs.openrouter_probe.enqueue_event",
        lambda ev, payload: events.append(int(payload["anomaly_id"])),
    )

    openrouter_probe()
    assert not snapshot()["paused"]
    assert enqueued == [20]
    assert events == [5, 6]


def test_probe_noop_when_not_paused(tmp_path, monkeypatch):
    db = Database(tmp_path / "p2.sqlite")
    db.migrate()
    import ai_wb.store.db as db_mod

    db_mod._db = db
    called = False

    def boom(_):
        nonlocal called
        called = True
        raise AssertionError("should not embed")

    monkeypatch.setattr("ai_wb.jobs.openrouter_probe.embed_texts", boom)
    openrouter_probe()
    assert not called
