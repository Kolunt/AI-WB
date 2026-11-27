from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    wb_token: str = ""
    wb_analytics_token: str = ""

    openrouter_api_key: str = ""

    gigachat_credentials: str = ""
    gigachat_scope: str = "GIGACHAT_API_PERS"
    gigachat_model: str = "GigaChat"
    gigachat_base_url: str = "https://api.giga.chat/v1"
    gigachat_oauth_url: str = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"

    database_path: Path = Path("./data/ai_wb.sqlite")
    policy_path: Path = Path("./policy.yaml")
    llm_routes_path: Path = Path("./llm.yaml")
    agents_path: Path = Path("./agents.yaml")
    sku_csv_path: Path = Path("./data/sku.csv")

    tz: str = "Europe/Moscow"
    app_host: str = "127.0.0.1"
    app_port: int = 8080
    app_public_url: str = "http://127.0.0.1:8080"

    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_to: str = ""

    max_bot_token: str = ""
    max_webhook_secret: str = ""

    qdrant_url: str = "http://127.0.0.1:6333"
    qdrant_api_key: str = ""
    qdrant_collection: str = "ai_wb_memory"
    embed_model: str = "openai/text-embedding-3-small"

    @property
    def analytics_token(self) -> str:
        return self.wb_analytics_token or self.wb_token

    def ensure_data_dir(self) -> None:
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.sku_csv_path.parent.mkdir(parents=True, exist_ok=True)


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
        _settings.ensure_data_dir()
    return _settings


def reset_settings() -> None:
    """Reload .env on next get_settings() (after PATCH /api/settings/env)."""
    global _settings
    _settings = None
