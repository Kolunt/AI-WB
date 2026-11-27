from __future__ import annotations

import logging

from ai_wb.anomalies.bootstrap import enqueue_pending_anomaly_explains
from ai_wb.config import get_policy
from ai_wb.flow import enqueue_event
from ai_wb.llm.circuit import (
    drain_deferred,
    is_openrouter_rate_limit,
    is_paused,
    record_probe,
    resume,
)
from ai_wb.llm.embeddings import embed_texts

logger = logging.getLogger(__name__)


def openrouter_probe() -> None:
    """While circuit is paused, ping embeddings; on success resume explain queue."""
    if not is_paused():
        return
    ok = False
    try:
        embed_texts(["ping"])
        ok = True
    except Exception as e:
        logger.info("openrouter probe failed: %s", str(e)[:300])
        if is_openrouter_rate_limit(e):
            ok = False
        else:
            ok = False
    record_probe(ok)
    if not ok:
        return
    resume()
    policy = get_policy()
    limit = int(policy.crew.openrouter_resume_explain_limit)
    n = enqueue_pending_anomaly_explains(limit)
    deferred = drain_deferred(limit)
    for aid in deferred:
        enqueue_event("anomaly_opened", {"anomaly_id": aid})
    if n or deferred:
        logger.info(
            "openrouter probe resume: enqueued %s pending + %s deferred",
            n,
            len(deferred),
        )
