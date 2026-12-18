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
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    whatsapp_cloud_api_enabled: bool = False
    whatsapp_phone_number_id: str = ""
    whatsapp_access_token: str = ""
    whatsapp_webhook_verify_token: str = ""

    telegram_bot_api_enabled: bool = False
    telegram_bot_token: str = ""
    telegram_webhook_secret: str = ""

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
