from unittest.mock import patch

from crewai import Agent

from ai_wb.config import LlmRoute
from ai_wb.llm.openrouter_chat import build_extra_body, get_openrouter_crew_llm


def test_auto_plugin_in_extra_body():
    route = LlmRoute(
        mode="auto",
        cost_tier="medium",
        allowed_models=["x-ai/*"],
        excluded_models=[],
        reasoning_effort="low",
        data_collection_deny=True,
    )
    extra = build_extra_body(route)
    assert extra["plugins"][0]["id"] == "auto-router"
    assert extra["plugins"][0]["cost_tier"] == "medium"
    assert extra["provider"]["data_collection"] == "deny"


def test_get_crew_llm_accepted_by_crewai_agent():
    with patch("ai_wb.llm.openrouter_chat.get_settings") as gs:
        gs.return_value.openrouter_api_key = "test-key"
        llm = get_openrouter_crew_llm("review")
    Agent(role="r", goal="g", backstory="b", llm=llm, verbose=False)
