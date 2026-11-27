from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel

from ai_wb.config import LlmRoute, LlmRoutesConfig, get_llm_routes, get_policy
from ai_wb.settings import get_settings
from ai_wb.store.db import get_db, utc_now_iso

logger = logging.getLogger(__name__)

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"

T = TypeVar("T", bound=BaseModel)


class LlmCapExceeded(Exception):
    pass


class LlmRouteError(Exception):
    pass


def _daily_spend_usd() -> float:
    db = get_db()
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    with db.session() as conn:
        row = conn.execute(
            """
            SELECT COALESCE(SUM(cost_usd), 0) as s FROM llm_calls
            WHERE created_at >= ?
            """,
            (day,),
        ).fetchone()
        return float(row["s"] or 0)


def _estimate_cost(prompt: int, completion: int, model: str) -> float:
    # rough defaults; real billing from OpenRouter usage when present
    if "free" in model:
        return 0.0
    return prompt * 2e-6 + completion * 6e-6


def _build_body(route: LlmRoute, route_name: str, schema: type[BaseModel], system: str, user: str) -> dict[str, Any]:
    schema_json = schema.model_json_schema()
    body: dict[str, Any] = {
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": schema.__name__,
                "strict": True,
                "schema": schema_json,
            },
        },
        "provider": {"require_parameters": True},
    }
    if route.data_collection_deny:
        body["provider"]["data_collection"] = "deny"
    if route.mode == "model":
        body["model"] = route.model or "x-ai/grok-4.7"
    elif route.mode == "auto":
        body["model"] = "openrouter/auto"
        body["plugins"] = [
            {
                "id": "auto-router",
                "allowed_models": route.allowed_models or ["*"],
                "excluded_models": route.excluded_models or [],
                "cost_tier": route.cost_tier,
            }
        ]
    elif route.mode == "free":
        body["model"] = "openrouter/free"
    else:
        raise LlmRouteError(f"unknown mode {route.mode}")
    if route.reasoning_effort:
        body["reasoning"] = {"effort": route.reasoning_effort}
    return body


def _numbers_in_text(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:\.\d+)?", text))


def _validate_numbers(payload: dict[str, Any], response_text: str) -> bool:
    allowed = _numbers_in_text(json.dumps(payload, ensure_ascii=False))
    found = _numbers_in_text(response_text)
    extra = found - allowed
    # allow small integers like action codes
    extra = {x for x in extra if float(x) > 10}
    return len(extra) == 0


def complete(
    route_name: str,
    schema: type[T],
    payload: dict[str, Any],
    system: str,
    user: str,
) -> T | None:
    settings = get_settings()
    if not settings.openrouter_api_key:
        logger.warning("OPENROUTER_API_KEY not set")
        return None
    policy = get_policy()
    if _daily_spend_usd() >= policy.openrouter_daily_cap_usd:
        raise LlmCapExceeded("OpenRouter daily cap reached")

    routes = get_llm_routes()
    route = routes.routes.get(route_name)
    if not route:
        raise LlmRouteError(f"route {route_name} not found")
    if route.mode == "free" and not route.allow_free:
        raise LlmRouteError(f"route {route_name} cannot use free mode")

    models_to_try: list[str | None] = []
    if route.mode == "model":
        models_to_try = [route.model]
        models_to_try.extend(route.fallbacks)
    else:
        models_to_try = [None]

    user_msg = user + "\n\nDATA:\n" + json.dumps(payload, ensure_ascii=False)
    last_error: Exception | None = None

    for attempt_model in models_to_try:
        r = route.model_copy()
        if attempt_model:
            r.mode = "model"
            r.model = attempt_model
        body = _build_body(r, route_name, schema, system, user_msg)
        try:
            with httpx.Client(timeout=120.0) as client:
                resp = client.post(
                    OPENROUTER_URL,
                    headers={
                        "Authorization": f"Bearer {settings.openrouter_api_key}",
                        "Content-Type": "application/json",
                    },
                    json=body,
                )
            if resp.status_code != 200:
                last_error = RuntimeError(resp.text[:300])
                continue
            data = resp.json()
            content = data["choices"][0]["message"]["content"]
            if not _validate_numbers(payload, content):
                last_error = ValueError("hallucinated numbers")
                continue
            parsed = schema.model_validate_json(content)
            usage = data.get("usage") or {}
            pt = int(usage.get("prompt_tokens") or 0)
            ct = int(usage.get("completion_tokens") or 0)
            resp_model = data.get("model") or body.get("model")
            cost = _estimate_cost(pt, ct, str(resp_model))
            db = get_db()
            with db.session() as conn:
                conn.execute(
                    """
                    INSERT INTO llm_calls(route, requested_model, response_model, prompt_tokens, completion_tokens, cost_usd, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        route_name,
                        body.get("model"),
                        resp_model,
                        pt,
                        ct,
                        cost,
                        utc_now_iso(),
                    ),
                )
            return parsed
        except Exception as e:
            last_error = e
            continue
    logger.warning("LLM complete failed for %s: %s", route_name, last_error)
    return None
