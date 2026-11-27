from __future__ import annotations

import httpx

from ai_wb.config import get_llm_routes
from ai_wb.settings import get_settings

OPENROUTER_EMBED_URL = "https://openrouter.ai/api/v1/embeddings"


def embed_texts(texts: list[str]) -> list[list[float]]:
    settings = get_settings()
    if not settings.openrouter_api_key:
        raise RuntimeError("OPENROUTER_API_KEY not set")
    routes = get_llm_routes()
    embed_route = routes.routes.get("embed")
    model = settings.embed_model
    if embed_route and embed_route.model:
        model = embed_route.model
    with httpx.Client(timeout=60.0) as client:
        resp = client.post(
            OPENROUTER_EMBED_URL,
            headers={
                "Authorization": f"Bearer {settings.openrouter_api_key}",
                "Content-Type": "application/json",
            },
            json={"model": model, "input": texts},
        )
    if resp.status_code != 200:
        raise RuntimeError(f"embeddings failed: {resp.status_code} {resp.text[:300]}")
    data = resp.json()
    items = sorted(data["data"], key=lambda x: x["index"])
    return [item["embedding"] for item in items]
