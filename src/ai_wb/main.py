from __future__ import annotations

import logging
import signal
import sys

from apscheduler.schedulers.background import BackgroundScheduler
import uvicorn

from ai_wb.api.app import app
from ai_wb.flow import setup_flow_handlers
from ai_wb.jobs.import_sku import import_sku_csv
from ai_wb.jobs.job_meta import clear_stale_job_states
from ai_wb.jobs.scheduler import configure_scheduler
from ai_wb.memory.qdrant_store import ensure_collection
from ai_wb.mcp.server import router as mcp_router
from ai_wb.anomalies.bootstrap import enqueue_open_anomaly_explains
from ai_wb.jobs.backfill_stats import schedule_auto_start_stats_backfill
from ai_wb.settings import get_settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger(__name__)

app.include_router(mcp_router)


def _start_scheduler() -> BackgroundScheduler:
    sched = BackgroundScheduler(timezone=get_settings().tz)
    configure_scheduler(sched)
    sched.start()
    return sched


def main() -> None:
    settings = get_settings()
    setup_flow_handlers()
    enqueue_open_anomaly_explains()
    clear_stale_job_states()
    import_sku_csv()
    ensure_collection()
    sched = _start_scheduler()
    schedule_auto_start_stats_backfill()
    logger.info("AI-WB starting on %s:%s", settings.app_host, settings.app_port)

    def shutdown(*_args):
        sched.shutdown(wait=False)
        sys.exit(0)

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    uvicorn.run(app, host=settings.app_host, port=settings.app_port, log_level="info")


if __name__ == "__main__":
    main()
