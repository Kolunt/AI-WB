from __future__ import annotations

import logging
import threading
import time
import uuid
from dataclasses import dataclass

import httpx

from ai_wb.llm.ssl_bundle import httpx_verify
from ai_wb.settings import get_settings

logger = logging.getLogger(__name__)

_lock = threading.Lock()
_cache: _TokenCache | None = None


@dataclass
class _TokenCache:
    access_token: str
    expires_at: float  # unix seconds


def _credentials() -> str:
    return (get_settings().gigachat_credentials or "").strip()


def clear_token_cache() -> None:
    global _cache
    with _lock:
        _cache = None


def get_access_token(force_refresh: bool = False) -> str:
    creds = _credentials()
    if not creds:
        raise RuntimeError("GIGACHAT_CREDENTIALS not configured")
    global _cache
    now = time.time()
    with _lock:
        if (
            not force_refresh
            and _cache is not None
            and _cache.expires_at > now + 60
        ):
            return _cache.access_token
    token, expires_at = _fetch_token(creds)
    with _lock:
        _cache = _TokenCache(access_token=token, expires_at=expires_at)
    return token


def _fetch_token(credentials: str) -> tuple[str, float]:
    settings = get_settings()
    scope = (settings.gigachat_scope or "GIGACHAT_API_PERS").strip()
    oauth_url = (settings.gigachat_oauth_url or "").strip()
    auth = credentials.strip()
    if not auth.lower().startswith("basic "):
        auth = f"Basic {auth}"
    headers = {
        "Authorization": auth,
        "RqUID": str(uuid.uuid4()),
        "Content-Type": "application/x-www-form-urlencoded",
        "Accept": "application/json",
    }
    verify = httpx_verify()
    last_err: httpx.HTTPError | None = None
    for attempt in range(3):
        try:
            with httpx.Client(timeout=30.0, verify=verify, http2=False) as client:
                resp = client.post(oauth_url, headers=headers, content=f"scope={scope}")
            break
        except httpx.HTTPError as e:
            last_err = e
            if attempt < 2 and _transient_network_error(e):
                time.sleep(1.0 * (attempt + 1))
                continue
            msg = str(e)
            if "certificate" in msg.lower() or "ssl" in msg.lower():
                raise RuntimeError(
                    "GigaChat OAuth TLS failed — install Russian CA certs or set SSL_CERT_FILE "
                    "(see docs/gigachat.md)"
                ) from e
            raise RuntimeError(
                f"GigaChat OAuth request failed: {msg[:300]} "
                "(сеть до ngw.devices.sberbank.ru:9443; проверьте VPN/фаервол)"
            ) from e
    else:
        assert last_err is not None
        raise RuntimeError(f"GigaChat OAuth request failed: {str(last_err)[:300]}") from last_err
    if resp.status_code != 200:
        raise RuntimeError(
            f"GigaChat OAuth failed: {resp.status_code} {resp.text[:300]}"
        )
    data = resp.json()
    token = data.get("access_token")
    if not token:
        raise RuntimeError("GigaChat OAuth: missing access_token")
    expires_at = now_expiry(data)
    return str(token), expires_at


def _transient_network_error(exc: httpx.HTTPError) -> bool:
    msg = str(exc).lower()
    return (
        "connection refused" in msg
        or "errno 111" in msg
        or "timed out" in msg
        or "connect error" in msg
    )


def now_expiry(data: dict) -> float:
    now = time.time()
    if "expires_at" in data and data["expires_at"] is not None:
        try:
            return float(data["expires_at"])
        except (TypeError, ValueError):
            pass
    expires_in = data.get("expires_in")
    if expires_in is not None:
        try:
            return now + float(expires_in)
        except (TypeError, ValueError):
            pass
    return now + 30 * 60
