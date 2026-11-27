from __future__ import annotations

import re
from pathlib import Path

# Env var name -> internal key (for PATCH body)
ENV_WHITELIST: dict[str, str] = {
    "WB_TOKEN": "wb_token",
    "WB_ANALYTICS_TOKEN": "wb_analytics_token",
    "OPENROUTER_API_KEY": "openrouter_api_key",
    "GIGACHAT_CREDENTIALS": "gigachat_credentials",
    "GIGACHAT_SCOPE": "gigachat_scope",
    "GIGACHAT_MODEL": "gigachat_model",
    "GIGACHAT_BASE_URL": "gigachat_base_url",
    "GIGACHAT_OAUTH_URL": "gigachat_oauth_url",
    "SMTP_HOST": "smtp_host",
    "SMTP_PORT": "smtp_port",
    "SMTP_USER": "smtp_user",
    "SMTP_PASSWORD": "smtp_password",
    "SMTP_FROM": "smtp_from",
    "SMTP_TO": "smtp_to",
    "QDRANT_URL": "qdrant_url",
    "QDRANT_API_KEY": "qdrant_api_key",
    "TZ": "tz",
    "APP_PUBLIC_URL": "app_public_url",
    "MAX_BOT_TOKEN": "max_bot_token",
    "MAX_WEBHOOK_SECRET": "max_webhook_secret",
}

_KEY_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$")


def default_env_path() -> Path:
    return Path(".env")


def _quote_value(value: str) -> str:
    if not value:
        return '""'
    if any(c in value for c in " \t#\"'\\"):
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return value


def update_env_file(path: Path, updates: dict[str, str]) -> None:
    """Update only whitelisted keys; preserve other lines and order."""
    allowed = {k for k in updates if k in ENV_WHITELIST}
    if not allowed:
        return
    lines: list[str] = []
    seen: set[str] = set()
    if path.is_file():
        lines = path.read_text(encoding="utf-8").splitlines()
    out: list[str] = []
    for line in lines:
        m = _KEY_RE.match(line.strip())
        if m and m.group(1) in allowed:
            key = m.group(1)
            out.append(f"{key}={_quote_value(updates[key])}")
            seen.add(key)
        else:
            out.append(line)
    for key in allowed:
        if key not in seen:
            out.append(f"{key}={_quote_value(updates[key])}")
    text = "\n".join(out)
    if text and not text.endswith("\n"):
        text += "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def preview_last4(value: str) -> str | None:
    v = (value or "").strip()
    if not v:
        return None
    if len(v) <= 4:
        return "****"
    return f"…{v[-4:]}"
