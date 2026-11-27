from __future__ import annotations

from unittest.mock import MagicMock, patch

from ai_wb.crews.launch_crew import run_launch_crew
from ai_wb.crews.schemas import CriticVerdict, DraftOut
from ai_wb.store.db import Database


def test_launch_crew_approved_draft(tmp_path, monkeypatch):
    db_path = tmp_path / "t.sqlite"
    db = Database(db_path)
    db.migrate()
    import ai_wb.crews.launch_crew as lc
    import ai_wb.crews.persist as persist_mod
    import ai_wb.settings as settings_mod

    monkeypatch.setattr(persist_mod, "get_db", lambda: db)
    monkeypatch.setattr(
        settings_mod,
        "get_settings",
        lambda: settings_mod.Settings(
            database_path=db_path,
            policy_path=settings_mod.Settings().policy_path,
            llm_routes_path=settings_mod.Settings().llm_routes_path,
        ),
    )

    draft = DraftOut(name="t", nms=[1], daily_limit_rub=1000, rationale="r")
    verdict = CriticVerdict(approved=True, draft=draft, reasons="ok")
    mock_critic_task = MagicMock()
    mock_critic_task.output.pydantic = verdict

    mock_crew = MagicMock()
    mock_crew.kickoff.return_value = None
    with patch.object(lc, "build_crew") as build_crew_mock:
        build_crew_mock.return_value = (mock_crew, {"critique": mock_critic_task}, MagicMock())
        result = run_launch_crew([{"nm_id": 1}], {})
    assert result is not None
    assert result.name == "t"
