from __future__ import annotations

import json
from typing import Any

from ai_wb.store.db import get_db, utc_now_iso

KEY_POLICY = "policy"
KEY_LLM_ROUTES = "llm_routes"
KEY_AGENTS = "agents"


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for k, v in override.items():
        if k in out and isinstance(out[k], dict) and isinstance(v, dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def _get_override(key: str) -> dict[str, Any]:
    db = get_db()
    with db.session() as conn:
        row = conn.execute(
            "SELECT value_json FROM config_overrides WHERE key = ?", (key,)
        ).fetchone()
    if not row:
        return {}
    try:
        data = json.loads(row["value_json"])
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


def _set_override(key: str, partial: dict[str, Any]) -> dict[str, Any]:
    current = _get_override(key)
    merged = deep_merge(current, partial)
    db = get_db()
    now = utc_now_iso()
    with db.session() as conn:
        conn.execute(
            """
            INSERT INTO config_overrides(key, value_json, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json, updated_at=excluded.updated_at
            """,
            (key, json.dumps(merged, ensure_ascii=False), now),
        )
    return merged


def clear_override(key: str) -> None:
    db = get_db()
    with db.session() as conn:
        conn.execute("DELETE FROM config_overrides WHERE key = ?", (key,))


def has_override(key: str) -> bool:
    return bool(_get_override(key))


def get_policy_override() -> dict[str, Any]:
    return _get_override(KEY_POLICY)


def set_policy_override(partial: dict[str, Any]) -> dict[str, Any]:
    return _set_override(KEY_POLICY, partial)


def clear_policy_override() -> None:
    clear_override(KEY_POLICY)


def get_llm_routes_override() -> dict[str, Any]:
    return _get_override(KEY_LLM_ROUTES)


def set_llm_routes_override(partial: dict[str, Any]) -> dict[str, Any]:
    return _set_override(KEY_LLM_ROUTES, partial)


def clear_llm_routes_override() -> None:
    clear_override(KEY_LLM_ROUTES)


def get_agents_override() -> dict[str, Any]:
    return _get_override(KEY_AGENTS)


def set_agents_override(partial: dict[str, Any]) -> dict[str, Any]:
    return _set_override(KEY_AGENTS, partial)


def clear_agents_override() -> None:
    clear_override(KEY_AGENTS)
