from __future__ import annotations

import json
import sqlite3
from typing import Any, Literal

CaseType = Literal["anomaly", "incident"]


def _parse_meta(raw: str | None) -> dict[str, Any] | None:
    if not raw:
        return None
    try:
        val = json.loads(raw)
        return val if isinstance(val, dict) else None
    except json.JSONDecodeError:
        return None


def _explanation_rows(conn: sqlite3.Connection, case_type: CaseType, case_id: int) -> list[dict[str, Any]]:
    if case_type == "anomaly":
        rows = conn.execute(
            """
            SELECT id, text, action, created_at FROM explanations
            WHERE anomaly_id = ? ORDER BY created_at ASC, id ASC
            """,
            (case_id,),
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT id, text, action, created_at FROM explanations
            WHERE incident_id = ? ORDER BY created_at ASC, id ASC
            """,
            (case_id,),
        ).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        out.append(
            {
                "id": f"ex-{r['id']}",
                "role": "assistant",
                "body": r["text"],
                "created_at": r["created_at"],
                "meta": {"action": r["action"], "source": "explanation"},
                "_sort_key": (r["created_at"], 1, int(r["id"])),
            }
        )
    return out


def _case_message_rows(conn: sqlite3.Connection, case_type: CaseType, case_id: int) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT id, role, body, meta_json, created_at FROM case_messages
        WHERE case_type = ? AND case_id = ?
        ORDER BY created_at ASC, id ASC
        """,
        (case_type, case_id),
    ).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        out.append(
            {
                "id": f"cm-{r['id']}",
                "role": r["role"],
                "body": r["body"],
                "created_at": r["created_at"],
                "meta": _parse_meta(r["meta_json"]),
                "_sort_key": (r["created_at"], 2, int(r["id"])),
            }
        )
    return out


def _action_rows(conn: sqlite3.Connection, incident_id: int) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT id, kind, request_json, response_code, created_at FROM actions
        WHERE ref_id = ? ORDER BY created_at ASC, id ASC
        """,
        (incident_id,),
    ).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        kind = r["kind"] or "action"
        code = r["response_code"]
        body = f"Действие WB: {kind}" + (f" (HTTP {code})" if code is not None else "")
        out.append(
            {
                "id": f"act-{r['id']}",
                "role": "system",
                "body": body,
                "created_at": r["created_at"],
                "meta": {"kind": kind, "source": "wb_action", "response_code": code},
                "_sort_key": (r["created_at"], 4, int(r["id"])),
            }
        )
    return out


def build_timeline(conn: sqlite3.Connection, case_type: CaseType, case_id: int) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    items.extend(_explanation_rows(conn, case_type, case_id))
    items.extend(_case_message_rows(conn, case_type, case_id))
    if case_type == "incident":
        items.extend(_action_rows(conn, case_id))
    items.sort(key=lambda x: x["_sort_key"])
    for it in items:
        it.pop("_sort_key", None)
    return items


def reexplain_pending(
    conn: sqlite3.Connection,
    case_type: CaseType,
    case_id: int,
    status: str | None,
) -> bool:
    if status == "open":
        ex = conn.execute(
            """
            SELECT 1 FROM explanations WHERE anomaly_id = ? LIMIT 1
            """ if case_type == "anomaly" else """
            SELECT 1 FROM explanations WHERE incident_id = ? LIMIT 1
            """,
            (case_id,),
        ).fetchone()
        if not ex:
            return True
    last_user = conn.execute(
        """
        SELECT created_at, meta_json FROM case_messages
        WHERE case_type = ? AND case_id = ? AND role = 'user'
        ORDER BY id DESC LIMIT 1
        """,
        (case_type, case_id),
    ).fetchone()
    if not last_user:
        return False
    meta = _parse_meta(last_user["meta_json"])
    if meta and meta.get("reexplain_requested"):
        last_ex = conn.execute(
            """
            SELECT created_at FROM explanations WHERE anomaly_id = ?
            ORDER BY id DESC LIMIT 1
            """ if case_type == "anomaly" else """
            SELECT created_at FROM explanations WHERE incident_id = ?
            ORDER BY id DESC LIMIT 1
            """,
            (case_id,),
        ).fetchone()
        if not last_ex:
            return True
        return str(last_user["created_at"]) > str(last_ex["created_at"])
    return False
