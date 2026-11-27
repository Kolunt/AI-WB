from __future__ import annotations

from typing import Any


def parse_daily_limit_rub(item: dict[str, Any]) -> float | None:
    """Extract daily limit in RUB from WB daily-limits API row."""
    if not item:
        return None
    for key in ("dailyLimit", "daily_limit", "limit", "limitRub", "limit_rub"):
        val = item.get(key)
        if val is not None:
            try:
                return float(val)
            except (TypeError, ValueError):
                continue
    nested = item.get("limits") or item.get("dailyLimits")
    if isinstance(nested, dict):
        for key in ("daily", "day", "total"):
            val = nested.get(key)
            if val is not None:
                try:
                    return float(val)
                except (TypeError, ValueError):
                    continue
    return None


def parse_daily_limit_advert_id(item: dict[str, Any]) -> int:
    return int(item.get("advertId") or item.get("advert_id") or item.get("id") or 0)
