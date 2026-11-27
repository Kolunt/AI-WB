from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from ai_wb.api.routes_ui import _anomaly_to_dict
from ai_wb.cases.messages import insert_case_message
from ai_wb.cases.timeline import build_timeline, reexplain_pending
from ai_wb.flow import enqueue_event
from ai_wb.llm.circuit import is_paused
from ai_wb.store.db import get_db

router = APIRouter()


def _incident_detail(conn, incident_id: int) -> dict[str, Any]:
    row = conn.execute(
        """
        SELECT i.*, c.name AS campaign_name
        FROM incidents i
        LEFT JOIN campaigns c ON c.advert_id = i.advert_id
        WHERE i.id = ?
        """,
        (incident_id,),
    ).fetchone()
    if not row:
        raise LookupError("incident not found")
    d = dict(row)
    try:
        d["payload"] = json.loads(d.pop("payload_json") or "{}")
    except json.JSONDecodeError:
        d["payload"] = {}
    ex = conn.execute(
        "SELECT text, action FROM explanations WHERE incident_id = ? ORDER BY id DESC LIMIT 1",
        (incident_id,),
    ).fetchone()
    d["explanation"] = ex["text"] if ex else None
    d["suggested_action"] = ex["action"] if ex else None
    d["review_error"] = None
    status = d.get("status")
    if status in ("open", "explained") and not d["explanation"]:
        err_row = conn.execute(
            """
            SELECT ok, output_json FROM crew_runs
            WHERE crew_name = 'review' AND event IN ('incident_opened', 'case_reexplain')
              AND CAST(json_extract(inputs_json, '$.incident_id') AS INTEGER) = ?
            ORDER BY id DESC LIMIT 1
            """,
            (incident_id,),
        ).fetchone()
        if err_row and not err_row["ok"]:
            try:
                out = json.loads(err_row["output_json"] or "{}")
                if isinstance(out, dict) and out.get("error"):
                    d["review_error"] = str(out["error"])[:500]
            except json.JSONDecodeError:
                d["review_error"] = "разбор не удался"
    d["read_only"] = status == "dismissed"
    d["messages"] = build_timeline(conn, "incident", incident_id)
    d["reexplain_pending"] = reexplain_pending(conn, "incident", incident_id, status)
    return d


@router.get("/api/incidents/{incident_id}")
def api_incident_detail(incident_id: int) -> JSONResponse:
    db = get_db()
    with db.session() as conn:
        try:
            d = _incident_detail(conn, incident_id)
        except LookupError:
            raise HTTPException(404, "incident not found")
        if d["status"] not in ("open", "explained", "dismissed"):
            raise HTTPException(404, "incident not available")
    return JSONResponse(d)


@router.get("/api/anomalies/{anomaly_id}")
def api_anomaly_detail(anomaly_id: int) -> JSONResponse:
    db = get_db()
    with db.session() as conn:
        row = conn.execute(
            """
            SELECT a.*, c.name AS campaign_name
            FROM anomalies a
            LEFT JOIN campaigns c ON c.advert_id = a.advert_id
            WHERE a.id = ?
            """,
            (anomaly_id,),
        ).fetchone()
        if not row or row["status"] not in ("open", "explained"):
            raise HTTPException(404, "anomaly not found")
        ex = conn.execute(
            """
            SELECT text, action FROM explanations
            WHERE anomaly_id = ? ORDER BY id DESC LIMIT 1
            """,
            (anomaly_id,),
        ).fetchone()
        d = _anomaly_to_dict(row, ex, conn)
        d["can_review"] = row["status"] == "explained"
        d["linked_incident_id"] = row["incident_id"]
        d["messages"] = build_timeline(conn, "anomaly", anomaly_id)
        d["reexplain_pending"] = reexplain_pending(conn, "anomaly", anomaly_id, row["status"])
        d["read_only"] = False
    return JSONResponse(d)


def _post_case_message(case_type: str, case_id: int, body: dict[str, Any]) -> JSONResponse:
    text = str(body.get("text", "")).strip()
    reexplain = bool(body.get("reexplain"))
    if not text and not reexplain:
        raise HTTPException(400, "text required")
    if is_paused() and reexplain:
        return JSONResponse(status_code=503, content={"error": "llm_circuit_paused"})
    db = get_db()
    with db.session() as conn:
        if case_type == "anomaly":
            row = conn.execute("SELECT status FROM anomalies WHERE id = ?", (case_id,)).fetchone()
            if not row or row["status"] not in ("open", "explained"):
                raise HTTPException(404, "anomaly not found")
        else:
            row = conn.execute("SELECT status FROM incidents WHERE id = ?", (case_id,)).fetchone()
            if not row or row["status"] not in ("open", "explained"):
                raise HTTPException(404, "incident not available")
        if text:
            meta: dict[str, Any] | None = {"reexplain_requested": True} if reexplain else None
            insert_case_message(conn, case_type, case_id, "user", text, meta)
        elif reexplain:
            insert_case_message(
                conn,
                case_type,
                case_id,
                "user",
                "Переобъясните с учётом переписки.",
                {"reexplain_requested": True},
            )
    if reexplain:
        enqueue_event("case_reexplain", {"case_type": case_type, "case_id": case_id})
    return JSONResponse({"ok": True, "reexplain_enqueued": reexplain})


@router.post("/api/anomalies/{anomaly_id}/messages")
def api_anomaly_messages(anomaly_id: int, body: dict[str, Any]) -> JSONResponse:
    return _post_case_message("anomaly", anomaly_id, body)


@router.post("/api/incidents/{incident_id}/messages")
def api_incident_messages(incident_id: int, body: dict[str, Any]) -> JSONResponse:
    return _post_case_message("incident", incident_id, body)
