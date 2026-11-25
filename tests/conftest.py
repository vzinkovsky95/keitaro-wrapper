"""Общие фикстуры тестов: отдельная тестовая база в Postgres.

Тесты не трогают рабочую базу: POSTGRES_TEST_DB указывает на отдельную базу *_test, которую
мы при необходимости создаём сами. Схема накатывается настоящими миграциями.
К живому Keitaro тесты не ходят никогда — только respx.
"""

from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
import respx
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_session
from app.keitaro import KeitaroClient, get_keitaro
from app.main import app
from app.models import Campaign
from tests.helpers import BASE, KEY, PREFIX, SIGNAL_TOKEN, ensure_database
from tests.world import KT_ID, World


@pytest.fixture(scope="session")
def test_engine() -> Iterator[Engine]:
    url = get_settings().test_database_url
    ensure_database(url)
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")
    engine = create_engine(url)
    yield engine
    engine.dispose()


@pytest.fixture
def db_session(test_engine: Engine) -> Iterator[Session]:
    """Сессия внутри внешней транзакции: всё, что тест записал (включая commit), откатывается."""
    connection = test_engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    yield session
    session.close()
    transaction.rollback()
    connection.close()


@pytest.fixture
def client(db_session: Session) -> Iterator[TestClient]:
    def _session() -> Iterator[Session]:
        yield db_session

    app.dependency_overrides[get_session] = _session
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def settings() -> Settings:
    """Настройки для тестов клиента: адрес и префикс подменены, чтобы не зависеть от .env."""
    return get_settings().model_copy(
        update={
            "keitaro_api_url": BASE,
            "keitaro_api_key": SecretStr(KEY),
            "keitaro_user_agent": "unit-test-agent/1.0",
            "keitaro_admin_url": "https://keitaro.test/admin",
            "keitaro_page_size": 100,
            "offers_cache_ttl": 300,
            "dictionaries_cache_ttl": 300,
            "signal_token": SecretStr(SIGNAL_TOKEN),
            "sse_keepalive_seconds": 15,
            "campaign_prefix": PREFIX,
            "default_domain_id": 1813,
            "default_group_id": 10332,
            "default_traffic_source_id": 836,
            "google_redirect_url": "https://google.test/",
        }
    )


@pytest.fixture
def kt() -> Iterator[respx.MockRouter]:
    """Подставной Keitaro: все запросы клиента перехватывает respx, в сеть ничего не уходит."""
    with respx.mock(base_url=BASE, assert_all_called=False) as router:
        yield router


@pytest.fixture
def api(client: TestClient, settings: Settings, kt: respx.MockRouter) -> Iterator[TestClient]:
    kt_client = KeitaroClient(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_keitaro] = lambda: kt_client
    yield client
    kt_client.close()


@pytest.fixture
def world(api: TestClient, kt: respx.MockRouter, db_session: Session) -> World:
    campaign = Campaign(kt_campaign_id=KT_ID, name="test_unit_editor", fetched_at=datetime.now(UTC))
    db_session.add(campaign)
    db_session.commit()
    return World(api, kt, campaign, db_session)
