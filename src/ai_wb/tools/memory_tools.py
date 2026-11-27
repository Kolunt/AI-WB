from __future__ import annotations

from ai_wb.config import get_policy
from ai_wb.memory.qdrant_store import search_similar
from ai_wb.settings import get_settings


def search_similar_cases(query: str, advert_id: int | None = None) -> list[dict]:
    """Semantic search over past incidents and explanations. Confirm numbers via SQLite tools."""
    policy = get_policy()
    return search_similar(
        query,
        advert_id=advert_id,
        limit=policy.memory.similar_limit,
        min_score=policy.memory.min_score,
    )
