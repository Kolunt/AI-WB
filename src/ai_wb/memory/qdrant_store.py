from __future__ import annotations

import hashlib
import logging
from typing import Any

from ai_wb.config import get_policy
from ai_wb.llm.embeddings import embed_texts
from ai_wb.settings import get_settings

logger = logging.getLogger(__name__)

_client = None
_vector_size: int | None = None


def _point_id(source_type: str, source_id: int) -> int:
    h = hashlib.sha256(f"{source_type}:{source_id}".encode()).hexdigest()
    return int(h[:15], 16)


def _get_client():
    global _client
    if _client is not None:
        return _client
    try:
        from qdrant_client import QdrantClient
    except ImportError:
        return None
    settings = get_settings()
    kwargs: dict[str, Any] = {"url": settings.qdrant_url}
    if settings.qdrant_api_key:
        kwargs["api_key"] = settings.qdrant_api_key
    _client = QdrantClient(**kwargs)
    return _client


def ensure_collection() -> bool:
    policy = get_policy()
    if not policy.memory.enabled:
        return False
    client = _get_client()
    if client is None:
        return False
    settings = get_settings()
    global _vector_size
    try:
        if _vector_size is None:
            _vector_size = len(embed_texts(["probe"])[0])
        from qdrant_client.models import Distance, VectorParams

        names = [c.name for c in client.get_collections().collections]
        if settings.qdrant_collection not in names:
            client.create_collection(
                collection_name=settings.qdrant_collection,
                vectors_config=VectorParams(size=_vector_size, distance=Distance.COSINE),
            )
        return True
    except Exception as e:
        logger.warning("qdrant ensure_collection failed: %s", e)
        return False


def qdrant_ok() -> bool:
    client = _get_client()
    if client is None:
        return False
    try:
        client.get_collections()
        return True
    except Exception:
        return False


def upsert_point(
    source_type: str,
    source_id: int,
    text: str,
    advert_id: int | None = None,
    nm_ids: list[int] | None = None,
) -> None:
    if not ensure_collection():
        return
    client = _get_client()
    settings = get_settings()
    from qdrant_client.models import PointStruct

    vector = embed_texts([text])[0]
    payload = {
        "source_type": source_type,
        "source_id": source_id,
        "advert_id": advert_id,
        "nm_ids": nm_ids or [],
        "snippet": text[:2000],
    }
    client.upsert(
        collection_name=settings.qdrant_collection,
        points=[PointStruct(id=_point_id(source_type, source_id), vector=vector, payload=payload)],
    )


def search_similar(
    query: str,
    advert_id: int | None = None,
    limit: int = 5,
    min_score: float = 0.75,
) -> list[dict[str, Any]]:
    policy = get_policy()
    if not policy.memory.enabled:
        return []
    if not ensure_collection():
        return []
    client = _get_client()
    settings = get_settings()
    from qdrant_client.models import Filter, FieldCondition, MatchValue

    vector = embed_texts([query])[0]
    query_filter = None
    if advert_id is not None:
        query_filter = Filter(
            must=[FieldCondition(key="advert_id", match=MatchValue(value=advert_id))]
        )
    try:
        if hasattr(client, "search"):
            results = client.search(
                collection_name=settings.qdrant_collection,
                query_vector=vector,
                limit=limit,
                query_filter=query_filter,
                score_threshold=min_score,
            )
        else:
            response = client.query_points(
                collection_name=settings.qdrant_collection,
                query=vector,
                limit=limit,
                query_filter=query_filter,
                score_threshold=min_score,
            )
            results = response.points
    except Exception as e:
        logger.warning("qdrant search failed: %s", e)
        return []
    out = []
    for r in results:
        p = r.payload or {}
        out.append(
            {
                "score": r.score,
                "source_type": p.get("source_type"),
                "source_id": p.get("source_id"),
                "snippet": p.get("snippet"),
            }
        )
    return out
