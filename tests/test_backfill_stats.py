from datetime import date, timedelta
from unittest.mock import patch

from ai_wb.jobs.backfill_stats import (
    _backfill_earliest_day,
    maybe_auto_start_stats_backfill,
    stats_backfill_pending,
)
from ai_wb.store.db import Database


def test_backfill_earliest_day_caps_at_730():
    earliest = _backfill_earliest_day(365)
    assert earliest == date.today() - timedelta(days=365)
    assert _backfill_earliest_day(0) == date.today() - timedelta(days=730)


def test_stats_backfill_pending_api_limit_false(tmp_path):
    db_path = tmp_path / "t.sqlite"
    db = Database(db_path)
    db.migrate()
    import ai_wb.store.db as db_mod

    db_mod._db = db
    with db.session() as conn:
        db.set_meta(conn, "stats_backfill_api_limit", "1")
        db.set_meta(conn, "stats_backfill_cursor_end", date.today().isoformat())
        assert stats_backfill_pending(conn) is False


def test_stats_backfill_pending_cursor_above_earliest(tmp_path, monkeypatch):
    db_path = tmp_path / "t.sqlite"
    db = Database(db_path)
    db.migrate()
    import ai_wb.config as cfg_mod
    import ai_wb.jobs.backfill_stats as bf_mod
    import ai_wb.store.db as db_mod

    db_mod._db = db
    monkeypatch.setattr(
        bf_mod,
        "get_policy",
        lambda: cfg_mod.Policy(stats_backfill_max_days=365),
    )
    with db.session() as conn:
        db.set_meta(conn, "stats_backfill_cursor_end", date.today().isoformat())
        assert stats_backfill_pending(conn) is True


def test_stats_backfill_pending_done(tmp_path, monkeypatch):
    db_path = tmp_path / "t.sqlite"
    db = Database(db_path)
    db.migrate()
    import ai_wb.config as cfg_mod
    import ai_wb.jobs.backfill_stats as bf_mod
    import ai_wb.store.db as db_mod

    db_mod._db = db
    monkeypatch.setattr(
        bf_mod,
        "get_policy",
        lambda: cfg_mod.Policy(stats_backfill_max_days=30),
    )
    earliest = date.today() - timedelta(days=30)
    with db.session() as conn:
        db.set_meta(conn, "stats_backfill_cursor_end", earliest.isoformat())
        assert stats_backfill_pending(conn) is False


def test_maybe_auto_start_disabled(monkeypatch):
    import ai_wb.config as cfg_mod
    import ai_wb.jobs.backfill_stats as bf_mod

    monkeypatch.setattr(
        bf_mod,
        "get_policy",
        lambda: cfg_mod.Policy(stats_backfill_auto_on_startup=False),
    )
    ok, msg = maybe_auto_start_stats_backfill()
    assert ok is False
    assert "disabled" in msg


def test_maybe_auto_start_calls_start(tmp_path, monkeypatch):
    db_path = tmp_path / "t.sqlite"
    db = Database(db_path)
    db.migrate()
    import ai_wb.config as cfg_mod
    import ai_wb.jobs.backfill_stats as bf_mod
    import ai_wb.store.db as db_mod

    db_mod._db = db
    now = "2026-01-01T00:00:00Z"
    with db.session() as conn:
        conn.execute(
            """
            INSERT INTO campaigns(advert_id, name, status, updated_at)
            VALUES (1, 'c', 9, ?)
            """,
            (now,),
        )
    monkeypatch.setattr(
        bf_mod,
        "get_policy",
        lambda: cfg_mod.Policy(
            stats_backfill_auto_on_startup=True,
            stats_backfill_max_days=365,
        ),
    )
    with patch.object(bf_mod, "start_backfill_stats_async", return_value=(True, "started")) as m:
        ok, msg = maybe_auto_start_stats_backfill()
    assert ok is True
    m.assert_called_once()
