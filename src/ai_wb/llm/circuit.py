from __future__ import annotations

import json
import logging
import threading
from typing import Any

from ai_wb.store.db import Database, get_db, utc_now_iso

logger = logging.getLogger(__name__)

_lock = threading.Lock()

META_PAUSED = "llm_circuit_paused"
META_REASON = "llm_circuit_reason"
META_PAUSED_AT = "llm_circuit_paused_at"
META_DEFERRED = "llm_circuit_deferred"
META_LAST_PROBE_AT = "llm_circuit_last_probe_at"
META_LAST_PROBE_OK = "llm_circuit_last_probe_ok"


class LlmCircuitPaused(Exception):
    """OpenRouter circuit is paused (rate limit); do not call crew."""


def is_llm_rate_limit(exc_or_message: str | BaseException) -> bool:
    msg = str(exc_or_message).lower()
    if "429" in msg:
        return True
    if "rate limit" in msg or "rate_limit" in msg:
        return True
    if "free-models-per-day" in msg:
        return True
    if "too many requests" in msg:
        return True
    return False


def is_openrouter_rate_limit(exc_or_message: str | BaseException) -> bool:
    """Deprecated alias for is_llm_rate_limit."""
    return is_llm_rate_limit(exc_or_message)


def _read_deferred(db: Database, conn) -> list[int]:
    raw = db.get_meta(conn, META_DEFERRED)
    if not raw:
        return []
    try:
        data = json.loads(raw)
        if isinstance(data, list):
            return [int(x) for x in data]
    except (json.JSONDecodeError, TypeError, ValueError):
        pass
    return []


def _write_deferred(db: Database, conn, ids: list[int]) -> None:
    db.set_meta(conn, META_DEFERRED, json.dumps(ids))


def is_paused() -> bool:
    db = get_db()
    with db.session() as conn:
        return db.get_meta(conn, META_PAUSED) == "1"


def pause(reason: str) -> None:
    with _lock:
        db = get_db()
        now = utc_now_iso()
        with db.session() as conn:
            db.set_meta(conn, META_PAUSED, "1")
            db.set_meta(conn, META_REASON, (reason or "")[:500])
            db.set_meta(conn, META_PAUSED_AT, now)
        logger.warning("OpenRouter circuit PAUSED: %s", reason[:200])


def resume() -> None:
    with _lock:
        db = get_db()
        with db.session() as conn:
            db.set_meta(conn, META_PAUSED, "0")
            db.set_meta(conn, META_REASON, "")
        logger.info("OpenRouter circuit RESUMED")


def defer_anomaly(anomaly_id: int) -> None:
    aid = int(anomaly_id)
    with _lock:
        db = get_db()
        with db.session() as conn:
            ids = _read_deferred(db, conn)
            if aid not in ids:
                ids.append(aid)
                _write_deferred(db, conn, ids)


def drain_deferred(limit: int) -> list[int]:
    limit = max(0, int(limit))
    with _lock:
        db = get_db()
        with db.session() as conn:
            ids = _read_deferred(db, conn)
            if not ids or limit <= 0:
                return []
            take = ids[:limit]
            rest = ids[limit:]
            _write_deferred(db, conn, rest)
            return take


def record_probe(ok: bool) -> None:
    db = get_db()
    now = utc_now_iso()
    with db.session() as conn:
        db.set_meta(conn, META_LAST_PROBE_AT, now)
        db.set_meta(conn, META_LAST_PROBE_OK, "1" if ok else "0")


def snapshot() -> dict[str, Any]:
    db = get_db()
    with db.session() as conn:
        paused = db.get_meta(conn, META_PAUSED) == "1"
        return {
            "paused": paused,
            "reason": db.get_meta(conn, META_REASON) or None,
            "paused_at": db.get_meta(conn, META_PAUSED_AT),
            "last_probe_at": db.get_meta(conn, META_LAST_PROBE_AT),
            "last_probe_ok": db.get_meta(conn, META_LAST_PROBE_OK) == "1",
            "deferred_count": len(_read_deferred(db, conn)),
        }


def assert_crew_allowed() -> None:
    if is_paused():
        raise LlmCircuitPaused("OpenRouter circuit paused")
