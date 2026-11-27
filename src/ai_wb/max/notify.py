from __future__ import annotations

import logging
from datetime import datetime, timezone

from ai_wb.config import get_policy
from ai_wb.max.client import send_message
from ai_wb.settings import get_settings
from ai_wb.store.db import get_db, utc_now_iso

logger = logging.getLogger(__name__)


def _can_send(conn, ref_key: str) -> bool:
    policy = get_policy().max
    row = conn.execute(
        "SELECT sent_at FROM max_notify_log WHERE kind = 'max' AND ref_key = ?",
        (ref_key,),
    ).fetchone()
    if not row:
        return True
    try:
        sent = datetime.fromisoformat(str(row["sent_at"]).replace("Z", "+00:00"))
        if sent.tzinfo is None:
            sent = sent.replace(tzinfo=timezone.utc)
        minutes = (datetime.now(timezone.utc) - sent).total_seconds() / 60
        return minutes >= policy.cooldown_minutes
    except ValueError:
        return True


def _mark_sent(conn, ref_key: str) -> None:
    conn.execute(
        """
        INSERT OR REPLACE INTO max_notify_log(kind, ref_key, sent_at)
        VALUES ('max', ?, ?)
        """,
        (ref_key, utc_now_iso()),
    )


def broadcast_max(text: str, ref_key: str) -> int:
    policy = get_policy().max
    if not policy.enabled:
        return 0
    settings = get_settings()
    if not (settings.max_bot_token or "").strip():
        return 0
    db = get_db()
    sent_count = 0
    with db.session() as conn:
        if not _can_send(conn, ref_key):
            return 0
        rows = conn.execute(
            """
            SELECT id, max_user_id, chat_id FROM max_subscribers
            WHERE revoked_at IS NULL
            """
        ).fetchall()
        for row in rows:
            try:
                send_message(int(row["chat_id"]), int(row["max_user_id"]), text)
                sent_count += 1
            except Exception as e:
                logger.warning("max notify to %s failed: %s", row["chat_id"], e)
        if sent_count:
            _mark_sent(conn, ref_key)
    return sent_count


def notify_anomaly_explained(anomaly_id: int, text: str, action: str | None) -> None:
    if not get_policy().max.notify_anomaly_explained:
        return
    base = get_settings().app_public_url.rstrip("/")
    action_bit = f"\nДействие агента: {action}" if action else ""
    body = (
        f"Аномалия #{anomaly_id} разобрана агентом.\n"
        f"{text[:1500]}{action_bit}\n"
        f"Открыть: {base}/anomalies/{anomaly_id}"
    )
    broadcast_max(body, f"anomaly:{anomaly_id}:explained")


def notify_incident_on_confirm(incident_id: int, anomaly_id: int, text: str) -> None:
    if not get_policy().max.notify_incident_on_confirm:
        return
    base = get_settings().app_public_url.rstrip("/")
    preview = (text or "")[:1200]
    body = (
        f"Подтверждён инцидент #{incident_id} (аномалия #{anomaly_id}).\n"
        f"{preview}\n"
        f"Открыть: {base}/incidents/{incident_id}"
    )
    broadcast_max(body, f"incident:{incident_id}:confirm")


def notify_incident_crew_explain(
    incident_id: int, text: str, action: str | None, event: str
) -> None:
    policy = get_policy().max
    if event == "case_reexplain":
        if not policy.notify_incident_on_reexplain:
            return
        ref = f"incident:{incident_id}:reexplain"
    else:
        if not policy.notify_incident_on_crew_explain:
            return
        ref = f"incident:{incident_id}:crew"
    base = get_settings().app_public_url.rstrip("/")
    action_bit = f"\nДействие: {action}" if action else ""
    body = (
        f"Инцидент #{incident_id} — новое объяснение агента.\n"
        f"{text[:1500]}{action_bit}\n"
        f"Открыть: {base}/incidents/{incident_id}"
    )
    broadcast_max(body, ref)


def list_subscribers() -> list[dict]:
    db = get_db()
    with db.session() as conn:
        rows = conn.execute(
            """
            SELECT id, max_user_id, chat_id, label, linked_at
            FROM max_subscribers
            WHERE revoked_at IS NULL
            ORDER BY linked_at DESC
            """
        ).fetchall()
    return [dict(r) for r in rows]


def revoke_subscriber(subscriber_id: int) -> bool:
    db = get_db()
    now = utc_now_iso()
    with db.session() as conn:
        cur = conn.execute(
            """
            UPDATE max_subscribers SET revoked_at = ?
            WHERE id = ? AND revoked_at IS NULL
            """,
            (now, subscriber_id),
        )
    return cur.rowcount > 0
