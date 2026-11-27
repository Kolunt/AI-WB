from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from ai_wb.config import get_policy
from ai_wb.flow import enqueue_event
from ai_wb.jobs.index_memory import index_memory_batch
from ai_wb.jobs.poll_budgets import poll_budgets
from ai_wb.jobs.poll_clusters import poll_clusters
from ai_wb.jobs.poll_stats import poll_stats
from ai_wb.jobs.openrouter_probe import openrouter_probe
from ai_wb.jobs.poll_stocks import poll_stocks

if TYPE_CHECKING:
    from apscheduler.schedulers.background import BackgroundScheduler

logger = logging.getLogger(__name__)

_scheduler: BackgroundScheduler | None = None


def set_scheduler(sched: BackgroundScheduler) -> None:
    global _scheduler
    _scheduler = sched


def get_scheduler() -> BackgroundScheduler | None:
    return _scheduler


def configure_scheduler(sched: BackgroundScheduler) -> None:
    """Register or reschedule poll jobs from effective policy."""
    policy = get_policy()
    budgets_min = max(1, int(policy.poll_budgets_interval_minutes))
    stats_min = max(1, int(policy.poll_stats_interval_minutes))
    probe_min = max(1, int(policy.crew.openrouter_probe_interval_minutes))

    job_defs = [
        (
            "poll_budgets",
            poll_budgets,
            IntervalTrigger(minutes=budgets_min),
            {"max_instances": 1, "coalesce": True, "misfire_grace_time": 300},
        ),
        (
            "poll_stats",
            poll_stats,
            IntervalTrigger(minutes=stats_min),
            {"max_instances": 1, "coalesce": True, "misfire_grace_time": 600},
        ),
        (
            "poll_stocks",
            poll_stocks,
            IntervalTrigger(minutes=30),
            {"max_instances": 1, "coalesce": True},
        ),
        (
            "poll_clusters",
            poll_clusters,
            CronTrigger(hour=3, minute=0),
            {},
        ),
        (
            "daily_review",
            lambda: enqueue_event("daily_review", {}),
            CronTrigger(hour=7, minute=0),
            {},
        ),
        (
            "daily_launch",
            lambda: enqueue_event("daily_launch", {}),
            CronTrigger(hour=8, minute=0),
            {},
        ),
        (
            "index_memory",
            index_memory_batch,
            IntervalTrigger(minutes=15),
            {"max_instances": 1},
        ),
        (
            "openrouter_probe",
            openrouter_probe,
            IntervalTrigger(minutes=probe_min),
            {"max_instances": 1, "coalesce": True},
        ),
    ]

    for job_id, func, trigger, kwargs in job_defs:
        existing = sched.get_job(job_id)
        if existing:
            sched.reschedule_job(job_id, trigger=trigger)
            logger.info("rescheduled job %s", job_id)
        else:
            sched.add_job(func, trigger, id=job_id, replace_existing=True, **kwargs)
            logger.info("added job %s", job_id)

    set_scheduler(sched)


def reschedule_poll_jobs() -> bool:
    sched = get_scheduler()
    if sched is None:
        return False
    configure_scheduler(sched)
    return True
