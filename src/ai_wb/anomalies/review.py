from __future__ import annotations

import json
from typing import Any, Literal

from ai_wb.cases.messages import append_review_comment_if_needed
from ai_wb.crews.persist import enqueue_memory_index
from ai_wb.store.db import get_db, utc_now_iso

Verdict = Literal["confirmed", "rejected"]
MAX_COMMENT_LEN = 2000


def submit_anomaly_review(anomaly_id: int, verdict: Verdict, comment: str) -> dict[str, Any]:
    text = (comment or "").strip()
    if not text:
        raise ValueError("comment required")
    if len(text) > MAX_COMMENT_LEN:
        raise ValueError("comment too long")

    db = get_db()
    now = utc_now_iso()
    with db.session() as conn:
        row = conn.execute("SELECT * FROM anomalies WHERE id = ?", (anomaly_id,)).fetchone()
        if not row:
            raise LookupError("anomaly not found")
        existing = conn.execute(
            "SELECT id FROM case_reviews WHERE anomaly_id = ?", (anomaly_id,)
        ).fetchone()
        if existing:
            raise ValueError("already reviewed")
        if row["status"] != "explained":
            raise ValueError("anomaly not ready for review")

        ex = conn.execute(
            """
            SELECT id, text, action, payload_json FROM explanations
            WHERE anomaly_id = ? ORDER BY id DESC LIMIT 1
            """,
            (anomaly_id,),
        ).fetchone()

        append_review_comment_if_needed(conn, anomaly_id, text, verdict)
        cur = conn.execute(
            """
            INSERT INTO case_reviews(anomaly_id, verdict, user_comment, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (anomaly_id, verdict, text, now),
        )
        review_id = int(cur.lastrowid)

        incident_id: int | None = None
        explanation_text: str = ""
        new_status = "confirmed" if verdict == "confirmed" else "rejected"
        if ex:
            explanation_text = str(ex["text"] or "")
        if verdict == "confirmed":
            payload = {}
            try:
                payload = json.loads(row["payload_json"] or "{}")
            except json.JSONDecodeError:
                payload = {}
            rule = row["rule"] or "burn"
            legacy_id = payload.get("legacy_incident_id")
            if legacy_id is not None:
                incident_id = int(legacy_id)
                conn.execute(
                    "UPDATE incidents SET status = 'explained', updated_at = ? WHERE id = ?",
                    (now, incident_id),
                )
            else:
                inc = conn.execute(
                    """
                    INSERT INTO incidents(rule, advert_id, payload_json, status, created_at, updated_at)
                    VALUES (?, ?, ?, 'explained', ?, ?)
                    """,
                    (
                        rule if rule != "period" else row["metric"] or rule,
                        row["advert_id"],
                        json.dumps(payload, ensure_ascii=False),
                        now,
                        now,
                    ),
                )
                incident_id = int(inc.lastrowid)
            if ex:
                conn.execute(
                    "UPDATE explanations SET incident_id = ? WHERE id = ?",
                    (incident_id, ex["id"]),
                )
            conn.execute(
                """
                UPDATE anomalies SET status = ?, incident_id = ?, updated_at = ? WHERE id = ?
                """,
                (new_status, incident_id, now, anomaly_id),
            )
        else:
            conn.execute(
                "UPDATE anomalies SET status = ?, updated_at = ? WHERE id = ?",
                (new_status, now, anomaly_id),
            )

    enqueue_memory_index("labeled_case", review_id)
    if verdict == "confirmed" and incident_id is not None:
        from ai_wb.max.notify import notify_incident_on_confirm

        notify_incident_on_confirm(incident_id, anomaly_id, explanation_text)
    return {
        "anomaly_id": anomaly_id,
        "verdict": verdict,
        "review_id": review_id,
        "incident_id": incident_id,
        "status": new_status,
    }
