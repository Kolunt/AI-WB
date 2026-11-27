from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ai_wb.flow import enqueue_event
from ai_wb.tools.memory_tools import search_similar_cases
from ai_wb.tools.read_tools import (
    get_campaign_stats,
    get_incident,
    list_anomalies_open,
    list_drafts_proposed,
    list_open_incidents,
)
from ai_wb.wb.execute import WriteBlockedError, execute_create_draft, execute_daily_limit, execute_pause

router = APIRouter(prefix="/mcp", tags=["mcp"])


class ToolCall(BaseModel):
    name: str
    arguments: dict[str, Any] = {}


@router.get("/tools")
def list_tools() -> dict[str, Any]:
    return {
        "tools": [
            {"name": "list_incidents", "description": "Open incidents"},
            {"name": "get_campaign_series", "description": "Stats series for advert_id"},
            {"name": "list_anomalies", "description": "Open anomalies"},
            {"name": "list_drafts", "description": "Proposed drafts"},
            {"name": "explain_incident", "description": "Get incident row"},
            {"name": "search_similar_cases", "description": "Qdrant similar incidents"},
            {"name": "run_review", "description": "Queue daily review"},
            {"name": "run_launch", "description": "Queue launch crew"},
            {"name": "confirm_pause", "description": "Pause campaign (confirmed=true)"},
            {"name": "confirm_daily_limit", "description": "Set daily limit (confirmed=true)"},
            {"name": "approve_draft", "description": "Create campaign from draft (confirmed=true)"},
        ]
    }


@router.post("/call")
def call_tool(body: ToolCall) -> dict[str, Any]:
    args = body.arguments
    name = body.name
    if name == "list_incidents":
        return {"result": list_open_incidents()}
    if name == "get_campaign_series":
        return {"result": get_campaign_stats(int(args["advert_id"]), int(args.get("days", 7)))}
    if name == "list_anomalies":
        return {"result": list_anomalies_open()}
    if name == "list_drafts":
        return {"result": list_drafts_proposed()}
    if name == "explain_incident":
        inc = get_incident(int(args["incident_id"]))
        return {"result": inc}
    if name == "search_similar_cases":
        aid = args.get("advert_id")
        return {
            "result": search_similar_cases(
                str(args.get("query", "")),
                int(aid) if aid is not None else None,
            )
        }
    if name == "run_review":
        enqueue_event("user_requested_review", {})
        return {"queued": True}
    if name == "run_launch":
        enqueue_event("user_requested_launch", {})
        return {"queued": True}
    if name == "confirm_pause":
        if not args.get("confirmed"):
            raise HTTPException(400, "confirmed=true required")
        try:
            return execute_pause(int(args["advert_id"]), args.get("incident_id"))
        except WriteBlockedError as e:
            raise HTTPException(403, str(e))
    if name == "confirm_daily_limit":
        if not args.get("confirmed"):
            raise HTTPException(400, "confirmed=true required")
        try:
            return execute_daily_limit(
                int(args["advert_id"]), float(args["limit_rub"]), args.get("incident_id")
            )
        except WriteBlockedError as e:
            raise HTTPException(403, str(e))
    if name == "approve_draft":
        if not args.get("confirmed"):
            raise HTTPException(400, "confirmed=true required")
        try:
            return execute_create_draft(int(args["draft_id"]))
        except WriteBlockedError as e:
            raise HTTPException(403, str(e))
    raise HTTPException(404, f"unknown tool {name}")
