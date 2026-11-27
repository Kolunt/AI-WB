from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ai_wb.max.client import get_bot_info, try_register_webhook_from_settings, webhook_status
from ai_wb.max.invites import create_invite, delete_invite, list_invites
from ai_wb.max.notify import list_subscribers, revoke_subscriber
from ai_wb.settings import get_settings

router = APIRouter()


class InviteCreate(BaseModel):
    label: str = Field(min_length=1, max_length=200)


@router.post("/api/settings/max/invites")
def api_max_invites_create(body: InviteCreate) -> JSONResponse:
    try:
        row = create_invite(body.label)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    return JSONResponse(row)


@router.get("/api/settings/max/invites")
def api_max_invites_list() -> JSONResponse:
    return JSONResponse({"invites": list_invites()})


@router.delete("/api/settings/max/invites/{invite_id}")
def api_max_invites_delete(invite_id: int) -> JSONResponse:
    if not delete_invite(invite_id):
        raise HTTPException(404, "invite not found or already used")
    return JSONResponse({"ok": True})


@router.get("/api/settings/max/subscribers")
def api_max_subscribers_list() -> JSONResponse:
    return JSONResponse({"subscribers": list_subscribers()})


@router.delete("/api/settings/max/subscribers/{subscriber_id}")
def api_max_subscribers_revoke(subscriber_id: int) -> JSONResponse:
    if not revoke_subscriber(subscriber_id):
        raise HTTPException(404, "subscriber not found")
    return JSONResponse({"ok": True})


@router.post("/api/settings/max/webhook/register")
def api_max_webhook_register() -> JSONResponse:
    result = try_register_webhook_from_settings()
    if not result.get("ok"):
        return JSONResponse(result, status_code=400)
    return JSONResponse(result)
