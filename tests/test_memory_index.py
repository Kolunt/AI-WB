from __future__ import annotations

from ai_wb.jobs.index_memory import index_memory_batch
from ai_wb.store.db import Database, utc_now_iso


def test_index_memory_marks_done(tmp_path, monkeypatch):
    db_path = tmp_path / "t.sqlite"
    db = Database(db_path)
    db.migrate()
    now = utc_now_iso()
    with db.session() as conn:
        conn.execute(
            """
            INSERT INTO incidents(id, rule, advert_id, payload_json, status, created_at, updated_at)
            VALUES (1, 'burn', 9, '{"x":1}', 'open', ?, ?)
            """,
            (now, now),
        )
        conn.execute(
            """
            INSERT INTO memory_index_queue(source_type, source_id, status, updated_at)
            VALUES ('incident', 1, 'pending', ?)
            """,
            (now,),
        )

    import ai_wb.jobs.index_memory as idx_mod
    import ai_wb.settings as settings_mod

    monkeypatch.setattr(idx_mod, "get_db", lambda: db)
    monkeypatch.setattr(
        settings_mod,
        "get_settings",
        lambda: settings_mod.Settings(
            database_path=db_path,
            policy_path=settings_mod.Settings().policy_path,
        ),
    )
    monkeypatch.setattr(idx_mod, "upsert_point", lambda *a, **k: None)
    n = index_memory_batch()
    assert n == 1
    with db.session() as conn:
        row = conn.execute(
            "SELECT status FROM memory_index_queue WHERE source_type='incident' AND source_id=1"
        ).fetchone()
        assert row["status"] == "done"
