from __future__ import annotations

import json
import logging
from datetime import date, timedelta
from typing import Any

from ai_wb.config import get_policy
from ai_wb.crews.launch_crew import run_launch_crew
from ai_wb.llm.circuit import is_paused
from ai_wb.crews.persist import save_draft
from ai_wb.settings import get_settings
from ai_wb.store.db import get_db
from ai_wb.wb.client import get_wb_client

logger = logging.getLogger(__name__)


def _has_week_stats() -> bool:
    db = get_db()
    with db.session() as conn:
        row = conn.execute("SELECT MIN(day) as m FROM stat_days").fetchone()
        if not row or not row["m"]:
            return False
        min_day = date.fromisoformat(row["m"])
        return min_day <= date.today() - timedelta(days=7)


def _launch_candidates() -> list[dict[str, Any]]:
    policy = get_policy()
    db = get_db()
    with db.session() as conn:
        stocks = conn.execute(
            """
            SELECT nm_id, qty FROM stock_snapshots s
            INNER JOIN (SELECT nm_id, MAX(captured_at) m FROM stock_snapshots GROUP BY nm_id) x
            ON s.nm_id = x.nm_id AND s.captured_at = x.m
            WHERE s.qty >= ?
            """,
            (policy.min_stock,),
        ).fetchall()
        active_nms: set[int] = set()
        camps = conn.execute("SELECT nms_json FROM campaigns WHERE status = 9").fetchall()
        for c in camps:
            try:
                nms = json.loads(c["nms_json"] or "[]")
                for n in nms:
                    if isinstance(n, int):
                        active_nms.add(n)
                    elif isinstance(n, dict) and n.get("nm"):
                        active_nms.add(int(n["nm"]))
            except json.JSONDecodeError:
                pass
        out = []
        for s in stocks:
            nm = s["nm_id"]
            if nm in active_nms:
                continue
            sku = conn.execute("SELECT cost_rub FROM sku WHERE nm_id = ?", (nm,)).fetchone()
            if not sku:
                continue
            out.append({"nm_id": nm, "qty": s["qty"], "cost_rub": sku["cost_rub"]})
        return out[:20]


def _prepare_market_bids(candidates: list[dict[str, Any]]) -> dict[str, Any]:
    client = get_wb_client()
    nm_ids = [c["nm_id"] for c in candidates]
    if not nm_ids:
        return {}
    min_bids = client.get_bids_min({"nms": nm_ids[:50]})
    rec = client.get_bids_recommendations({"nmIds": ",".join(str(n) for n in nm_ids[:50])})
    return {"min_bids": min_bids, "recommendations": rec}


def handle_daily_launch(_payload: dict[str, Any]) -> None:
    if is_paused():
        logger.info("launch skipped: OpenRouter circuit paused")
        return
    if not _has_week_stats():
        logger.info("launch skipped: need 7 days stat_days")
        return
    candidates = _launch_candidates()
    if not candidates:
        return
    market = _prepare_market_bids(candidates)
    draft = run_launch_crew(candidates, market)
    if not draft:
        return
    body = {
        "name": draft.name,
        "nms": draft.nms,
        "bidType": draft.bid_type,
        "paymentType": draft.payment_type,
        "placementTypes": draft.placement_types,
        "bid": draft.bid,
        "daily_limit_rub": draft.daily_limit_rub,
        "rationale": draft.rationale,
    }
    save_draft(draft.name, body)


def handle_user_launch(payload: dict[str, Any]) -> None:
    handle_daily_launch(payload)
