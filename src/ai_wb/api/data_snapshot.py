from __future__ import annotations

import statistics
import sqlite3
from datetime import date, datetime, timedelta, timezone
from typing import Any

from ai_wb.api.poll_meta import (
    STOCKS_STALE_SEC,
    budget_stale_sec,
    parse_iso,
    poll_interval_minutes,
    stats_stale_sec,
)
from ai_wb.config import get_policy

JOB_LABELS: dict[str, str] = {
    "poll_budgets": "Опрос бюджетов",
    "poll_stats": "Статистика рекламы",
    "poll_stocks": "Остатки на складе",
    "backfill_stats": "Загрузка истории статистики",
}

PHASE_LABELS: dict[str, str] = {
    "list": "Список кампаний",
    "budgets": "Балансы",
    "detect": "Проверка слива",
    "window": "Окно дат",
    "campaigns": "Кампании",
}

WB_STATUS_LABELS: dict[int, str] = {
    4: "Готова к запуску",
    7: "Завершена",
    9: "Идут показы",
    11: "На паузе",
}


def wb_status_label(status: int | None) -> str:
    if status is None:
        return "—"
    return WB_STATUS_LABELS.get(status, f"Статус {status}")


def humanize_wb_error(msg: str | None) -> dict[str, str] | None:
    if not msg:
        return None
    lower = msg.lower()
    if "handshake" in lower or "ssl" in lower:
        return {
            "title": "Нет защищённого соединения с API Wildberries (таймаут SSL)",
            "detail": msg,
        }
    if "429" in msg or "rate" in lower:
        return {"title": "Превышен лимит запросов WB", "detail": msg}
    if "connect" in lower and "timeout" in lower:
        return {"title": "Таймаут подключения к WB", "detail": msg}
    if "timed out" in lower:
        return {"title": "Таймаут запроса к WB", "detail": msg}
    return {"title": "Ошибка опроса WB", "detail": msg}


def _median_snapshot_interval_sec(conn: sqlite3.Connection) -> int | None:
    rows = conn.execute(
        """
        SELECT advert_id FROM budget_snapshots
        GROUP BY advert_id HAVING COUNT(*) >= 3
        ORDER BY COUNT(*) DESC LIMIT 3
        """
    ).fetchall()
    deltas: list[float] = []
    for r in rows:
        aid = r["advert_id"]
        pts = conn.execute(
            """
            SELECT captured_at FROM budget_snapshots
            WHERE advert_id = ? ORDER BY captured_at DESC LIMIT 100
            """,
            (aid,),
        ).fetchall()
        times: list[datetime] = []
        for p in pts:
            t = parse_iso(p["captured_at"])
            if t:
                times.append(t)
        times.sort()
        for i in range(1, len(times)):
            deltas.append((times[i] - times[i - 1]).total_seconds())
    if not deltas:
        return None
    return int(statistics.median(deltas))


def build_coverage(conn: sqlite3.Connection) -> dict[str, Any]:
    b = conn.execute(
        """
        SELECT MIN(captured_at) AS mn, MAX(captured_at) AS mx,
               COUNT(*) AS cnt, COUNT(DISTINCT advert_id) AS camps
        FROM budget_snapshots
        """
    ).fetchone()
    s = conn.execute(
        """
        SELECT MIN(day) AS mn, MAX(day) AS mx, COUNT(DISTINCT day) AS days,
               COUNT(*) AS rows, SUM(spend_rub) AS spend,
               COUNT(DISTINCT advert_id) AS camps
        FROM stat_days
        """
    ).fetchone()
    st = conn.execute(
        "SELECT MAX(captured_at) AS mx, COUNT(DISTINCT nm_id) AS sku FROM stock_snapshots"
    ).fetchone()
    det = conn.execute(
        """
        SELECT
          (SELECT COUNT(*) FROM incidents) AS inc_total,
          (SELECT COUNT(*) FROM incidents WHERE created_at >= datetime('now', '-30 days')) AS inc_30d,
          (SELECT COUNT(*) FROM anomalies) AS anom_total,
          (SELECT COUNT(*) FROM anomalies WHERE status = 'open') AS anom_open
        """
    ).fetchone()
    median_iv = _median_snapshot_interval_sec(conn)
    return {
        "budgets": {
            "min_at": b["mn"],
            "max_at": b["mx"],
            "snapshot_count": int(b["cnt"] or 0),
            "campaigns_with_data": int(b["camps"] or 0),
            "median_interval_sec": median_iv,
            "expected_interval_sec": poll_interval_minutes()["poll_budgets"] * 60,
        },
        "poll_intervals": poll_interval_minutes(),
        "burn_window_minutes": int(get_policy().burn_window_minutes),
        "stats": {
            "min_day": s["mn"],
            "max_day": s["mx"],
            "distinct_days": int(s["days"] or 0),
            "row_count": int(s["rows"] or 0),
            "total_spend_rub": float(s["spend"] or 0),
            "campaigns_with_stats": int(s["camps"] or 0),
        },
        "stocks": {
            "last_at": st["mx"],
            "sku_count": int(st["sku"] or 0),
        },
        "detection": {
            "incidents_total": int(det["inc_total"] or 0),
            "incidents_last_30d": int(det["inc_30d"] or 0),
            "anomalies_total": int(det["anom_total"] or 0),
            "anomalies_open": int(det["anom_open"] or 0),
        },
    }


def build_readiness(
    conn: sqlite3.Connection,
    budget_fresh: dict[str, Any],
    stats_fresh: dict[str, Any],
    jobs: dict[str, Any],
) -> dict[str, Any]:
    pb = jobs.get("poll_budgets") or {}
    burn_ok = (
        not budget_fresh.get("stale")
        and pb.get("state") != "error"
        and (pb.get("last_error") in (None, ""))
    )
    row = conn.execute("SELECT MIN(day) AS m FROM stat_days").fetchone()
    launch_ok = False
    launch_note = "Нет строк в stat_days"
    if row and row["m"]:
        min_day = date.fromisoformat(row["m"])
        need = date.today() - timedelta(days=7)
        launch_ok = min_day <= need
        launch_note = (
            f"История с {row['m']}; для launch нужно покрытие до {need.isoformat()}"
        )
    stats_ok = not stats_fresh.get("stale") and bool(row and row["m"])
    return {
        "burn": {
            "ready": burn_ok,
            "note": "Детект слива: свежие снимки бюджета и успешная фаза detect"
            if burn_ok
            else f"Нужен успешный опрос бюджетов (каждые {get_policy().poll_budgets_interval_minutes} мин)",
        },
        "anomalies": {
            "ready": stats_ok,
            "note": "Аномалии по периодам: свежая stat_days и ежедневный обзор в 07:00"
            if stats_ok
            else f"Нужна свежая статистика (опрос каждые {get_policy().poll_stats_interval_minutes} мин)",
        },
        "launch": {
            "ready": launch_ok,
            "note": launch_note,
        },
    }


def build_pipelines(
    freshness: dict[str, dict[str, Any]],
    jobs: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    intervals = poll_interval_minutes()
    mapping = [
        ("budgets", "poll_budgets", budget_stale_sec()),
        ("stats", "poll_stats", stats_stale_sec()),
        ("stocks", "poll_stocks", STOCKS_STALE_SEC),
    ]
    out: dict[str, Any] = {}
    for key, job_id, _stale_sec in mapping:
        f = freshness.get(key) or {}
        j = jobs.get(job_id) or {}
        err = j.get("last_error")
        human = humanize_wb_error(err)
        fresh = not f.get("stale", True)
        out[key] = {
            "fresh": fresh,
            "label": JOB_LABELS.get(job_id, job_id),
            "job_state": j.get("state"),
            "phase": j.get("phase"),
            "phase_label": PHASE_LABELS.get(j.get("phase") or "", j.get("phase")),
            "last_error": err,
            "error_human": human,
            "poll_interval_min": intervals.get(job_id),
        }
    return out


def ui_labels() -> dict[str, Any]:
    return {
        "jobs": JOB_LABELS,
        "phases": PHASE_LABELS,
        "wb_status": {str(k): v for k, v in WB_STATUS_LABELS.items()},
    }
