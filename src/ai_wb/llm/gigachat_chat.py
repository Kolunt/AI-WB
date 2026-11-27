from __future__ import annotations

import logging
from typing import Any

import httpx
from crewai.llm import LLM

from ai_wb.config import LlmRoute, get_llm_routes
from ai_wb.llm.gigachat_auth import get_access_token
from ai_wb.llm.ssl_bundle import httpx_verify
from ai_wb.settings import get_settings

logger = logging.getLogger(__name__)


def _load_route(route_name: str) -> LlmRoute:
    routes = get_llm_routes()
    route = routes.routes.get(route_name)
    if not route:
        raise ValueError(f"LLM route {route_name} not found")
    if route.provider != "gigachat":
        raise ValueError(f"route {route_name} is not gigachat")
    return route


def resolve_gigachat_model(route: LlmRoute) -> str:
    if route.model:
        return route.model
    return (get_settings().gigachat_model or "GigaChat").strip()


def get_gigachat_crew_llm(route_name: str) -> LLM:
    route = _load_route(route_name)
    model = resolve_gigachat_model(route)
    settings = get_settings()
    base_url = (settings.gigachat_base_url or "https://api.giga.chat/v1").rstrip("/")
    token = get_access_token()
    return LLM(
        model=model,
        base_url=base_url,
        api_key=token,
        temperature=0.2,
    )


def ping_gigachat() -> dict[str, Any]:
    settings = get_settings()
    model = (settings.gigachat_model or "GigaChat").strip()
    base_url = (settings.gigachat_base_url or "https://api.giga.chat/v1").rstrip("/")
    token = get_access_token()
    url = f"{base_url}/chat/completions"
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": "Ответь одним словом: ок"}],
        "max_tokens": 16,
    }
    try:
        timeout = httpx.Timeout(30.0, read=180.0)
        with httpx.Client(timeout=timeout, verify=httpx_verify(), http2=False) as client:
            resp = client.post(
                url,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
    except httpx.HTTPError as e:
        msg = str(e)
        if "certificate" in msg.lower() or "ssl" in msg.lower():
            raise RuntimeError(
                "GigaChat API TLS failed — see docs/gigachat.md (SSL_CERT_FILE / CA)"
            ) from e
        raise RuntimeError(f"GigaChat chat request failed: {msg[:300]}") from e
    if resp.status_code == 401:
        from ai_wb.llm.gigachat_auth import clear_token_cache

        clear_token_cache()
        raise RuntimeError(f"GigaChat unauthorized: {resp.text[:300]}")
    if resp.status_code != 200:
        raise RuntimeError(f"GigaChat chat failed: {resp.status_code} {resp.text[:300]}")
    data = resp.json()
    choices = data.get("choices") or []
    text = ""
    if choices:
        msg = choices[0].get("message") or {}
        text = str(msg.get("content") or "")[:200]
    return {"ok": True, "model": model, "reply": text}
