from __future__ import annotations

import json
import logging
import time
from typing import Any

from ai_wb.config import get_policy
from ai_wb.crews.builder import build_crew
from ai_wb.llm.circuit import assert_crew_allowed, is_llm_rate_limit, pause
from ai_wb.crews.persist import log_crew_run
from ai_wb.crews.schemas import CriticVerdict, DraftOut

logger = logging.getLogger(__name__)


def run_launch_crew(candidates: list[dict[str, Any]], market_bids: dict[str, Any]) -> DraftOut | None:
    assert_crew_allowed()
    policy = get_policy()
    inputs = {
        "candidates": candidates,
        "market_bids": market_bids,
    }
    context_blob = json.dumps(inputs, ensure_ascii=False)[:8000]
    format_kwargs = {"context_blob": context_blob}
    retries = policy.crew.launch_max_retries
    last_verdict: CriticVerdict | None = None
    for attempt in range(retries + 1):
        t0 = time.monotonic()
        try:
            crew, tasks, _ = build_crew("launch", format_kwargs)
            plan_task = tasks.get("plan")
            if plan_task and attempt > 0 and inputs.get("reject_reasons"):
                plan_task.description += f"\n\nRejected: {inputs['reject_reasons']}"
            crew.kickoff(inputs=inputs)
            duration = int((time.monotonic() - t0) * 1000)
            critic_task = tasks.get("critique")
            verdict = critic_task.output.pydantic if critic_task and critic_task.output else None
            if verdict is None:
                continue
            last_verdict = verdict
            log_crew_run(
                "daily_launch",
                "launch",
                {**inputs, "attempt": attempt},
                verdict.model_dump(),
                verdict.approved,
                duration,
            )
            if verdict.approved and verdict.draft:
                return verdict.draft
            if verdict.draft and not verdict.approved and attempt < retries:
                inputs["reject_reasons"] = verdict.reasons
                continue
            return None
        except Exception as e:
            if is_llm_rate_limit(e):
                pause(str(e))
            log_crew_run("daily_launch", "launch", inputs, {"error": str(e)}, False, 0)
            logger.exception("launch crew failed: %s", e)
            return None
    if last_verdict and last_verdict.draft and last_verdict.approved:
        return last_verdict.draft
    return None
