from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/solarparks"
    api_base_url: str = "http://localhost:8000"
    source_update_mode: str = "mock"
    geocoding_mode: str = "mock"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    page_size_default: int = 200
    page_size_max: int = 1000

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
