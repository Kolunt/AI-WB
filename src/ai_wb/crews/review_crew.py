from __future__ import annotations

import logging
import time
from typing import Any

from crewai import Task

from ai_wb.config import get_policy
from ai_wb.crews.builder import build_crew
from ai_wb.crews.persist import log_crew_run
from ai_wb.crews.schemas import ExplanationOut
from ai_wb.llm.circuit import (
    LlmCircuitPaused,
    assert_crew_allowed,
    is_llm_rate_limit,
    pause,
)

logger = logging.getLogger(__name__)


def _parse_explanation(task: Task | None) -> ExplanationOut | None:
    if not task or not task.output:
        return None
    parsed = task.output.pydantic
    if isinstance(parsed, ExplanationOut):
        return parsed
    raw = getattr(task.output, "raw", None) or ""
    if not raw.strip():
        return None
    try:
        return ExplanationOut.model_validate_json(raw)
    except Exception as e:
        logger.warning("ExplanationOut parse failed: %s", e)
        return None


def _failed_output(task: Task | None, message: str) -> dict[str, Any]:
    raw = ""
    if task and task.output:
        raw = getattr(task.output, "raw", None) or ""
    return {"error": message, "raw_preview": raw[:1000]}


def run_review_incident(
    incident_id: int,
    event: str = "incident_opened",
    operator_notes: str = "",
) -> ExplanationOut | None:
    assert_crew_allowed()
    notes = (operator_notes or "").strip() or "нет"
    format_kwargs = {"incident_id": incident_id, "operator_notes": notes}
    inputs: dict[str, Any] = {"incident_id": incident_id, "operator_notes": notes}
    t0 = time.monotonic()
    try:
        crew, tasks, _ = build_crew("review_incident", format_kwargs)
        crew.kickoff(inputs=inputs)
        duration = int((time.monotonic() - t0) * 1000)
        explain_task = tasks.get("explain")
        parsed = _parse_explanation(explain_task)
        if parsed is None:
            log_crew_run(
                event,
                "review",
                inputs,
                _failed_output(explain_task, "invalid or missing ExplanationOut"),
                False,
                duration,
            )
            return None
        log_crew_run(event, "review", inputs, parsed.model_dump(), True, duration)
        return parsed
    except LlmCircuitPaused:
        raise
    except Exception as e:
        duration = int((time.monotonic() - t0) * 1000)
        if is_llm_rate_limit(e):
            pause(str(e))
        log_crew_run(event, "review", inputs, {"error": str(e)}, False, duration)
        logger.exception("review crew failed: %s", e)
        return None


def _anomaly_crew_id() -> str:
    if get_policy().crew.anomaly_review_lite:
        return "review_anomaly_lite"
    return "review_anomaly"


def run_review_anomaly(
    anomaly_id: int,
    advert_id: int | None,
    operator_notes: str = "",
) -> ExplanationOut | None:
    assert_crew_allowed()
    aid = advert_id or 0
    notes = (operator_notes or "").strip() or "нет"
    crew_id = _anomaly_crew_id()
    format_kwargs = {"anomaly_id": anomaly_id, "advert_id": aid, "operator_notes": notes}
    inputs: dict[str, Any] = {
        "anomaly_id": anomaly_id,
        "advert_id": advert_id,
        "operator_notes": notes,
    }
    t0 = time.monotonic()
    try:
        crew, tasks, _ = build_crew(crew_id, format_kwargs)
        crew.kickoff(inputs=inputs)
        duration = int((time.monotonic() - t0) * 1000)
        explain_task = tasks.get("explain")
        parsed = _parse_explanation(explain_task)
        log_crew_run(
            "daily_review",
            crew_id,
            inputs,
            parsed.model_dump() if parsed else _failed_output(
                explain_task, "invalid or missing ExplanationOut"
            ),
            bool(parsed),
            duration,
        )
        return parsed
    except LlmCircuitPaused:
        raise
    except Exception as e:
        duration = int((time.monotonic() - t0) * 1000)
        if is_llm_rate_limit(e):
            pause(str(e))
        log_crew_run("daily_review", crew_id, inputs, {"error": str(e)}, False, duration)
        logger.exception("anomaly review failed: %s", e)
        return None
