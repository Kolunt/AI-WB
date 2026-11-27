from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from ai_wb.agents_config import AgentsConfig, get_agents_config, load_agents_config
from ai_wb.config_overrides import clear_agents_override, set_agents_override
from unittest.mock import MagicMock, patch

from ai_wb.crews.builder import _safe_format, build_crew


def test_load_agents_yaml(project_root: Path):
    path = project_root / "agents.yaml"
    cfg = load_agents_config(path)
    assert "review_incident" in cfg.crews
    assert cfg.crews["review_incident"].tasks["explain"].output_schema == "ExplanationOut"


def test_invalid_tool_fails_validation():
    data = {
        "crews": {
            "review_incident": {
                "label": "x",
                "description": "d",
                "llm_route": "review",
                "rules_can": [],
                "rules_cannot": [],
                "agents": {
                    "analyst": {
                        "role": "r",
                        "goal": "g",
                        "backstory": "b",
                        "tools": ["not_a_tool"],
                    }
                },
                "tasks": {
                    "explain": {
                        "agent": "analyst",
                        "description": "inc {incident_id}",
                        "expected_output": "out",
                        "context": [],
                        "output_schema": "ExplanationOut",
                    }
                },
            }
        }
    }
    with pytest.raises(ValidationError):
        AgentsConfig.model_validate(data)


def test_safe_format_incident_id():
    text = "Incident {incident_id} here"
    out = _safe_format(text, {"incident_id": 42})
    assert out == "Incident 42 here"


def test_agents_override_merge(tmp_path, monkeypatch, project_root: Path):
    db_path = tmp_path / "t.sqlite"
    from ai_wb.store.db import Database

    db = Database(db_path)
    db.migrate()
    import ai_wb.store.db as db_mod
    import ai_wb.settings as settings_mod

    db_mod._db = db
    agents_path = project_root / "agents.yaml"
    monkeypatch.setattr(
        settings_mod,
        "get_settings",
        lambda: settings_mod.Settings(database_path=db_path, agents_path=agents_path),
    )
    clear_agents_override()
    base_backstory = get_agents_config().crews["review_incident"].agents["analyst"].backstory
    set_agents_override(
        {
            "crews": {
                "review_incident": {
                    "agents": {"analyst": {"backstory": "CUSTOM_BACKSTORY"}},
                }
            }
        }
    )
    cfg = get_agents_config()
    assert cfg.crews["review_incident"].agents["analyst"].backstory == "CUSTOM_BACKSTORY"
    assert cfg.crews["review_incident"].agents["analyst"].role  # still from yaml
    clear_agents_override()
    assert get_agents_config().crews["review_incident"].agents["analyst"].backstory == base_backstory


def test_build_crew_passes_backstory_to_agent(tmp_path, monkeypatch, project_root):
    db_path = tmp_path / "t.sqlite"
    from ai_wb.store.db import Database

    db = Database(db_path)
    db.migrate()
    import ai_wb.store.db as db_mod
    import ai_wb.settings as settings_mod

    db_mod._db = db
    agents_path = project_root / "agents.yaml"
    monkeypatch.setattr(
        settings_mod,
        "get_settings",
        lambda: settings_mod.Settings(database_path=db_path, agents_path=agents_path),
    )
    clear_agents_override()
    custom = "OVERRIDE_BACKSTORY_FOR_TEST"
    set_agents_override(
        {"crews": {"review_incident": {"agents": {"analyst": {"backstory": custom}}}}}
    )
    with patch("ai_wb.crews.builder.Agent") as AgentCls, patch(
        "ai_wb.crews.builder.Task", return_value=MagicMock()
    ), patch("ai_wb.crews.builder.get_crew_llm", return_value=MagicMock()), patch(
        "ai_wb.crews.builder.Crew"
    ):
        build_crew("review_incident", {"incident_id": 9})
        backstories = {c.kwargs.get("backstory") for c in AgentCls.call_args_list}
        assert custom in backstories
    clear_agents_override()
