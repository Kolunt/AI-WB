from __future__ import annotations

import logging
from typing import Any

from ai_wb.config import get_policy
from ai_wb.crews.persist import save_explanation
from ai_wb.crews.review_crew import run_review_anomaly, run_review_incident
from ai_wb.llm.circuit import LlmCircuitPaused, defer_anomaly, is_paused
from ai_wb.detect.periods import run_period_anomalies
from ai_wb.max.notify import notify_anomaly_explained, notify_incident_crew_explain
from ai_wb.notify.email import send_incident_email, send_morning_digest
from ai_wb.settings import get_settings
from ai_wb.store.db import get_db, utc_now_iso

logger = logging.getLogger(__name__)


def _explain_anomaly(
    anomaly_id: int,
    advert_id: int | None,
    operator_notes: str = "",
) -> None:
    result = run_review_anomaly(anomaly_id, advert_id, operator_notes=operator_notes)
    if not result:
        if is_paused():
            defer_anomaly(anomaly_id)
        return
    save_explanation(
        None,
        anomaly_id,
        result.text,
        result.action,
        {"suggested_daily_limit_rub": result.suggested_daily_limit_rub},
    )
    now = utc_now_iso()
    db = get_db()
    with db.session() as conn:
        conn.execute(
            "UPDATE anomalies SET status = 'explained', updated_at = ? WHERE id = ?",
            (now, anomaly_id),
        )
    notify_anomaly_explained(anomaly_id, result.text, result.action)


def handle_anomaly_opened(payload: dict[str, Any]) -> None:
    anomaly_id = int(payload["anomaly_id"])
    if is_paused():
        defer_anomaly(anomaly_id)
        return
    db = get_db()
    with db.session() as conn:
        row = conn.execute(
            "SELECT advert_id FROM anomalies WHERE id = ?", (anomaly_id,)
        ).fetchone()
    if not row:
        return
    try:
        _explain_anomaly(anomaly_id, row["advert_id"])
    except LlmCircuitPaused:
        defer_anomaly(anomaly_id)
    except Exception as e:
        logger.exception("anomaly review failed: %s", e)


def _explain_incident(incident_id: int, operator_notes: str = "", event: str = "incident_opened") -> None:
    result = run_review_incident(incident_id, event=event, operator_notes=operator_notes)
    if result:
        save_explanation(
            incident_id,
            None,
            result.text,
            result.action,
            {"suggested_daily_limit_rub": result.suggested_daily_limit_rub},
        )
        if event == "incident_opened":
            send_incident_email(incident_id, result.text)
        notify_incident_crew_explain(incident_id, result.text, result.action, event)
    elif event == "incident_opened":
        send_incident_email(incident_id, None)


def handle_incident_opened(payload: dict[str, Any]) -> None:
    incident_id = int(payload["incident_id"])
    if is_paused():
        logger.info("incident review skipped: OpenRouter circuit paused")
        return
    try:
        _explain_incident(incident_id)
    except Exception as e:
        logger.exception("incident review failed: %s", e)


def handle_case_reexplain(payload: dict[str, Any]) -> None:
    from ai_wb.cases.messages import gather_operator_notes
    from ai_wb.store.db import get_db

    case_type = payload.get("case_type")
    case_id = int(payload["case_id"])
    if case_type not in ("anomaly", "incident"):
        logger.warning("case_reexplain: unknown case_type %s", case_type)
        return
    if is_paused():
        logger.info("case_reexplain skipped: OpenRouter circuit paused")
        return
    db = get_db()
    with db.session() as conn:
        notes = gather_operator_notes(conn, case_type, case_id)
    try:
        if case_type == "anomaly":
            with db.session() as conn:
                row = conn.execute(
                    "SELECT advert_id FROM anomalies WHERE id = ?", (case_id,)
                ).fetchone()
            if not row:
                return
            _explain_anomaly(case_id, row["advert_id"], operator_notes=notes)
        else:
            _explain_incident(case_id, operator_notes=notes, event="case_reexplain")
    except LlmCircuitPaused:
        logger.info("case_reexplain deferred: circuit paused")
    except Exception as e:
        logger.exception("case_reexplain failed: %s", e)


def handle_daily_review(_payload: dict[str, Any]) -> None:
    policy = get_policy()
    run_period_anomalies()
    db = get_db()
    with db.session() as conn:
        rows = conn.execute(
            "SELECT id, advert_id FROM anomalies WHERE status = 'open' ORDER BY id DESC LIMIT ?",
            (policy.crew.daily_anomaly_explain_limit,),
        ).fetchall()
    if is_paused():
        logger.info("daily anomaly explains skipped: OpenRouter circuit paused")
        send_morning_digest()
        return
    for row in rows:
        try:
            _explain_anomaly(int(row["id"]), row["advert_id"])
        except LlmCircuitPaused:
            defer_anomaly(int(row["id"]))
            break
        except Exception as e:
            logger.exception("daily anomaly explain failed: %s", e)
    send_morning_digest()
