from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field


class EmailPolicy(BaseModel):
    incident_cooldown_hours: float = 4.0


class MaxPolicy(BaseModel):
    enabled: bool = True
    notify_anomaly_explained: bool = True
    notify_incident_on_confirm: bool = True
    notify_incident_on_crew_explain: bool = True
    notify_incident_on_reexplain: bool = False
    cooldown_minutes: float = 30.0


class MemoryPolicy(BaseModel):
    enabled: bool = True
    similar_limit: int = 5
    min_score: float = 0.75


class CrewPolicy(BaseModel):
    launch_max_retries: int = 1
    daily_anomaly_explain_limit: int = 5
    bootstrap_anomaly_explain_limit: int = 3
    anomaly_review_lite: bool = True
    kickoff_timeout_sec: int = 120
    openrouter_probe_interval_minutes: int = 1
    openrouter_resume_explain_limit: int = 20


class WbWritePolicy(BaseModel):
    pause: bool = False
    daily_limit: bool = False
    create_campaign: bool = False
    set_bid: bool = False
    deposit: bool = False
    start_campaign: bool = False


class Policy(BaseModel):
    stats_backfill_chunk_days: int = 31
    stats_backfill_max_days: int = 365
    stats_backfill_auto_on_startup: bool = True
    stats_poll_window_days: int = 7
    chart_default_days: int = 90
    daily_ad_budget_rub: float = 50000.0
    target_drr: float = 0.25
    burn_share_threshold: float = 0.45
    hours_to_empty_threshold: float = 2.0
    hourly_burst_multiplier: float = 2.0
    min_spend_no_orders_rub: float = 1500.0
    cpc_spike_vs_7d: float = 1.5
    min_stock: int = 5
    max_new_campaigns_per_day: int = 3
    min_margin_ratio: float = 0.15
    poll_stats_interval_minutes: int = 15
    poll_budgets_interval_minutes: int = 5
    burn_window_minutes: int = 15
    burn_min_spend_window_rub: float = 500.0
    burn_daily_limit_pct_window: float = 0.15
    stats_stale_multiplier: float = 1.5
    margin_sku_coverage_min: float = 0.8
    openrouter_daily_cap_usd: float = 5.0
    memory: MemoryPolicy = Field(default_factory=MemoryPolicy)
    crew: CrewPolicy = Field(default_factory=CrewPolicy)
    email: EmailPolicy = Field(default_factory=EmailPolicy)
    max: MaxPolicy = Field(default_factory=MaxPolicy)
    wb_write: WbWritePolicy = Field(default_factory=WbWritePolicy)


class LlmRoute(BaseModel):
    provider: Literal["openrouter", "gigachat"] = "openrouter"
    allow_free: bool = False
    mode: str = "model"  # model | auto | free
    model: str | None = None
    fallbacks: list[str] = Field(default_factory=list)
    cost_tier: str = "medium"
    allowed_models: list[str] = Field(default_factory=list)
    excluded_models: list[str] = Field(default_factory=list)
    reasoning_effort: str = "low"
    data_collection_deny: bool = True


class LlmRoutesConfig(BaseModel):
    routes: dict[str, LlmRoute] = Field(default_factory=dict)


def load_policy(path: Path) -> Policy:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return Policy.model_validate(data)


def load_llm_routes(path: Path) -> LlmRoutesConfig:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return LlmRoutesConfig.model_validate(data)


def get_policy() -> Policy:
    from ai_wb.config_overrides import deep_merge, get_policy_override
    from ai_wb.settings import get_settings

    base = load_policy(get_settings().policy_path).model_dump()
    override = get_policy_override()
    if not override:
        return Policy.model_validate(base)
    merged = deep_merge(base, override)
    return Policy.model_validate(merged)


def get_llm_routes() -> LlmRoutesConfig:
    from ai_wb.config_overrides import deep_merge, get_llm_routes_override
    from ai_wb.settings import get_settings

    base = load_llm_routes(get_settings().llm_routes_path).model_dump()
    override = get_llm_routes_override()
    if not override:
        return LlmRoutesConfig.model_validate(base)
    merged = deep_merge(base, override)
    return LlmRoutesConfig.model_validate(merged)


def policy_to_dict(policy: Policy) -> dict[str, Any]:
    return policy.model_dump()
