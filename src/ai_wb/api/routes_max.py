from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Header, Request
from fastapi.responses import JSONResponse

from ai_wb.max.client import WEBHOOK_HEADER
from ai_wb.max.webhook import handle_update, verify_webhook_secret

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/api/max/webhook")
async def max_webhook(
    request: Request,
    x_max_bot_api_secret: str | None = Header(default=None, alias=WEBHOOK_HEADER),
) -> JSONResponse:
    if not verify_webhook_secret(x_max_bot_api_secret):
        return JSONResponse({"ok": False, "error": "invalid secret"}, status_code=403)
    try:
        body: dict[str, Any] = await request.json()
    except Exception:
        return JSONResponse({"ok": False, "error": "invalid json"}, status_code=400)
    try:
        handle_update(body)
    except Exception as e:
        logger.exception("max webhook handle failed: %s", e)
    return JSONResponse({"ok": True})
