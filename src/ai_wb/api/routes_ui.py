from __future__ import annotations

import json
from datetime import date, timedelta
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse

from ai_wb.api.data_snapshot import wb_status_label
from ai_wb.detect.metrics import campaign_dashboard_metrics, campaign_stat_rollups
from ai_wb.jobs.backfill_stats import build_backfill_snapshot, start_backfill_stats_async
from ai_wb.store.db import get_db

router = APIRouter()


@router.get("/api/incidents")
def api_incidents() -> JSONResponse:
    db = get_db()
    with db.session() as conn:
        rows = conn.execute(
            """
            SELECT i.*, c.name AS campaign_name
            FROM incidents i
            LEFT JOIN campaigns c ON c.advert_id = i.advert_id
            WHERE i.status IN ('open', 'explained')
              AND (
                EXISTS (
                  SELECT 1 FROM anomalies a
                  WHERE a.incident_id = i.id AND a.status = 'confirmed'
                )
                OR NOT EXISTS (
                  SELECT 1 FROM anomalies a WHERE a.incident_id = i.id
                )
              )
            ORDER BY i.id DESC LIMIT 50
            """
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            ex = conn.execute(
                "SELECT text, action FROM explanations WHERE incident_id = ? ORDER BY id DESC LIMIT 1",
                (r["id"],),
            ).fetchone()
            d["explanation"] = ex["text"] if ex else None
            d["suggested_action"] = ex["action"] if ex else None
            d["preview"] = _preview_text(d["explanation"])
            try:
                d["payload"] = json.loads(d.pop("payload_json") or "{}")
            except json.JSONDecodeError:
                d["payload"] = {}
            out.append(d)
    return JSONResponse(out)


def _preview_text(text: str | None, n: int = 120) -> str | None:
    if not text:
        return None
    t = text.strip()
    if len(t) <= n:
        return t
    return t[: n - 1] + "…"


def _last_crew_review_error(conn, anomaly_id: int) -> str | None:
    row = conn.execute(
        """
        SELECT ok, output_json FROM crew_runs
        WHERE crew_name IN ('review_anomaly', 'review_anomaly_lite')
          AND CAST(json_extract(inputs_json, '$.anomaly_id') AS INTEGER) = ?
        ORDER BY id DESC LIMIT 1
        """,
        (anomaly_id,),
    ).fetchone()
    if not row or row["ok"]:
        return None
    try:
        out = json.loads(row["output_json"] or "{}")
    except json.JSONDecodeError:
        return None
    if isinstance(out, dict) and out.get("error"):
        return str(out["error"])[:500]
    return "разбор не удался (см. crew_runs)"


def _anomaly_to_dict(r, ex, conn) -> dict[str, Any]:
    d = dict(r)
    try:
        d["payload"] = json.loads(d.pop("payload_json") or "{}")
    except json.JSONDecodeError:
        d["payload"] = {}
    d["explanation"] = ex["text"] if ex else None
    d["suggested_action"] = ex["action"] if ex else None
    d["preview"] = _preview_text(d["explanation"])
    if not d["explanation"] and d.get("status") == "open":
        d["review_error"] = _last_crew_review_error(conn, int(d["id"]))
    else:
        d["review_error"] = None
    return d


@router.get("/api/anomalies")
def api_anomalies() -> JSONResponse:
    db = get_db()
    with db.session() as conn:
        rows = conn.execute(
            """
            SELECT a.*, c.name AS campaign_name
            FROM anomalies a
            LEFT JOIN campaigns c ON c.advert_id = a.advert_id
            WHERE a.status IN ('open', 'explained')
            ORDER BY a.id DESC
            """
        ).fetchall()
        out = []
        for r in rows:
            ex = conn.execute(
                """
                SELECT text, action FROM explanations
                WHERE anomaly_id = ? ORDER BY id DESC LIMIT 1
                """,
                (r["id"],),
            ).fetchone()
            out.append(_anomaly_to_dict(r, ex, conn))
    return JSONResponse(out)


@router.post("/api/anomalies/retry-explains")
def api_anomalies_retry_explains(body: dict[str, Any] | None = None) -> JSONResponse:
    from ai_wb.anomalies.bootstrap import enqueue_pending_anomaly_explains

    body = body or {}
    limit = int(body.get("limit", 20))
    limit = max(1, min(limit, 50))
    n = enqueue_pending_anomaly_explains(limit)
    return JSONResponse({"enqueued": n, "limit": limit})


@router.post("/api/anomalies/{anomaly_id}/review")
def api_anomaly_review(anomaly_id: int, body: dict[str, Any]) -> JSONResponse:
    from ai_wb.anomalies.review import submit_anomaly_review

    verdict = body.get("verdict")
    comment = body.get("comment", "")
    if verdict not in ("confirmed", "rejected"):
        raise HTTPException(400, "verdict must be confirmed or rejected")
    try:
        result = submit_anomaly_review(anomaly_id, verdict, str(comment))
    except LookupError:
        raise HTTPException(404, "anomaly not found")
    except ValueError as e:
        msg = str(e)
        if "already reviewed" in msg:
            raise HTTPException(409, msg)
        raise HTTPException(400, msg)
    return JSONResponse({"ok": True, **result})


@router.get("/api/drafts")
def api_drafts() -> JSONResponse:
    db = get_db()
    with db.session() as conn:
        rows = conn.execute(
            """
            SELECT * FROM campaign_drafts
            WHERE status IN ('proposed', 'created')
            ORDER BY id DESC
            """
        ).fetchall()
    return JSONResponse([dict(r) for r in rows])


@router.get("/api/campaigns")
def api_campaigns() -> JSONResponse:
    db = get_db()
    today = date.today().isoformat()
    week_ago = (date.today() - timedelta(days=6)).isoformat()
    with db.session() as conn:
        camp_rows = conn.execute(
            """
            SELECT c.advert_id, c.name, c.status,
              (SELECT SUM(spend_rub) FROM stat_days s
               WHERE s.advert_id = c.advert_id AND s.day >= ?) AS spend_7d,
              (SELECT SUM(spend_rub) FROM stat_days s
               WHERE s.advert_id = c.advert_id AND s.day = ?) AS spend_today,
              (SELECT balance_rub FROM budget_snapshots b
               WHERE b.advert_id = c.advert_id ORDER BY captured_at DESC LIMIT 1) AS last_balance,
              (SELECT captured_at FROM budget_snapshots b
               WHERE b.advert_id = c.advert_id ORDER BY captured_at DESC LIMIT 1) AS last_budget_at
            FROM campaigns c
            ORDER BY c.advert_id
            """,
            (week_ago, today),
        ).fetchall()
        out = []
        for r in camp_rows:
            d = dict(r)
            d["status_label"] = wb_status_label(int(d["status"]) if d["status"] is not None else None)
            aid = int(d["advert_id"])
            d.update(campaign_dashboard_metrics(conn, aid, today))
            d["stats_today"] = campaign_stat_rollups(conn, aid, today, today)
            d["stats_7d"] = campaign_stat_rollups(conn, aid, week_ago, today)
            out.append(d)
    return JSONResponse(out)


@router.get("/api/charts/spend-daily")
def api_chart_spend_daily(days: int = Query(90, ge=1, le=730)) -> JSONResponse:
    since = (date.today() - timedelta(days=days - 1)).isoformat()
    db = get_db()
    with db.session() as conn:
        camp_rows = conn.execute(
            "SELECT advert_id, name FROM campaigns ORDER BY advert_id"
        ).fetchall()
        rows = conn.execute(
            """
            SELECT day, advert_id, SUM(spend_rub) AS spend
            FROM stat_days WHERE day >= ?
            GROUP BY day, advert_id ORDER BY day, advert_id
            """,
            (since,),
        ).fetchall()
    by_day: dict[str, dict] = {}
    for r in rows:
        day = r["day"]
        pt = by_day.setdefault(day, {"day": day, "total": 0.0})
        spend = float(r["spend"] or 0)
        key = str(int(r["advert_id"]))
        pt[key] = pt.get(key, 0.0) + spend
        pt["total"] += spend
    points = [by_day[d] for d in sorted(by_day)]
    campaigns = [
        {"advert_id": int(r["advert_id"]), "name": r["name"] or ""} for r in camp_rows
    ]
    return JSONResponse({"campaigns": campaigns, "points": points})


@router.get("/api/charts/budget-series")
def api_chart_budget(advert_id: int, limit: int = Query(500, ge=1, le=2000)) -> JSONResponse:
    db = get_db()
    with db.session() as conn:
        rows = conn.execute(
            """
            SELECT captured_at, balance_rub FROM budget_snapshots
            WHERE advert_id = ? ORDER BY captured_at DESC LIMIT ?
            """,
            (advert_id, limit),
        ).fetchall()
    pts = [{"at": r["captured_at"], "balance": float(r["balance_rub"])} for r in reversed(rows)]
    return JSONResponse(pts)


@router.get("/api/charts/spend-intraday")
def api_chart_spend_intraday(
    advert_id: int, limit: int = Query(200, ge=1, le=1000)
) -> JSONResponse:
    db = get_db()
    with db.session() as conn:
        rows = conn.execute(
            """
            SELECT captured_at, spend_cumulative_rub, orders, clicks
            FROM spend_intraday_snapshots
            WHERE advert_id = ?
            ORDER BY captured_at DESC LIMIT ?
            """,
            (advert_id, limit),
        ).fetchall()
    pts = [
        {
            "at": r["captured_at"],
            "spend": float(r["spend_cumulative_rub"]),
            "orders": int(r["orders"] or 0),
            "clicks": int(r["clicks"] or 0),
        }
        for r in reversed(rows)
    ]
    return JSONResponse(pts)


@router.get("/api/backfill/stats")
def api_backfill_status() -> JSONResponse:
    db = get_db()
    with db.session() as conn:
        return JSONResponse(build_backfill_snapshot(conn))


@router.post("/api/backfill/stats")
def api_backfill_start() -> JSONResponse:
    ok, msg = start_backfill_stats_async()
    if not ok:
        raise HTTPException(409, msg)
    return JSONResponse({"ok": True, "message": msg})
