from __future__ import annotations

import json
import logging
import smtplib
from datetime import datetime, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from ai_wb.config import get_policy
from ai_wb.settings import get_settings
from ai_wb.store.db import get_db, utc_now_iso
from ai_wb.tools.read_tools import get_incident, list_anomalies_open, list_drafts_proposed

logger = logging.getLogger(__name__)


def _can_send_incident(conn, incident_id: int) -> bool:
    policy = get_policy()
    key = f"incident:{incident_id}"
    row = conn.execute(
        "SELECT sent_at FROM email_log WHERE kind = 'incident' AND ref_key = ?",
        (key,),
    ).fetchone()
    if not row:
        return True
    try:
        sent = datetime.fromisoformat(row["sent_at"].replace("Z", "+00:00"))
        if sent.tzinfo is None:
            sent = sent.replace(tzinfo=timezone.utc)
        hours = (datetime.now(timezone.utc) - sent).total_seconds() / 3600
        return hours >= policy.email.incident_cooldown_hours
    except ValueError:
        return True


def _send_mail(subject: str, text: str, html: str) -> bool:
    s = get_settings()
    if not s.smtp_host or not s.smtp_to:
        logger.info("email skipped (no SMTP): %s", subject)
        return False
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = s.smtp_from or s.smtp_user
    msg["To"] = s.smtp_to
    msg.attach(MIMEText(text, "plain", "utf-8"))
    msg.attach(MIMEText(html, "html", "utf-8"))
    try:
        with smtplib.SMTP(s.smtp_host, s.smtp_port) as server:
            server.starttls()
            if s.smtp_user:
                server.login(s.smtp_user, s.smtp_password)
            server.sendmail(msg["From"], [s.smtp_to], msg.as_string())
        return True
    except Exception as e:
        logger.exception("send mail failed: %s", e)
        return False


def send_incident_email(incident_id: int, explanation: str | None) -> None:
    inc = get_incident(incident_id)
    if not inc:
        return
    db = get_db()
    with db.session() as conn:
        if not _can_send_incident(conn, incident_id):
            return
    payload = json.loads(inc["payload_json"])
    settings = get_settings()
    url = f"{settings.app_public_url}/incidents/{incident_id}"
    subject = f"[AI-WB] Слив бюджета — кампания {inc['advert_id']}"
    text = (
        f"Кампания {inc['advert_id']}\n"
        f"Доля расхода: {payload.get('share_of_cabinet', 0):.0%}\n"
        f"Остаток ~{payload.get('hours_to_empty', 0):.1f} ч\n"
        f"{explanation or ''}\n"
        f"Карточка: {url}\n"
    )
    html = f"<p>{text.replace(chr(10), '<br>')}</p>"
    if _send_mail(subject, text, html):
        with db.session() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO email_log(kind, ref_key, sent_at) VALUES ('incident', ?, ?)",
                (f"incident:{incident_id}", utc_now_iso()),
            )


def send_morning_digest() -> None:
    settings = get_settings()
    day = datetime.now().strftime("%Y-%m-%d")
    db = get_db()
    with db.session() as conn:
        exists = conn.execute(
            "SELECT 1 FROM email_log WHERE kind = 'digest' AND ref_key = ?",
            (day,),
        ).fetchone()
        if exists:
            return
    anomalies = list_anomalies_open()
    drafts = list_drafts_proposed()
    if not anomalies and not drafts:
        return
    subject = f"[AI-WB] Утренняя сводка {day}"
    lines = [f"Аномалий: {len(anomalies)}", f"Черновиков кампаний: {len(drafts)}", settings.app_public_url]
    text = "\n".join(lines)
    if _send_mail(subject, text, f"<pre>{text}</pre>"):
        with db.session() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO email_log(kind, ref_key, sent_at) VALUES ('digest', ?, ?)",
                (day, utc_now_iso()),
            )
