"""Application settings with strict separation of development and production auth."""

from functools import lru_cache
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    vyuh_env: str = "development"
    vyuh_dev_auth_enabled: bool = True
    vyuh_dev_default_user_id: str = "00000000-0000-4000-8000-000000000101"

    database_url: str = "sqlite+pysqlite:///./vyuh_dev.db"
    redis_url: str = "redis://localhost:6379/0"
    cors_origins: str = "http://localhost:3000"

    whatsapp_cloud_api_enabled: bool = False
    whatsapp_phone_number_id: str = ""
    whatsapp_access_token: str = ""
    whatsapp_webhook_verify_token: str = ""
    whatsapp_app_secret: str = ""

    telegram_bot_api_enabled: bool = False
    telegram_bot_token: str = ""
    telegram_webhook_secret: str = ""
    telegram_api_base: str = "https://api.telegram.org"   # override only for local fake-server testing

    # External LLM is OFF by default: case text leaves the system only when explicitly enabled.
    agent_llm_enabled: bool = False
    anthropic_api_key: str = ""
    agent_llm_model: str = "claude-sonnet-5-5"
    agent_max_reply_chars: int = 500

    pdf_font_path: str = ""   # TTF with Tamil glyphs (e.g. Noto Sans Tamil) for PDF reports

    evidence_hash_algorithm: str = "sha256"

    @field_validator("vyuh_env")
    @classmethod
    def validate_env(cls, v: str) -> str:
        allowed = {"development", "staging", "production"}
        if v not in allowed:
            raise ValueError(f"vyuh_env must be one of {allowed}")
        return v

    @property
    def is_dev_auth_active(self) -> bool:
        """Development test identity is strictly disabled outside development."""
        return self.vyuh_env == "development" and self.vyuh_dev_auth_enabled

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
