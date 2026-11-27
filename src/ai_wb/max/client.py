from __future__ import annotations

import logging
from typing import Any

import httpx

from ai_wb.settings import get_settings

logger = logging.getLogger(__name__)

MAX_API_BASE = "https://platform-api2.max.ru"
WEBHOOK_HEADER = "X-Max-Bot-Api-Secret"


def _token() -> str:
    return (get_settings().max_bot_token or "").strip()


def _headers() -> dict[str, str]:
    token = _token()
    if not token:
        raise ValueError("MAX_BOT_TOKEN not configured")
    return {"Authorization": token}


def get_bot_info() -> dict[str, Any]:
    with httpx.Client(timeout=20.0) as client:
        r = client.get(f"{MAX_API_BASE}/me", headers=_headers())
        r.raise_for_status()
        return r.json()


def send_message(chat_id: int | None, user_id: int | None, text: str) -> dict[str, Any]:
    params: dict[str, int] = {}
    if chat_id is not None:
        params["chat_id"] = int(chat_id)
    elif user_id is not None:
        params["user_id"] = int(user_id)
    else:
        raise ValueError("chat_id or user_id required")
    body = {"text": text[:4000]}
    with httpx.Client(timeout=20.0) as client:
        r = client.post(
            f"{MAX_API_BASE}/messages",
            headers={**_headers(), "Content-Type": "application/json"},
            params=params,
            json=body,
        )
        r.raise_for_status()
        return r.json()


def register_webhook(url: str, secret: str) -> None:
    payload = {
        "url": url,
        "update_types": ["message_created", "bot_started"],
    }
    if secret:
        payload["secret"] = secret
    with httpx.Client(timeout=30.0) as client:
        r = client.post(
            f"{MAX_API_BASE}/subscriptions",
            headers={**_headers(), "Content-Type": "application/json"},
            json=payload,
        )
        r.raise_for_status()


def webhook_status() -> dict[str, Any]:
    from ai_wb.store.db import get_db

    settings = get_settings()
    db = get_db()
    with db.session() as conn:
        reg = conn.execute(
            "SELECT value FROM job_meta WHERE key = 'max_webhook_registered_at'"
        ).fetchone()
        err = conn.execute(
            "SELECT value FROM job_meta WHERE key = 'max_webhook_error'"
        ).fetchone()
    public = (settings.app_public_url or "").strip()
    https_ok = public.startswith("https://")
    return {
        "registered": bool(reg),
        "registered_at": reg["value"] if reg else None,
        "last_error": err["value"] if err else None,
        "webhook_url": f"{public.rstrip('/')}/api/max/webhook" if https_ok else None,
        "https_required": not https_ok,
    }


def save_webhook_success() -> None:
    from ai_wb.store.db import get_db, utc_now_iso

    db = get_db()
    with db.session() as conn:
        db.set_meta(conn, "max_webhook_registered_at", utc_now_iso())
        conn.execute("DELETE FROM job_meta WHERE key = 'max_webhook_error'")


def save_webhook_error(message: str) -> None:
    from ai_wb.store.db import get_db

    db = get_db()
    with db.session() as conn:
        db.set_meta(conn, "max_webhook_error", message[:500])


def try_register_webhook_from_settings() -> dict[str, Any]:
    settings = get_settings()
    public = (settings.app_public_url or "").strip()
    if not public.startswith("https://"):
        return {"ok": False, "error": "APP_PUBLIC_URL must be https:// for MAX webhook"}
    if not _token():
        return {"ok": False, "error": "MAX_BOT_TOKEN not configured"}
    url = f"{public.rstrip('/')}/api/max/webhook"
    secret = (settings.max_webhook_secret or "").strip()
    try:
        register_webhook(url, secret)
        save_webhook_success()
        return {"ok": True, "webhook_url": url}
    except Exception as e:
        save_webhook_error(str(e))
        logger.exception("max webhook register failed")
        return {"ok": False, "error": str(e)[:500]}
