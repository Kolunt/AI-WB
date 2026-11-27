from __future__ import annotations

import json
from typing import Any

from ai_wb.store.db import get_db


def get_incident(incident_id: int) -> dict[str, Any] | None:
    db = get_db()
    with db.session() as conn:
        row = conn.execute("SELECT * FROM incidents WHERE id = ?", (incident_id,)).fetchone()
        if not row:
            return None
        return dict(row)


def list_open_incidents() -> list[dict[str, Any]]:
    db = get_db()
    with db.session() as conn:
        rows = conn.execute("SELECT * FROM incidents WHERE status = 'open' ORDER BY id DESC").fetchall()
        return [dict(r) for r in rows]


def get_campaign_stats(advert_id: int, days: int = 7) -> list[dict[str, Any]]:
    db = get_db()
    with db.session() as conn:
        rows = conn.execute(
            """
            SELECT day, SUM(spend_rub) spend, SUM(orders) orders, SUM(clicks) clicks,
                   SUM(order_sum_rub) order_sum
            FROM stat_days WHERE advert_id = ? GROUP BY day ORDER BY day DESC LIMIT ?
            """,
            (advert_id, days),
        ).fetchall()
        return [dict(r) for r in rows]


def get_anomaly(anomaly_id: int) -> dict[str, Any] | None:
    db = get_db()
    with db.session() as conn:
        row = conn.execute("SELECT * FROM anomalies WHERE id = ?", (anomaly_id,)).fetchone()
        if not row:
            return None
        out = dict(row)
        ex = conn.execute(
            """
            SELECT text, action, payload_json FROM explanations
            WHERE anomaly_id = ? ORDER BY id DESC LIMIT 1
            """,
            (anomaly_id,),
        ).fetchone()
        if ex:
            out["explanation_text"] = ex["text"]
            out["explanation_action"] = ex["action"]
        return out


def list_anomalies_open() -> list[dict[str, Any]]:
    db = get_db()
    with db.session() as conn:
        rows = conn.execute("SELECT * FROM anomalies WHERE status = 'open' ORDER BY id DESC").fetchall()
        return [dict(r) for r in rows]


def list_drafts_proposed() -> list[dict[str, Any]]:
    db = get_db()
    with db.session() as conn:
        rows = conn.execute(
            "SELECT * FROM campaign_drafts WHERE status = 'proposed' ORDER BY id DESC"
        ).fetchall()
        return [dict(r) for r in rows]
