"""Настройки приложения.

Всё берётся из переменных окружения (в compose — из .env). Значений по умолчанию
нет намеренно: адрес, префикс, id домена/группы/источника и таймауты обязаны
прийти из .env, иначе это скрытый хардкод. Не хватает переменной — приложение
не стартует и называет её в ошибке.
"""

from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    static_dir: str
    log_level: str  # DEBUG | INFO | WARNING | ERROR

    keitaro_api_url: str
    keitaro_admin_url: str
    keitaro_api_key: SecretStr  # SecretStr: ключ не попадёт в repr и логи
    keitaro_user_agent: str
    keitaro_connect_timeout: float
    keitaro_read_timeout: float
    keitaro_page_size: int  # сколько кампаний просить за один GET /campaigns
    offers_cache_ttl: float  # сколько секунд держать список офферов в памяти
    dictionaries_cache_ttl: float  # то же для доменов, групп и источников

    # --- сигналы расширения браузера ---
    signal_token: SecretStr  # пустой — сигналы не принимаются вовсе
    sse_keepalive_seconds: float  # как часто слать «пустышку» в открытый поток событий

    campaign_prefix: str
    default_domain_id: int
    default_group_id: int
    default_traffic_source_id: int

    google_redirect_url: str

    # Параметры Postgres — единственный источник: адреса баз собираются из них ниже.
    postgres_host: str
    postgres_port: int
    postgres_user: str
    postgres_password: SecretStr
    postgres_db: str
    postgres_test_db: str

    def _database_url(self, database: str) -> str:
        url = URL.create(
            "postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=database,
        )
        return url.render_as_string(hide_password=False)

    @property
    def database_url(self) -> str:
        return self._database_url(self.postgres_db)

    @property
    def test_database_url(self) -> str:
        return self._database_url(self.postgres_test_db)


@lru_cache
def get_settings() -> Settings:
    return Settings()
