from __future__ import annotations

import json
import sqlite3
from typing import Any, Literal

from ai_wb.store.db import utc_now_iso

CaseType = Literal["anomaly", "incident"]
MessageRole = Literal["user", "assistant", "system"]

OPERATOR_NOTES_MAX = 4000


def insert_case_message(
    conn: sqlite3.Connection,
    case_type: CaseType,
    case_id: int,
    role: MessageRole,
    body: str,
    meta: dict[str, Any] | None = None,
) -> int:
    text = (body or "").strip()
    if not text:
        raise ValueError("message body required")
    cur = conn.execute(
        """
        INSERT INTO case_messages(case_type, case_id, role, body, meta_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            case_type,
            case_id,
            role,
            text,
            json.dumps(meta, ensure_ascii=False) if meta else None,
            utc_now_iso(),
        ),
    )
    return int(cur.lastrowid)


def gather_operator_notes(conn: sqlite3.Connection, case_type: CaseType, case_id: int) -> str:
    rows = conn.execute(
        """
        SELECT body FROM case_messages
        WHERE case_type = ? AND case_id = ? AND role = 'user'
        ORDER BY id ASC
        """,
        (case_type, case_id),
    ).fetchall()
    if not rows:
        return "нет"
    combined = "\n".join(str(r["body"]) for r in rows).strip()
    if not combined:
        return "нет"
    if len(combined) > OPERATOR_NOTES_MAX:
        return combined[-OPERATOR_NOTES_MAX:]
    return combined


def append_review_comment_if_needed(
    conn: sqlite3.Connection,
    anomaly_id: int,
    comment: str,
    verdict: str,
) -> None:
    text = comment.strip()
    if not text:
        return
    last = conn.execute(
        """
        SELECT body FROM case_messages
        WHERE case_type = 'anomaly' AND case_id = ? AND role = 'user'
        ORDER BY id DESC LIMIT 1
        """,
        (anomaly_id,),
    ).fetchone()
    if last and str(last["body"]).strip() == text:
        return
    insert_case_message(
        conn,
        "anomaly",
        anomaly_id,
        "user",
        text,
        {"verdict": verdict, "source": "review"},
    )
