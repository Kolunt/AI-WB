from __future__ import annotations

from typing import Any

from crewai.llm import LLM
from langchain_core.callbacks import BaseCallbackHandler
from langchain_openai import ChatOpenAI

from ai_wb.config import LlmRoute, get_llm_routes
from ai_wb.llm.log_usage import estimate_cost, log_llm_call
from ai_wb.settings import get_settings


class OpenRouterUsageHandler(BaseCallbackHandler):
    def __init__(self, route_name: str, requested_model: str) -> None:
        self.route_name = route_name
        self.requested_model = requested_model
        self.response_model: str | None = None

    def on_llm_end(self, response: Any, **kwargs: Any) -> None:
        llm_output = getattr(response, "llm_output", None) or {}
        usage = llm_output.get("token_usage") or {}
        pt = int(usage.get("prompt_tokens") or 0)
        ct = int(usage.get("completion_tokens") or 0)
        model = llm_output.get("model_name") or self.response_model or self.requested_model
        log_llm_call(
            self.route_name,
            self.requested_model,
            model,
            pt,
            ct,
            estimate_cost(pt, ct, str(model)),
        )


def _provider_extra(route: LlmRoute) -> dict[str, Any]:
    provider: dict[str, Any] = {"require_parameters": True}
    if route.data_collection_deny:
        provider["data_collection"] = "deny"
    return provider


def resolve_openrouter_model(route: LlmRoute) -> str:
    if route.mode == "model":
        return route.model or "x-ai/grok-4.7"
    if route.mode == "auto":
        return "openrouter/auto"
    if route.mode == "free":
        return "openrouter/free"
    raise ValueError(f"unknown mode {route.mode}")


def build_extra_body(route: LlmRoute) -> dict[str, Any]:
    extra: dict[str, Any] = {"provider": _provider_extra(route)}
    if route.reasoning_effort:
        extra["reasoning"] = {"effort": route.reasoning_effort}
    if route.mode == "auto":
        extra["plugins"] = [
            {
                "id": "auto-router",
                "allowed_models": route.allowed_models or ["*"],
                "excluded_models": route.excluded_models or [],
                "cost_tier": route.cost_tier,
            }
        ]
    return extra


def _load_route(route_name: str) -> LlmRoute:
    routes = get_llm_routes()
    route = routes.routes.get(route_name)
    if not route:
        raise ValueError(f"LLM route {route_name} not found")
    if route.mode == "free" and not route.allow_free:
        raise ValueError(f"route {route_name} cannot use free mode")
    return route


def get_openrouter_crew_llm(route_name: str) -> LLM:
    """CrewAI Agent-compatible LLM (OpenRouter via native OpenAI-compatible provider)."""
    settings = get_settings()
    route = _load_route(route_name)
    model = resolve_openrouter_model(route)
    extra_body = build_extra_body(route)
    return LLM(
        model=f"openrouter/{model}",
        api_key=settings.openrouter_api_key,
        temperature=0.2,
        additional_params={"extra_body": extra_body},
    )


def get_chat_llm(route_name: str) -> ChatOpenAI:
    settings = get_settings()
    route = _load_route(route_name)
    model = resolve_openrouter_model(route)

    extra_body = build_extra_body(route)
    handler = OpenRouterUsageHandler(route_name, model)
    return ChatOpenAI(
        model=model,
        api_key=settings.openrouter_api_key,
        base_url="https://openrouter.ai/api/v1",
        temperature=0.2,
        callbacks=[handler],
        model_kwargs={"extra_body": extra_body},
    )
