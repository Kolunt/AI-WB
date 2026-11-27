from __future__ import annotations

import logging
import queue
import threading
from typing import Any, Callable

logger = logging.getLogger(__name__)

_event_queue: queue.Queue[tuple[str, dict[str, Any]]] = queue.Queue()
_handlers: dict[str, list[Callable[[dict[str, Any]], None]]] = {}
_worker_started = False


def register_handler(event: str, fn: Callable[[dict[str, Any]], None]) -> None:
    _handlers.setdefault(event, []).append(fn)


def enqueue_event(event: str, payload: dict[str, Any]) -> None:
    _event_queue.put((event, payload))
    _ensure_worker()


def _ensure_worker() -> None:
    global _worker_started
    if _worker_started:
        return
    _worker_started = True
    t = threading.Thread(target=_worker_loop, daemon=True, name="flow-worker")
    t.start()


def _worker_loop() -> None:
    while True:
        event, payload = _event_queue.get()
        try:
            for fn in _handlers.get(event, []):
                try:
                    fn(payload)
                except Exception as e:
                    logger.exception("handler %s failed: %s", event, e)
        finally:
            _event_queue.task_done()


def setup_flow_handlers() -> None:
    from ai_wb.crews.review import (
        handle_anomaly_opened,
        handle_case_reexplain,
        handle_daily_review,
        handle_incident_opened,
    )
    from ai_wb.crews.launch import handle_daily_launch, handle_user_launch

    register_handler("anomaly_opened", handle_anomaly_opened)
    register_handler("incident_opened", handle_incident_opened)
    register_handler("case_reexplain", handle_case_reexplain)
    register_handler("daily_review", handle_daily_review)
    register_handler("daily_launch", handle_daily_launch)
    register_handler("user_requested_launch", handle_user_launch)
    register_handler("user_requested_review", handle_daily_review)
