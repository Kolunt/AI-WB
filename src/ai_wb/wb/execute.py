from __future__ import annotations

import json
from typing import Any

from ai_wb.config import Policy, get_policy
from ai_wb.settings import get_settings
from ai_wb.store.db import get_db, utc_now_iso
from ai_wb.wb.client import get_wb_client


class WriteBlockedError(Exception):
    pass


def _policy() -> Policy:
    return get_policy()


def _log_action(kind: str, ref_id: int | None, req: Any, resp) -> None:
    db = get_db()
    with db.session() as conn:
        conn.execute(
            """
            INSERT INTO actions(kind, ref_id, request_json, response_code, response_body, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                kind,
                ref_id,
                json.dumps(req, ensure_ascii=False) if req is not None else None,
                resp.status_code,
                resp.text[:4000],
                utc_now_iso(),
            ),
        )


def execute_pause(advert_id: int, incident_id: int | None = None) -> dict[str, Any]:
    p = _policy()
    if not p.wb_write.pause:
        raise WriteBlockedError("wb_write.pause is disabled in policy.yaml")
    client = get_wb_client()
    resp = client.pause_campaign(advert_id)
    _log_action("pause", incident_id or advert_id, {"advert_id": advert_id}, resp)
    return {"ok": resp.status_code < 300, "status_code": resp.status_code, "body": resp.text[:500]}


def execute_daily_limit(advert_id: int, limit_rub: float, incident_id: int | None = None) -> dict[str, Any]:
    p = _policy()
    if not p.wb_write.daily_limit:
        raise WriteBlockedError("wb_write.daily_limit is disabled in policy.yaml")
    body = {"advertId": advert_id, "dailyLimit": int(limit_rub), "enabled": True}
    client = get_wb_client()
    resp = client.set_daily_limits(body)
    _log_action("daily_limit", incident_id or advert_id, body, resp)
    return {"ok": resp.status_code < 300, "status_code": resp.status_code, "body": resp.text[:500]}


def execute_create_draft(draft_id: int) -> dict[str, Any]:
    p = _policy()
    if not p.wb_write.create_campaign:
        raise WriteBlockedError("wb_write.create_campaign is disabled in policy.yaml")
    db = get_db()
    with db.session() as conn:
        row = conn.execute("SELECT * FROM campaign_drafts WHERE id = ?", (draft_id,)).fetchone()
        if not row:
            return {"ok": False, "error": "draft not found"}
        if row["wb_advert_id"]:
            return {"ok": True, "advert_id": row["wb_advert_id"], "idempotent": True}
        body = json.loads(row["body_json"])
    client = get_wb_client()
    resp = client.create_campaign(body)
    advert_id = None
    if resp.status_code == 200:
        try:
            advert_id = int(resp.json()) if resp.text.strip().isdigit() else resp.json()
        except (ValueError, json.JSONDecodeError):
            advert_id = None
    _log_action("create_campaign", draft_id, body, resp)
    if advert_id:
        with db.session() as conn:
            conn.execute(
                "UPDATE campaign_drafts SET wb_advert_id = ?, status = ?, updated_at = ? WHERE id = ?",
                (advert_id, "created", utc_now_iso(), draft_id),
            )
    return {"ok": resp.status_code < 300, "status_code": resp.status_code, "advert_id": advert_id}
