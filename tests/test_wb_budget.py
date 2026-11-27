from __future__ import annotations


def _extract_budget_items(data: dict | list) -> list[dict]:
    """Mirror WBClient.get_budgets response parsing."""
    if isinstance(data, list):
        return [x for x in data if x]
    items = data.get("adverts") or data.get("budgets") or data.get("data") or []
    if isinstance(items, list):
        return [x for x in items if x]
    return []


def test_v2_budget_response_uses_adverts():
    data = {
        "adverts": [
            {"advertId": 1, "total": 100.5},
            None,
            {"id": 2, "balance": 50},
        ]
    }
    items = _extract_budget_items(data)
    assert len(items) == 2
    assert items[0]["advertId"] == 1


def test_parse_daily_limit():
    from ai_wb.wb.budget_parse import parse_daily_limit_advert_id, parse_daily_limit_rub

    row = {"advertId": 42, "dailyLimit": 15000}
    assert parse_daily_limit_advert_id(row) == 42
    assert parse_daily_limit_rub(row) == 15000.0
