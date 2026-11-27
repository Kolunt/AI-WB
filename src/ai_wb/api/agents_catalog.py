from __future__ import annotations

from typing import Any

from ai_wb.agents_config import KNOWN_TOOLS, get_agents_config
from ai_wb.config import get_policy

TOOL_LABELS: dict[str, dict[str, str]] = {
    "get_anomaly_details": {
        "label": "Детали аномалии",
        "description": "Строка аномалии, rule, payload и последнее объяснение",
    },
    "get_incident_details": {
        "label": "Детали инцидента",
        "description": "Строка инцидента и payload из SQLite",
    },
    "get_campaign_stats_7d": {
        "label": "Статистика 7 дней",
        "description": "Дневные траты, заказы, выручка по кампании",
    },
    "search_similar_cases": {
        "label": "Похожие случаи",
        "description": "Поиск в Qdrant по прошлым объяснениям",
    },
}

ACTION_LABELS: dict[str, str] = {
    "lower_daily_limit": "Снизить дневной лимит",
    "pause": "Пауза кампании",
    "clean_clusters": "Очистить кластеры",
    "create_campaign": "Создать кампанию",
    "no_action": "Без действия",
}

WB_WRITE_ACTION_MAP = {
    "pause": "pause",
    "lower_daily_limit": "daily_limit",
    "create_campaign": "create_campaign",
}


def build_agents_catalog() -> dict[str, Any]:
    policy = get_policy()
    wb = policy.wb_write
    recommended = []
    for action, label in ACTION_LABELS.items():
        wb_key = WB_WRITE_ACTION_MAP.get(action)
        exec_enabled = True if wb_key is None else bool(getattr(wb, wb_key, False))
        recommended.append(
            {
                "id": action,
                "label": label,
                "recommendable": True,
                "wb_execute_enabled": exec_enabled,
            }
        )
    cfg = get_agents_config()
    crews_meta = []
    for crew_id, crew in cfg.crews.items():
        crews_meta.append(
            {
                "id": crew_id,
                "label": crew.label,
                "description": crew.description,
                "llm_route": crew.llm_route,
                "agent_ids": list(crew.agents.keys()),
                "task_ids": list(crew.tasks.keys()),
            }
        )
    tools = [
        {
            "id": name,
            "label": TOOL_LABELS.get(name, {}).get("label", name),
            "description": TOOL_LABELS.get(name, {}).get("description", ""),
        }
        for name in sorted(KNOWN_TOOLS)
    ]
    return {
        "tools": tools,
        "crews": crews_meta,
        "output_schemas": ["AnalysisBrief", "ExplanationOut", "DraftOut", "CriticVerdict"],
        "recommended_actions": recommended,
        "wb_write": wb.model_dump(),
        "llm_routes_without_crew": [
            {"id": "embed", "note": "Эмбеддинги для Qdrant, не CrewAI"},
            {"id": "draft_copy", "note": "Маршрут зарезервирован, crew не подключён"},
        ],
    }
