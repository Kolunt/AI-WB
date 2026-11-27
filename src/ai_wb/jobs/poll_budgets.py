from __future__ import annotations

import json
import logging
import math
from datetime import datetime, timezone

from ai_wb.detect.burn import run_burn_detection
from ai_wb.jobs.job_meta import job_begin, job_end, job_phase, job_progress
from ai_wb.jobs.snapshot_retention import prune_old_snapshots
from ai_wb.store.db import get_db, utc_now_iso
from ai_wb.wb.budget_parse import parse_daily_limit_advert_id, parse_daily_limit_rub
from ai_wb.wb.client import get_wb_client

logger = logging.getLogger(__name__)

ACTIVE_STATUSES = {9, 11}
TRACKED_STATUSES = ACTIVE_STATUSES | {4}
JOB = "poll_budgets"
LIST_REFRESH_SEC = 1800


def _parse_balance(item: dict) -> tuple[int, float]:
    aid = int(item.get("advertId") or item.get("id") or item.get("advert_id") or 0)
    total = item.get("total") or item.get("balance") or item.get("sum") or 0
    if isinstance(total, dict):
        total = total.get("total") or total.get("amount") or 0
    return aid, float(total)


def _list_stale(conn) -> bool:
    db = get_db()
    row = conn.execute("SELECT COUNT(*) AS c FROM campaigns").fetchone()
    if int(row["c"] or 0) == 0:
        return True
    last = db.get_meta(conn, "campaigns_list_sync_at")
    if not last:
        return True
    try:
        t = datetime.fromisoformat(last.replace("Z", "+00:00"))
        if t.tzinfo is None:
            t = t.replace(tzinfo=timezone.utc)
        age = (datetime.now(timezone.utc) - t).total_seconds()
        return age > LIST_REFRESH_SEC
    except ValueError:
        return True


def _ids_from_db(conn) -> list[int]:
    rows = conn.execute(
        "SELECT advert_id FROM campaigns WHERE status IN (4, 9, 11) ORDER BY advert_id"
    ).fetchall()
    return [int(r["advert_id"]) for r in rows]


def _sync_campaign_list(client, now: str) -> list[int]:
    db = get_db()
    ids: list[int] = []
    adverts = client.list_adverts()
    with db.session() as conn:
        for a in adverts:
            aid = int(a.get("advertId") or a.get("id") or 0)
            if not aid:
                continue
            status = int(a.get("status") or 0)
            if status not in TRACKED_STATUSES:
                continue
            ids.append(aid)
            conn.execute(
                """
                INSERT INTO campaigns(advert_id, name, status, bid_type, payment_type, nms_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(advert_id) DO UPDATE SET
                  name=excluded.name, status=excluded.status, updated_at=excluded.updated_at
                """,
                (
                    aid,
                    a.get("name") or "",
                    status,
                    a.get("bid_type") or a.get("bidType"),
                    a.get("payment_type") or a.get("paymentType"),
                    json.dumps(a.get("nms") or a.get("nm_settings") or []),
                    now,
                ),
            )
        db.set_meta(conn, "campaigns_list_sync_at", now)
    return ids


def _campaign_status_map(conn, ids: list[int]) -> dict[int, int | None]:
    if not ids:
        return {}
    placeholders = ",".join("?" * len(ids))
    rows = conn.execute(
        f"SELECT advert_id, status FROM campaigns WHERE advert_id IN ({placeholders})",
        ids,
    ).fetchall()
    return {int(r["advert_id"]): r["status"] for r in rows}


def _store_budget_snapshots(client, ids: list[int], now: str) -> int:
    db = get_db()
    written = 0
    chunks_total = max(1, math.ceil(len(ids) / 50)) if ids else 0
    with db.session() as conn:
        job_phase(conn, JOB, "budgets")
        if ids:
            job_progress(conn, JOB, 0, chunks_total)
        status_map = _campaign_status_map(conn, ids)
    for chunk_index, chunk_start in enumerate(range(0, len(ids), 50), start=1):
        chunk = ids[chunk_start : chunk_start + 50]
        budgets = client.get_budgets(chunk)
        limits = client.get_daily_limits(chunk)
        logger.info("get_budgets chunk %s: %s items", chunk_index, len(budgets))
        with db.session() as conn:
            job_progress(conn, JOB, chunk_index, chunks_total)
            for b in budgets:
                if not b:
                    continue
                aid, bal = _parse_balance(b)
                if aid:
                    conn.execute(
                        """
                        INSERT INTO budget_snapshots(
                            advert_id, balance_rub, captured_at, campaign_status
                        ) VALUES (?, ?, ?, ?)
                        """,
                        (aid, bal, now, status_map.get(aid)),
                    )
                    written += 1
            for lim in limits:
                if not lim:
                    continue
                aid = parse_daily_limit_advert_id(lim)
                if not aid:
                    continue
                conn.execute(
                    """
                    INSERT INTO daily_limit_snapshots(advert_id, daily_limit_rub, captured_at)
                    VALUES (?, ?, ?)
                    """,
                    (aid, parse_daily_limit_rub(lim), now),
                )
            prune_old_snapshots(conn)
    return written


def poll_budgets() -> None:
    client = get_wb_client()
    db = get_db()
    now = utc_now_iso()
    ids: list[int] = []
    try:
        with db.session() as conn:
            job_begin(conn, JOB, phase="list")
            refresh = _list_stale(conn)
        if refresh:
            logger.info("poll_budgets: syncing full campaign list from WB")
            ids = _sync_campaign_list(client, now)
        else:
            with db.session() as conn:
                ids = _ids_from_db(conn)
            logger.info("poll_budgets: using %s campaign ids from DB (skip list)", len(ids))
        written = _store_budget_snapshots(client, ids, now)
        with db.session() as conn:
            db.set_meta(conn, "last_budget_poll_at", now)
            job_phase(conn, JOB, "detect")
        run_burn_detection()
        with db.session() as conn:
            job_end(conn, JOB, ok=True)
        logger.info("poll_budgets done, campaigns=%s, snapshots_written=%s", len(ids), written)
    except Exception as e:
        logger.exception("poll_budgets failed: %s", e)
        with db.session() as conn:
            job_end(conn, JOB, ok=False, error=str(e))
        raise


def poll_budgets_from_db() -> None:
    """Manual / recovery: budgets only from campaigns already in SQLite."""
    client = get_wb_client()
    db = get_db()
    now = utc_now_iso()
    with db.session() as conn:
        job_begin(conn, JOB, phase="budgets")
        ids = _ids_from_db(conn)
    written = _store_budget_snapshots(client, ids, now)
    with db.session() as conn:
        db.set_meta(conn, "last_budget_poll_at", now)
        job_end(conn, JOB, ok=True)
    logger.info("poll_budgets_from_db done, snapshots_written=%s", written)
