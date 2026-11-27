from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ai_wb.api.poll_meta import job_snapshot
from ai_wb.agents_config import AgentsConfig, agents_config_to_dict, get_agents_config
from ai_wb.api.agents_catalog import build_agents_catalog
from ai_wb.config import LlmRoutesConfig, Policy, get_llm_routes, get_policy, policy_to_dict
from ai_wb.config_overrides import (
    clear_agents_override,
    clear_llm_routes_override,
    clear_policy_override,
    has_override,
    set_agents_override,
    set_llm_routes_override,
    set_policy_override,
)
from ai_wb.llm.embeddings import embed_texts
from ai_wb.llm.gigachat_chat import ping_gigachat
from ai_wb.llm.openrouter import _daily_spend_usd
from ai_wb.settings import get_settings, reset_settings
from ai_wb.settings_env import ENV_WHITELIST, default_env_path, preview_last4, update_env_file
from ai_wb.store.db import get_db
from ai_wb.jobs.scheduler import reschedule_poll_jobs
from ai_wb.max.client import get_bot_info, webhook_status
from ai_wb.wb.client import get_wb_client

router = APIRouter()

_env_restart_required = False


def mark_env_dirty() -> None:
    global _env_restart_required
    _env_restart_required = True


class EnvPatch(BaseModel):
    values: dict[str, str] = Field(default_factory=dict)


@router.get("/api/settings")
def api_settings_get() -> JSONResponse:
    settings = get_settings()
    policy = get_policy()
    llm = get_llm_routes()
    spend = _daily_spend_usd()
    cap = policy.openrouter_daily_cap_usd
    db = get_db()
    with db.session() as conn:
        backfill_job = job_snapshot(conn, "backfill_stats")
        cursor_end = db.get_meta(conn, "stats_backfill_cursor_end")
        api_limit = db.get_meta(conn, "stats_backfill_api_limit")
        completed_at = db.get_meta(conn, "stats_backfill_completed_at")

    def conn_flag(token: str) -> dict[str, Any]:
        configured = bool((token or "").strip())
        return {
            "configured": configured,
            "preview_last4": preview_last4(token) if configured else None,
        }

    policy_src = "yaml+override" if has_override("policy") else "yaml"
    llm_src = "yaml+override" if has_override("llm_routes") else "yaml"
    agents_src = "yaml+override" if has_override("agents") else "yaml"
    agents_cfg = get_agents_config()

    return JSONResponse(
        {
            "connections": {
                "wb": conn_flag(settings.wb_token),
                "wb_analytics": conn_flag(settings.wb_analytics_token),
                "openrouter": conn_flag(settings.openrouter_api_key),
                "gigachat": {
                    **conn_flag(settings.gigachat_credentials),
                    "model": (settings.gigachat_model or "GigaChat").strip() or "GigaChat",
                },
                "qdrant": {
                    "configured": bool(settings.qdrant_url),
                    "url": settings.qdrant_url,
                    "has_api_key": bool(settings.qdrant_api_key),
                    "api_key_preview": preview_last4(settings.qdrant_api_key),
                },
                "smtp": {
                    "configured": bool(settings.smtp_host),
                    "host": settings.smtp_host or None,
                    "port": settings.smtp_port,
                    "user": settings.smtp_user or None,
                    "from": settings.smtp_from or None,
                    "to": settings.smtp_to or None,
                    "password_configured": bool((settings.smtp_password or "").strip()),
                    "password_preview": preview_last4(settings.smtp_password),
                },
                "max": {
                    **conn_flag(settings.max_bot_token),
                    "webhook_secret": conn_flag(settings.max_webhook_secret),
                    "webhook": webhook_status(),
                },
            },
            "policy": {"source": policy_src, "effective": policy_to_dict(policy)},
            "llm_routes": {
                "source": llm_src,
                "effective": llm.model_dump(),
            },
            "agents": {
                "source": agents_src,
                "effective": agents_config_to_dict(agents_cfg),
                "catalog": build_agents_catalog(),
            },
            "data": {
                "stats_poll_window_days": policy.stats_poll_window_days,
                "poll_stats_interval_minutes": policy.poll_stats_interval_minutes,
                "poll_budgets_interval_minutes": policy.poll_budgets_interval_minutes,
                "burn_window_minutes": policy.burn_window_minutes,
                "stats_backfill_max_days": policy.stats_backfill_max_days,
                "stats_backfill_chunk_days": policy.stats_backfill_chunk_days,
                "chart_default_days": policy.chart_default_days,
                "backfill_job": backfill_job,
                "stats_backfill_cursor_end": cursor_end,
                "stats_backfill_completed_at": completed_at,
                "stats_backfill_api_limit": api_limit == "1" if api_limit else False,
            },
            "llm_usage": {
                "daily_spend_usd": round(spend, 6),
                "cap_usd": cap,
                "blocked_by_cap": spend >= cap,
            },
            "restart_required": _env_restart_required,
            "env_keys": sorted(ENV_WHITELIST.keys()),
        }
    )


@router.patch("/api/settings/policy")
def api_settings_patch_policy(body: dict[str, Any]) -> JSONResponse:
    base = get_policy().model_dump()
    from ai_wb.config_overrides import deep_merge

    merged = deep_merge(base, body)
    try:
        Policy.model_validate(merged)
    except Exception as e:
        raise HTTPException(400, f"invalid policy: {e}")
    set_policy_override(body)
    policy = get_policy()
    rescheduled = reschedule_poll_jobs()
    return JSONResponse(
        {
            "ok": True,
            "source": "yaml+override",
            "effective": policy_to_dict(policy),
            "poll_jobs_rescheduled": rescheduled,
        }
    )


@router.delete("/api/settings/policy")
def api_settings_delete_policy() -> JSONResponse:
    clear_policy_override()
    return JSONResponse({"ok": True, "source": "yaml", "effective": policy_to_dict(get_policy())})


@router.patch("/api/settings/llm")
def api_settings_patch_llm(body: dict[str, Any]) -> JSONResponse:
    base = get_llm_routes().model_dump()
    from ai_wb.config_overrides import deep_merge

    merged = deep_merge(base, body)
    try:
        LlmRoutesConfig.model_validate(merged)
    except Exception as e:
        raise HTTPException(400, f"invalid llm routes: {e}")
    set_llm_routes_override(body)
    llm = get_llm_routes()
    return JSONResponse({"ok": True, "source": "yaml+override", "effective": llm.model_dump()})


@router.delete("/api/settings/llm")
def api_settings_delete_llm() -> JSONResponse:
    clear_llm_routes_override()
    llm = get_llm_routes()
    return JSONResponse({"ok": True, "source": "yaml", "effective": llm.model_dump()})


@router.get("/api/settings/agents/catalog")
def api_settings_agents_catalog() -> JSONResponse:
    return JSONResponse(build_agents_catalog())


@router.patch("/api/settings/agents")
def api_settings_patch_agents(body: dict[str, Any]) -> JSONResponse:
    from ai_wb.config_overrides import deep_merge

    base = get_agents_config().model_dump()
    merged = deep_merge(base, body)
    try:
        cfg = AgentsConfig.model_validate(merged)
        cfg.validate_all_placeholders()
    except Exception as e:
        raise HTTPException(400, f"invalid agents config: {e}")
    set_agents_override(body)
    effective = get_agents_config()
    return JSONResponse(
        {
            "ok": True,
            "source": "yaml+override",
            "effective": agents_config_to_dict(effective),
        }
    )


@router.delete("/api/settings/agents")
def api_settings_delete_agents() -> JSONResponse:
    clear_agents_override()
    effective = get_agents_config()
    return JSONResponse(
        {
            "ok": True,
            "source": "yaml",
            "effective": agents_config_to_dict(effective),
        }
    )


@router.patch("/api/settings/env")
def api_settings_patch_env(body: EnvPatch) -> JSONResponse:
    unknown = [k for k in body.values if k not in ENV_WHITELIST]
    if unknown:
        raise HTTPException(400, f"unknown env keys: {unknown}")
    if not body.values:
        raise HTTPException(400, "values required")
    path = default_env_path()
    update_env_file(path, body.values)
    reset_settings()
    mark_env_dirty()
    settings = get_settings()
    previews = {
        k: preview_last4(getattr(settings, ENV_WHITELIST[k], "") or body.values.get(k, ""))
        for k in body.values
        if k in ENV_WHITELIST
    }
    return JSONResponse({"ok": True, "restart_required": True, "updated": list(body.values.keys()), "previews": previews})


@router.post("/api/settings/test/wb")
def api_settings_test_wb() -> JSONResponse:
    settings = get_settings()
    if not settings.wb_token.strip():
        return JSONResponse({"ok": False, "error": "WB_TOKEN not configured"}, status_code=400)
    try:
        client = get_wb_client()
        adverts = client.list_adverts()
        return JSONResponse({"ok": True, "adverts_count": len(adverts)})
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)[:500]}, status_code=502)


@router.post("/api/settings/test/max")
def api_settings_test_max() -> JSONResponse:
    settings = get_settings()
    if not (settings.max_bot_token or "").strip():
        return JSONResponse({"ok": False, "error": "MAX_BOT_TOKEN not configured"}, status_code=400)
    try:
        info = get_bot_info()
        name = info.get("name") or info.get("username") or "bot"
        return JSONResponse({"ok": True, "bot": name, "raw": info})
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)[:500]}, status_code=502)


@router.post("/api/settings/test/gigachat")
def api_settings_test_gigachat() -> JSONResponse:
    settings = get_settings()
    if not (settings.gigachat_credentials or "").strip():
        return JSONResponse(
            {"ok": False, "error": "GIGACHAT_CREDENTIALS not configured"},
            status_code=400,
        )
    try:
        result = ping_gigachat()
        return JSONResponse({"ok": True, **result})
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)[:500]}, status_code=502)


@router.post("/api/settings/test/openrouter")
def api_settings_test_openrouter() -> JSONResponse:
    settings = get_settings()
    if not settings.openrouter_api_key.strip():
        return JSONResponse({"ok": False, "error": "OPENROUTER_API_KEY not configured"}, status_code=400)
    try:
        vecs = embed_texts(["ping"])
        dim = len(vecs[0]) if vecs else 0
        return JSONResponse({"ok": True, "embedding_dim": dim})
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)[:500]}, status_code=502)


@router.post("/api/settings/backfill/reset")
def api_settings_backfill_reset() -> JSONResponse:
    db = get_db()
    with db.session() as conn:
        for key in ("stats_backfill_cursor_end", "stats_backfill_api_limit"):
            conn.execute("DELETE FROM job_meta WHERE key = ?", (key,))
    return JSONResponse({"ok": True})
