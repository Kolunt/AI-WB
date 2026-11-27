from __future__ import annotations

from unittest.mock import MagicMock, patch

from ai_wb.crews.schemas import ExplanationOut
from ai_wb.crews.review_crew import run_review_incident
from ai_wb.store.db import Database


def test_run_review_incident_persists_crew_run(tmp_path, monkeypatch):
    db_path = tmp_path / "t.sqlite"
    db = Database(db_path)
    db.migrate()
    import ai_wb.crews.review_crew as rc
    import ai_wb.crews.persist as persist_mod
    import ai_wb.settings as settings_mod

    monkeypatch.setattr(persist_mod, "get_db", lambda: db)
    monkeypatch.setattr(
        settings_mod,
        "get_settings",
        lambda: settings_mod.Settings(
            database_path=db_path,
            openrouter_api_key="k",
            policy_path=settings_mod.Settings().policy_path,
            llm_routes_path=settings_mod.Settings().llm_routes_path,
        ),
    )

    out = ExplanationOut(text="ok", action="no_action")
    mock_task = MagicMock()
    mock_task.output.pydantic = out

    mock_crew = MagicMock()
    mock_crew.kickoff.return_value = None
    with patch.object(rc, "build_crew") as build_crew_mock:
        build_crew_mock.return_value = (mock_crew, {"explain": mock_task}, MagicMock())
        result = run_review_incident(1)
    assert result is not None
    assert result.text == "ok"
    with db.session() as conn:
        row = conn.execute("SELECT COUNT(*) as c FROM crew_runs").fetchone()
        assert row["c"] >= 1
