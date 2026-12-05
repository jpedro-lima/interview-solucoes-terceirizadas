from datetime import timedelta, timezone

from pydantic import SecretStr
from pydantic_settings import BaseSettings
from sqlalchemy import URL

BRT = timezone(timedelta(hours=-3))


class Settings(BaseSettings):
    """Variáveis de ambiente; no Docker, o compose as carrega do .env da raiz."""

    rc_base_url: str
    rc_login: str
    rc_password: SecretStr
    rc_client: str
    rc_timeout_seconds: float = 15
    rc_requests_per_minute: int = 38
    rc_max_attempts: int = 3

    sync_interval_seconds: float = 30
    sync_margin_seconds: int = 120
    sync_on_demand_wait_seconds: float = 5

    postgres_user: str
    postgres_password: SecretStr
    postgres_db: str
    postgres_host: str = "db"

    @property
    def database_url(self) -> URL:
        return URL.create(
            "postgresql+asyncpg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=5432,
            database=self.postgres_db,
        )


settings = Settings()
