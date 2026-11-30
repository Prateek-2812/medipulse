"""
app/core/config.py
------------------
Centralised settings loaded from environment variables / .env file.
All other modules import `settings` from here — never read os.environ directly.
"""

from pydantic import AnyUrl, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── App ───────────────────────────────────────────────────────────────
    environment: str = "development"
    secret_key: str = "change_me"
    access_token_expire_minutes: int = 60
    backend_port: int = 8000

    # ── Site 1 — Patient & Admission DB ──────────────────────────────────
    site1_db_host: str = "localhost"
    site1_db_port: int = 5433
    site1_db_name: str = "site1_patients"
    site1_db_user: str = "site1_user"
    site1_db_password: str = "site1_password"

    # ── Site 2 — Diagnosis & Medication DB ───────────────────────────────
    site2_db_host: str = "localhost"
    site2_db_port: int = 5434
    site2_db_name: str = "site2_diagnosis"
    site2_db_user: str = "site2_user"
    site2_db_password: str = "site2_password"

    # ── Site 3 — Laboratory & Clinical DB ────────────────────────────────
    site3_db_host: str = "localhost"
    site3_db_port: int = 5435
    site3_db_name: str = "site3_labs"
    site3_db_user: str = "site3_user"
    site3_db_password: str = "site3_password"

    # ── ML / Data ─────────────────────────────────────────────────────────
    ml_artifacts_dir: str = "/ml_artifacts"
    data_dir: str = "/data"

    # ── Computed DSNs (async + sync) ──────────────────────────────────────
    @property
    def site1_async_dsn(self) -> str:
        return (
            f"postgresql+asyncpg://{self.site1_db_user}:{self.site1_db_password}"
            f"@{self.site1_db_host}:{self.site1_db_port}/{self.site1_db_name}"
        )

    @property
    def site2_async_dsn(self) -> str:
        return (
            f"postgresql+asyncpg://{self.site2_db_user}:{self.site2_db_password}"
            f"@{self.site2_db_host}:{self.site2_db_port}/{self.site2_db_name}"
        )

    @property
    def site3_async_dsn(self) -> str:
        return (
            f"postgresql+asyncpg://{self.site3_db_user}:{self.site3_db_password}"
            f"@{self.site3_db_host}:{self.site3_db_port}/{self.site3_db_name}"
        )

    @property
    def site1_sync_dsn(self) -> str:
        return (
            f"postgresql+psycopg2://{self.site1_db_user}:{self.site1_db_password}"
            f"@{self.site1_db_host}:{self.site1_db_port}/{self.site1_db_name}"
        )

    @property
    def site2_sync_dsn(self) -> str:
        return (
            f"postgresql+psycopg2://{self.site2_db_user}:{self.site2_db_password}"
            f"@{self.site2_db_host}:{self.site2_db_port}/{self.site2_db_name}"
        )

    @property
    def site3_sync_dsn(self) -> str:
        return (
            f"postgresql+psycopg2://{self.site3_db_user}:{self.site3_db_password}"
            f"@{self.site3_db_host}:{self.site3_db_port}/{self.site3_db_name}"
        )


# Singleton — import this everywhere
settings = Settings()
