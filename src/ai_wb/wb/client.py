from __future__ import annotations

import logging
import time
from typing import Any

import httpx

from ai_wb.settings import get_settings
from ai_wb.wb.rate_limit import RateLimiter

logger = logging.getLogger(__name__)

ADVERT_BASE = "https://advert-api.wildberries.ru"
ANALYTICS_BASE = "https://seller-analytics-api.wildberries.ru"


class WBClient:
    def __init__(self) -> None:
        settings = get_settings()
        self._promo_token = settings.wb_token
        self._analytics_token = settings.analytics_token
        self._budget_limiter = RateLimiter(20, 60.0, min_interval=3.0)
        self._fullstats_limiter = RateLimiter(3, 60.0, min_interval=20.0)
        self._stocks_limiter = RateLimiter(3, 60.0, min_interval=20.0)
        self._write_limiter = RateLimiter(5, 60.0, min_interval=12.0)
        self._list_adverts_limiter = RateLimiter(5, 60.0, min_interval=12.0)

    def _request(
        self,
        method: str,
        url: str,
        token: str,
        limiter: RateLimiter | None = None,
        **kwargs: Any,
    ) -> httpx.Response:
        if limiter:
            limiter.wait()
        headers = kwargs.pop("headers", {})
        headers["Authorization"] = token
        last_exc: Exception | None = None
        max_attempts = 6
        with httpx.Client(timeout=120.0) as client:
            for attempt in range(max_attempts):
                try:
                    resp = client.request(method, url, headers=headers, **kwargs)
                except httpx.HTTPError as e:
                    last_exc = e
                    if attempt < max_attempts - 1:
                        time.sleep(2 ** attempt)
                    continue
                if resp.status_code == 429 and attempt < max_attempts - 1:
                    retry_hdr = resp.headers.get("X-RateLimit-Retry") or resp.headers.get(
                        "x-ratelimit-retry"
                    )
                    try:
                        delay = float(retry_hdr) if retry_hdr else 2 ** attempt
                    except (TypeError, ValueError):
                        delay = 2 ** attempt
                    delay = min(max(delay, 1.0), 120.0)
                    logger.info("WB 429, retry in %.0fs (attempt %s)", delay, attempt + 1)
                    time.sleep(delay)
                    continue
                return resp
        raise last_exc or RuntimeError("WB request failed")

    def list_adverts(self, status: int | None = None) -> list[dict[str, Any]]:
        params: dict[str, Any] = {}
        if status is not None:
            params["status"] = status
        resp = self._request(
            "GET",
            f"{ADVERT_BASE}/api/advert/v2/adverts",
            self._promo_token,
            self._list_adverts_limiter,
            params=params,
        )
        if resp.status_code != 200:
            logger.warning("list_adverts %s: %s", resp.status_code, resp.text[:200])
            return []
        data = resp.json()
        if isinstance(data, list):
            return data
        return data.get("adverts") or data.get("data") or []

    def get_budgets(self, advert_ids: list[int]) -> list[dict[str, Any]]:
        if not advert_ids:
            return []
        self._budget_limiter.wait()
        resp = self._request(
            "POST",
            f"{ADVERT_BASE}/api/advert/v2/budget",
            self._promo_token,
            json={"advertIds": advert_ids},
        )
        if resp.status_code != 200:
            logger.warning("get_budgets %s: %s", resp.status_code, resp.text[:200])
            return []
        data = resp.json()
        if isinstance(data, list):
            return [x for x in data if x]
        items = data.get("adverts") or data.get("budgets") or data.get("data") or []
        if isinstance(items, list):
            return [x for x in items if x]
        return []

    def get_fullstats(
        self, advert_ids: list[int], begin_date: str, end_date: str
    ) -> list[dict[str, Any]]:
        if not advert_ids:
            return []
        ids_str = ",".join(str(i) for i in advert_ids[:50])
        self._fullstats_limiter.wait()
        resp = self._request(
            "GET",
            f"{ADVERT_BASE}/adv/v3/fullstats",
            self._promo_token,
            params={"ids": ids_str, "beginDate": begin_date, "endDate": end_date},
        )
        if resp.status_code != 200:
            logger.warning("fullstats %s: %s", resp.status_code, resp.text[:200])
            return []
        data = resp.json()
        if isinstance(data, list):
            return data
        return data.get("data") or []

    def get_daily_limits(self, advert_ids: list[int]) -> list[dict[str, Any]]:
        if not advert_ids:
            return []
        ids_str = ",".join(str(i) for i in advert_ids[:100])
        resp = self._request(
            "GET",
            f"{ADVERT_BASE}/api/advert/v0/daily-limits",
            self._promo_token,
            params={"advertIds": ids_str},
        )
        if resp.status_code != 200:
            return []
        data = resp.json()
        if isinstance(data, list):
            return data
        return data.get("dailyLimits") or data.get("data") or []

    def fetch_wb_warehouse_stocks(self, offset: int = 0, limit: int = 1000) -> list[dict[str, Any]]:
        self._stocks_limiter.wait()
        body = {"offset": offset, "limit": limit}
        resp = self._request(
            "POST",
            f"{ANALYTICS_BASE}/api/analytics/v1/stocks-report/wb-warehouses",
            self._analytics_token,
            json=body,
        )
        if resp.status_code in (204, 404):
            return []
        if resp.status_code != 200:
            logger.warning("stocks %s: %s", resp.status_code, resp.text[:200])
            return []
        data = resp.json()
        if isinstance(data, list):
            return data
        return data.get("data") or data.get("items") or []

    def create_campaign(self, body: dict[str, Any]) -> httpx.Response:
        self._write_limiter.wait()
        return self._request(
            "POST",
            f"{ADVERT_BASE}/adv/v2/seacat/save-ad",
            self._promo_token,
            json=body,
        )

    def pause_campaign(self, advert_id: int) -> httpx.Response:
        self._write_limiter.wait()
        return self._request(
            "GET",
            f"{ADVERT_BASE}/adv/v0/pause",
            self._promo_token,
            params={"id": advert_id},
        )

    def set_daily_limits(self, body: dict[str, Any]) -> httpx.Response:
        self._write_limiter.wait()
        return self._request(
            "PUT",
            f"{ADVERT_BASE}/api/advert/v0/daily-limits",
            self._promo_token,
            json=body,
        )

    def get_bids_min(self, body: dict[str, Any]) -> list[dict[str, Any]]:
        self._write_limiter.wait()
        resp = self._request(
            "POST",
            f"{ADVERT_BASE}/api/advert/v1/bids/min",
            self._promo_token,
            json=body,
        )
        if resp.status_code != 200:
            logger.warning("bids/min %s: %s", resp.status_code, resp.text[:200])
            return []
        data = resp.json()
        if isinstance(data, list):
            return data
        return data.get("data") or []

    def get_bids_recommendations(self, params: dict[str, Any]) -> list[dict[str, Any]]:
        resp = self._request(
            "GET",
            f"{ADVERT_BASE}/api/advert/v0/bids/recommendations",
            self._promo_token,
            params=params,
        )
        if resp.status_code != 200:
            return []
        data = resp.json()
        if isinstance(data, list):
            return data
        return data.get("data") or []


_wb_client: WBClient | None = None


def get_wb_client() -> WBClient:
    global _wb_client
    if _wb_client is None:
        _wb_client = WBClient()
    return _wb_client
