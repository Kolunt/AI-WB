from __future__ import annotations

import json

from crewai.tools import tool

from ai_wb.tools.memory_tools import search_similar_cases
from ai_wb.tools.read_tools import get_anomaly, get_campaign_stats, get_incident


@tool("get_anomaly_details")
def get_anomaly_details(anomaly_id: int) -> str:
    """Load anomaly row, rule, payload, and latest agent explanation from SQLite."""
    row = get_anomaly(anomaly_id)
    if not row:
        return "{}"
    payload = row.get("payload_json")
    if isinstance(payload, str):
        import json

        try:
            row["payload"] = json.loads(payload or "{}")
        except json.JSONDecodeError:
            row["payload"] = {}
    return json.dumps(row, ensure_ascii=False, default=str)


@tool("get_incident_details")
def get_incident_details(incident_id: int) -> str:
    """Load incident row and payload from SQLite by id."""
    row = get_incident(incident_id)
    return json.dumps(row, ensure_ascii=False) if row else "{}"


@tool("get_campaign_stats_7d")
def get_campaign_stats_7d(advert_id: int) -> str:
    """Daily spend and orders for campaign over last 7 days."""
    return json.dumps(get_campaign_stats(advert_id, 7), ensure_ascii=False)


@tool("search_similar_cases")
def search_similar_cases_tool(query: str, advert_id: int = 0) -> str:
    """Find similar past cases in Qdrant. Always verify figures with get_incident_details."""
    aid = advert_id if advert_id else None
    return json.dumps(search_similar_cases(query, aid), ensure_ascii=False)
