from __future__ import annotations

from ai_wb.config import get_llm_routes
from ai_wb.llm.gigachat_chat import get_gigachat_crew_llm
from ai_wb.llm.openrouter_chat import get_chat_llm, get_openrouter_crew_llm

__all__ = ["get_crew_llm", "get_chat_llm"]


def get_crew_llm(route_name: str):
    routes = get_llm_routes()
    route = routes.routes.get(route_name)
    if not route:
        raise ValueError(f"LLM route {route_name} not found")
    if route.provider == "gigachat":
        return get_gigachat_crew_llm(route_name)
    return get_openrouter_crew_llm(route_name)
