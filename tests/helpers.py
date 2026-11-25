"""Общие константы и образцы для тестов клиента Keitaro и создавателя."""

import json
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

BASE = "https://keitaro.test/admin_api/v1"
BASE_PATH = urlparse(BASE).path  # "/admin_api/v1": приставка, которую клиент добавляет к путям
KEY = "unit-test-key"
SIGNAL_TOKEN = "unit-signal-token"
PREFIX = "test_unit_"
FIXTURES = Path(__file__).parent / "fixtures"


def fixture(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text())


def own_campaign(campaign_id: int) -> dict[str, Any]:
    return {**fixture("campaign_example.json"), "id": campaign_id, "name": f"{PREFIX}editor"}


def foreign_campaign(campaign_id: int) -> dict[str, Any]:
    return {**fixture("campaign_example.json"), "id": campaign_id, "name": "test_other_x"}


def _admin_engine(url: str):  # noqa: ANN202
    """Подключение к служебной базе 'postgres': CREATE/DROP DATABASE нельзя внутри транзакции."""
    return create_engine(make_url(url).set(database="postgres"), isolation_level="AUTOCOMMIT")


def ensure_database(url: str) -> None:
    """Создаёт базу из адреса, если её ещё нет."""
    name = make_url(url).database
    admin = _admin_engine(url)
    with admin.connect() as conn:
        exists = conn.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": name}
        ).scalar()
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{name}"'))
    admin.dispose()


def drop_database(url: str) -> None:
    admin = _admin_engine(url)
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{make_url(url).database}"'))
    admin.dispose()
