from __future__ import annotations

from unittest.mock import MagicMock, patch

from ai_wb.config import LlmRoute, LlmRoutesConfig
from ai_wb.llm.crew_llm import get_crew_llm


def test_get_crew_llm_dispatches_gigachat():
    routes = LlmRoutesConfig(
        routes={
            "review": LlmRoute(provider="gigachat", mode="model", model="GigaChat"),
        }
    )
    fake_llm = MagicMock()
    with patch("ai_wb.llm.crew_llm.get_llm_routes", return_value=routes), patch(
        "ai_wb.llm.crew_llm.get_gigachat_crew_llm", return_value=fake_llm
    ) as gc:
        llm = get_crew_llm("review")
        gc.assert_called_once_with("review")
        assert llm is fake_llm


def test_get_crew_llm_dispatches_openrouter():
    routes = LlmRoutesConfig(
        routes={
            "review": LlmRoute(provider="openrouter", mode="free", allow_free=True),
        }
    )
    fake_llm = MagicMock()
    with patch("ai_wb.llm.crew_llm.get_llm_routes", return_value=routes), patch(
        "ai_wb.llm.crew_llm.get_openrouter_crew_llm", return_value=fake_llm
    ) as orc:
        llm = get_crew_llm("review")
        orc.assert_called_once_with("review")
        assert llm is fake_llm
