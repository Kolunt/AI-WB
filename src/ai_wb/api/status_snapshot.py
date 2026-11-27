from __future__ import annotations

from typing import Any

from ai_wb.api.data_snapshot import (
    build_coverage,
    build_pipelines,
    build_readiness,
    humanize_wb_error,
    ui_labels,
)
from ai_wb.api.poll_meta import (
    STOCKS_STALE_SEC,
    budget_stale_sec,
    freshness,
    job_snapshot,
    stats_stale_sec,
)
from ai_wb.jobs.backfill_stats import build_backfill_snapshot
from ai_wb.llm.circuit import snapshot as llm_circuit_snapshot
from ai_wb.memory.qdrant_store import qdrant_ok
from ai_wb.store.db import get_db


def build_status() -> dict[str, Any]:
    db = get_db()
    with db.session() as conn:
        last_budget = db.get_meta(conn, "last_budget_poll_at")
        last_stats = db.get_meta(conn, "last_stats_poll_at")
        last_stocks = db.get_meta(conn, "last_stocks_poll_at")
        last_crew = db.get_meta(conn, "last_crew_run_at")
        pending = int(
            conn.execute(
                "SELECT COUNT(*) as c FROM memory_index_queue WHERE status = 'pending'"
            ).fetchone()["c"]
            or 0
        )
        campaigns = int(conn.execute("SELECT COUNT(*) FROM campaigns").fetchone()[0])
        snapshots = int(conn.execute("SELECT COUNT(*) FROM budget_snapshots").fetchone()[0])
        incidents_open = int(
            conn.execute(
                "SELECT COUNT(*) FROM incidents WHERE status IN ('open', 'explained')"
            ).fetchone()[0]
        )
        anomalies_open = int(
            conn.execute("SELECT COUNT(*) FROM anomalies WHERE status = 'explained'").fetchone()[0]
        )
        anomalies_analyzing = int(
            conn.execute("SELECT COUNT(*) FROM anomalies WHERE status = 'open'").fetchone()[0]
        )
        jobs = {
            "poll_budgets": job_snapshot(conn, "poll_budgets"),
            "poll_stats": job_snapshot(conn, "poll_stats"),
            "poll_stocks": job_snapshot(conn, "poll_stocks"),
            "backfill_stats": job_snapshot(conn, "backfill_stats"),
        }
        for j in jobs.values():
            err = j.get("last_error")
            if err:
                j["error_human"] = humanize_wb_error(err)
        coverage = build_coverage(conn)
        backfill = build_backfill_snapshot(conn)
        budget_fresh = freshness(last_budget, budget_stale_sec())
        stats_fresh = freshness(last_stats, stats_stale_sec())
        readiness = build_readiness(conn, budget_fresh, stats_fresh, jobs)

    freshness_map = {
        "budgets": budget_fresh,
        "stats": stats_fresh,
        "stocks": freshness(last_stocks, STOCKS_STALE_SEC),
    }
    ok = not budget_fresh["stale"] and jobs["poll_budgets"]["state"] != "error"
    pipelines = build_pipelines(freshness_map, jobs)

    return {
        "ok": ok,
        "ok_note": "Бюджеты: данные свежие и нет ошибки poll_budgets",
        "last_budget_poll_at": last_budget,
        "qdrant_ok": qdrant_ok(),
        "memory_queue_pending": pending,
        "last_crew_run_at": last_crew,
        "freshness": freshness_map,
        "counts": {
            "campaigns": campaigns,
            "budget_snapshots": snapshots,
            "incidents_open": incidents_open,
            "anomalies_open": anomalies_open,
            "anomalies_analyzing": anomalies_analyzing,
            "memory_queue_pending": pending,
        },
        "coverage": coverage,
        "readiness": readiness,
        "pipelines": pipelines,
        "labels": ui_labels(),
        "integrations": {"qdrant_ok": qdrant_ok()},
        "jobs": jobs,
        "backfill": backfill,
        "crew": {"last_crew_run_at": last_crew},
        "llm_circuit": llm_circuit_snapshot(),
    }


def health_subset() -> dict[str, Any]:
    s = build_status()
    return {
        "ok": s["ok"],
        "last_budget_poll_at": s["last_budget_poll_at"],
        "qdrant_ok": s["qdrant_ok"],
        "memory_queue_pending": s["memory_queue_pending"],
        "last_crew_run_at": s["last_crew_run_at"],
        "llm_paused": s.get("llm_circuit", {}).get("paused", False),
    }
