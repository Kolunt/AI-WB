from __future__ import annotations

import json
from typing import Any

from ai_wb.store.db import get_db, utc_now_iso


def log_crew_run(
    event: str,
    crew_name: str,
    inputs: dict[str, Any],
    output: Any,
    ok: bool,
    duration_ms: int | None,
) -> None:
    db = get_db()
    with db.session() as conn:
        conn.execute(
            """
            INSERT INTO crew_runs(event, crew_name, inputs_json, output_json, ok, duration_ms, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event,
                crew_name,
                json.dumps(inputs, ensure_ascii=False),
                json.dumps(output, ensure_ascii=False) if output is not None else None,
                1 if ok else 0,
                duration_ms,
                utc_now_iso(),
            ),
        )
        db.set_meta(conn, "last_crew_run_at", utc_now_iso())


def enqueue_memory_index(source_type: str, source_id: int) -> None:
    db = get_db()
    now = utc_now_iso()
    with db.session() as conn:
        conn.execute(
            """
            INSERT INTO memory_index_queue(source_type, source_id, status, updated_at)
            VALUES (?, ?, 'pending', ?)
            ON CONFLICT(source_type, source_id) DO UPDATE SET
              status = 'pending', last_error = NULL, updated_at = excluded.updated_at
            """,
            (source_type, source_id, now),
        )


def save_explanation(
    incident_id: int | None,
    anomaly_id: int | None,
    text: str,
    action: str,
    payload: dict[str, Any] | None = None,
) -> int:
    db = get_db()
    now = utc_now_iso()
    with db.session() as conn:
        cur = conn.execute(
            """
            INSERT INTO explanations(incident_id, anomaly_id, text, action, payload_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                incident_id,
                anomaly_id,
                text,
                action,
                json.dumps(payload or {}, ensure_ascii=False),
                now,
            ),
        )
        exp_id = cur.lastrowid
        if incident_id:
            conn.execute(
                "UPDATE incidents SET status = 'explained', updated_at = ? WHERE id = ?",
                (now, incident_id),
            )
    if incident_id:
        enqueue_memory_index("incident", incident_id)
    return exp_id


def save_draft(name: str, body: dict[str, Any]) -> int:
    db = get_db()
    now = utc_now_iso()
    with db.session() as conn:
        cur = conn.execute(
            """
            INSERT INTO campaign_drafts(name, body_json, status, created_at, updated_at)
            VALUES (?, ?, 'proposed', ?, ?)
            """,
            (name, json.dumps(body, ensure_ascii=False), now, now),
        )
        draft_id = cur.lastrowid
    enqueue_memory_index("draft", draft_id)
    return draft_id
