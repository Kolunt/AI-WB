import json

from ai_wb.anomalies.bootstrap import enqueue_open_anomaly_explains
from ai_wb.store.db import Database


def test_bootstrap_retries_after_failed_crew_run(tmp_path, monkeypatch):
    db_path = tmp_path / "t.sqlite"
    db = Database(db_path)
    db.migrate()
    import ai_wb.store.db as db_mod

    db_mod._db = db
    now = "2026-01-01T00:00:00Z"
    with db.session() as conn:
        conn.execute(
            """
            INSERT INTO anomalies(id, period, metric, advert_id, status, created_at)
            VALUES (1, 'day', 'burn', 10, 'open', ?)
            """,
            (now,),
        )
        conn.execute(
            """
            INSERT INTO anomalies(id, period, metric, advert_id, status, created_at)
            VALUES (2, 'day', 'burn', 20, 'open', ?)
            """,
            (now,),
        )
        conn.execute(
            """
            INSERT INTO crew_runs(event, crew_name, inputs_json, output_json, ok, duration_ms, created_at)
            VALUES ('daily_review', 'review_anomaly_lite', ?, NULL, 0, 1, ?)
            """,
            (json.dumps({"anomaly_id": 1, "advert_id": 10}), now),
        )

    import ai_wb.config as cfg_mod

    monkeypatch.setattr(
        cfg_mod,
        "get_policy",
        lambda: cfg_mod.Policy(
            crew=cfg_mod.CrewPolicy(bootstrap_anomaly_explain_limit=10),
        ),
    )

    queued: list[int] = []
    import ai_wb.anomalies.bootstrap as boot_mod

    monkeypatch.setattr(
        boot_mod,
        "enqueue_event",
        lambda event, payload: queued.append(int(payload["anomaly_id"])),
    )

    n = enqueue_open_anomaly_explains()
    assert n == 2
    assert queued == [1, 2]


def test_bootstrap_skips_after_successful_crew_run(tmp_path, monkeypatch):
    db_path = tmp_path / "t2.sqlite"
    db = Database(db_path)
    db.migrate()
    import ai_wb.store.db as db_mod

    db_mod._db = db
    now = "2026-01-01T00:00:00Z"
    with db.session() as conn:
        conn.execute(
            """
            INSERT INTO anomalies(id, period, metric, advert_id, status, created_at)
            VALUES (1, 'day', 'burn', 10, 'open', ?)
            """,
            (now,),
        )
        conn.execute(
            """
            INSERT INTO crew_runs(event, crew_name, inputs_json, output_json, ok, duration_ms, created_at)
            VALUES ('daily_review', 'review_anomaly_lite', ?, '{}', 1, 1, ?)
            """,
            (json.dumps({"anomaly_id": 1, "advert_id": 10}), now),
        )

    import ai_wb.config as cfg_mod

    monkeypatch.setattr(
        cfg_mod,
        "get_policy",
        lambda: cfg_mod.Policy(
            crew=cfg_mod.CrewPolicy(bootstrap_anomaly_explain_limit=10),
        ),
    )

    queued: list[int] = []
    import ai_wb.anomalies.bootstrap as boot_mod

    monkeypatch.setattr(
        boot_mod,
        "enqueue_event",
        lambda event, payload: queued.append(int(payload["anomaly_id"])),
    )

    n = enqueue_open_anomaly_explains()
    assert n == 0
    assert queued == []
