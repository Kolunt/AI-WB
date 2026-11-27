from __future__ import annotations

import logging
from typing import Any

from ai_wb.max.client import send_message
from ai_wb.max.invites import redeem_code
from ai_wb.settings import get_settings
from ai_wb.store.db import get_db

logger = logging.getLogger(__name__)


def verify_webhook_secret(header_value: str | None) -> bool:
    expected = (get_settings().max_webhook_secret or "").strip()
    if not expected:
        return True
    return (header_value or "").strip() == expected


def _message_text(message: dict[str, Any]) -> str:
    body = message.get("body") or {}
    if isinstance(body, dict):
        return str(body.get("text") or "").strip()
    return ""


def _extract_ids(update: dict[str, Any]) -> tuple[int | None, int | None, str]:
    """Return max_user_id, chat_id, text."""
    update_type = update.get("update_type") or ""
    chat_id = update.get("chat_id")
    message = update.get("message") or {}
    text = ""
    user_id: int | None = None

    if update_type == "message_created" and message:
        text = _message_text(message)
        sender = message.get("sender") or {}
        if isinstance(sender, dict) and sender.get("user_id") is not None:
            user_id = int(sender["user_id"])
        recipient = message.get("recipient") or {}
        if chat_id is None and isinstance(recipient, dict):
            cid = recipient.get("chat_id")
            if cid is not None:
                chat_id = int(cid)
    elif update_type == "bot_started":
        user = update.get("user") or {}
        if isinstance(user, dict) and user.get("user_id") is not None:
            user_id = int(user["user_id"])
        if chat_id is None and user_id is not None:
            chat_id = user_id

    if chat_id is not None:
        chat_id = int(chat_id)
    return user_id, chat_id, text


def handle_update(update: dict[str, Any]) -> None:
    update_type = update.get("update_type") or ""
    user_id, chat_id, text = _extract_ids(update)
    if chat_id is None and user_id is None:
        logger.debug("max update ignored: no chat/user %s", update_type)
        return

    if update_type == "bot_started" and not text:
        text = ""

    if not text:
        if update_type in ("bot_started", "message_created"):
            reply = (
                "Отправьте одноразовый код из настроек AI-WB (формат AIWB-XXXX-XXXX), "
                "чтобы подписаться на уведомления."
            )
            try:
                send_message(chat_id, user_id, reply)
            except Exception as e:
                logger.warning("max welcome send failed: %s", e)
        return

    if user_id is None:
        user_id = chat_id
    if chat_id is None:
        chat_id = user_id
    if user_id is None or chat_id is None:
        return

    db = get_db()
    with db.session() as conn:
        ok, msg = redeem_code(conn, text, int(user_id), int(chat_id))
    try:
        send_message(int(chat_id), int(user_id), msg)
    except Exception as e:
        logger.warning("max redeem reply failed: %s", e)
        if not ok:
            logger.info("max redeem failed for user %s: %s", user_id, msg)
