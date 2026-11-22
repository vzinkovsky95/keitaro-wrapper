"""Общие фикстуры тестов: отдельная тестовая база в Postgres.

Тесты не трогают рабочую базу: POSTGRES_TEST_DB указывает на отдельную базу *_test, которую
мы при необходимости создаём сами. Схема накатывается настоящими миграциями.
К живому Keitaro тесты не ходят никогда — только respx.
"""

from collections.abc import Iterator

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_session
from app.main import app
from tests.helpers import ensure_database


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
