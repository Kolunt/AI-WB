from __future__ import annotations

import json
import logging

from ai_wb.config import get_policy
from ai_wb.memory.qdrant_store import upsert_point
from ai_wb.settings import get_settings
from ai_wb.store.db import get_db, utc_now_iso

logger = logging.getLogger(__name__)


def _build_text(source_type: str, source_id: int, conn) -> tuple[str, int | None, list[int]]:
    if source_type == "incident":
        row = conn.execute("SELECT * FROM incidents WHERE id = ?", (source_id,)).fetchone()
        if not row:
            return "", None, []
        ex = conn.execute(
            "SELECT text FROM explanations WHERE incident_id = ? ORDER BY id DESC LIMIT 1",
            (source_id,),
        ).fetchone()
        text = f"incident {row['rule']} advert {row['advert_id']} {row['payload_json']}"
        if ex:
            text += " " + ex["text"]
        return text, row["advert_id"], []
    if source_type == "anomaly":
        row = conn.execute("SELECT * FROM anomalies WHERE id = ?", (source_id,)).fetchone()
        if not row:
            return "", None, []
        ex = conn.execute(
            "SELECT text FROM explanations WHERE anomaly_id = ? ORDER BY id DESC LIMIT 1",
            (source_id,),
        ).fetchone()
        text = (
            f"anomaly rule={row['rule']} period={row['period']} metric={row['metric']} "
            f"advert {row['advert_id']} {row['payload_json']}"
        )
        if ex:
            text += " agent: " + ex["text"]
        return text, row["advert_id"], []
    if source_type == "labeled_case":
        rev = conn.execute("SELECT * FROM case_reviews WHERE id = ?", (source_id,)).fetchone()
        if not rev:
            return "", None, []
        anom = conn.execute(
            "SELECT * FROM anomalies WHERE id = ?", (rev["anomaly_id"],)
        ).fetchone()
        if not anom:
            return "", None, []
        ex = conn.execute(
            "SELECT text FROM explanations WHERE anomaly_id = ? ORDER BY id DESC LIMIT 1",
            (rev["anomaly_id"],),
        ).fetchone()
        parts = [
            f"labeled_case verdict={rev['verdict']}",
            f"user_comment={rev['user_comment']}",
            f"rule={anom['rule']} period={anom['period']} metric={anom['metric']}",
            f"advert {anom['advert_id']} {anom['payload_json']}",
        ]
        if ex:
            parts.append("agent: " + ex["text"])
        return " ".join(parts), anom["advert_id"], []
    if source_type == "draft":
        row = conn.execute("SELECT * FROM campaign_drafts WHERE id = ?", (source_id,)).fetchone()
        if not row:
            return "", None, []
        body = json.loads(row["body_json"] or "{}")
        nms = body.get("nms") or []
        return f"draft {row['name']} {row['status']} {row['body_json']}", None, nms
    return "", None, []


def index_memory_batch(limit: int = 50) -> int:
    policy = get_policy()
    if not policy.memory.enabled:
        return 0
    db = get_db()
    done = 0
    with db.session() as conn:
        rows = conn.execute(
            """
            SELECT id, source_type, source_id FROM memory_index_queue
            WHERE status = 'pending' ORDER BY id LIMIT ?
            """,
            (limit,),
        ).fetchall()
        for row in rows:
            qid, stype, sid = row["id"], row["source_type"], row["source_id"]
            try:
                text, advert_id, nms = _build_text(stype, sid, conn)
                if not text.strip():
                    conn.execute(
                        "UPDATE memory_index_queue SET status='done', updated_at=? WHERE id=?",
                        (utc_now_iso(), qid),
                    )
                    continue
                upsert_point(stype, sid, text, advert_id=advert_id, nm_ids=nms)
                conn.execute(
                    "UPDATE memory_index_queue SET status='done', last_error=NULL, updated_at=? WHERE id=?",
                    (utc_now_iso(), qid),
                )
                done += 1
            except Exception as e:
                conn.execute(
                    "UPDATE memory_index_queue SET status='failed', last_error=?, updated_at=? WHERE id=?",
                    (str(e)[:500], utc_now_iso(), qid),
                )
                logger.warning("index failed %s/%s: %s", stype, sid, e)
    return done
