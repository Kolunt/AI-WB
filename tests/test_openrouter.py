from __future__ import annotations

import httpx
import respx
from pydantic import BaseModel

from ai_wb.llm.openrouter import LlmCapExceeded, complete
from ai_wb.store.db import Database


class Out(BaseModel):
    text: str


@respx.mock
def test_openrouter_model_call(tmp_path, monkeypatch):
    db_path = tmp_path / "t.sqlite"
    db = Database(db_path)
    db.migrate()
    import ai_wb.llm.openrouter as or_mod
    import ai_wb.settings as settings_mod

    from ai_wb.config import Policy

    settings = settings_mod.Settings(
        database_path=db_path,
        openrouter_api_key="test",
        policy_path=settings_mod.Settings().policy_path,
        llm_routes_path=settings_mod.Settings().llm_routes_path,
    )
    monkeypatch.setattr(or_mod, "get_db", lambda: db)
    monkeypatch.setattr(or_mod, "get_settings", lambda: settings)
    monkeypatch.setattr(or_mod, "get_policy", lambda: Policy(openrouter_daily_cap_usd=100))
    route = respx.post("https://openrouter.ai/api/v1/chat/completions").mock(
        return_value=httpx.Response(
            200,
            json={
                "model": "x-ai/grok-4.7",
                "choices": [{"message": {"content": '{"text":"ok"}'}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            },
        )
    )
    result = complete("review", Out, {"value": 100}, "sys", "user")
    assert result is not None
    assert result.text == "ok"
    assert route.called


def test_llm_route_free_blocked_for_review(tmp_path, monkeypatch):
    from ai_wb.config import LlmRoute, LlmRoutesConfig, load_llm_routes
    from ai_wb.llm.openrouter import LlmRouteError, complete
    from pydantic import BaseModel

    class O(BaseModel):
        t: str

    import ai_wb.llm.openrouter as or_mod
    import ai_wb.settings as settings_mod

    db = Database(tmp_path / "t.sqlite")
    db.migrate()
    routes = LlmRoutesConfig(
        routes={"review": LlmRoute(allow_free=False, mode="free")}
    )
    from ai_wb.config import Policy

    settings = settings_mod.Settings(
        database_path=tmp_path / "t.sqlite",
        openrouter_api_key="k",
        policy_path=settings_mod.Settings().policy_path,
    )
    monkeypatch.setattr(or_mod, "get_llm_routes", lambda: routes)
    monkeypatch.setattr(or_mod, "get_db", lambda: db)
    monkeypatch.setattr(or_mod, "get_settings", lambda: settings)
    monkeypatch.setattr(or_mod, "get_policy", lambda: Policy(openrouter_daily_cap_usd=100))
    try:
        complete("review", O, {}, "s", "u")
        assert False
    except LlmRouteError:
        pass
