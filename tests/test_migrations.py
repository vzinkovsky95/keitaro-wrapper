"""Миграции накатываются на ЧИСТУЮ базу и откатываются назад; откат 0005 при данных.

Боевую и тестовую базы тест не трогает: создаёт одноразовую базу рядом, гоняет Alembic
вверх и вниз и удаляет её.
"""

from collections.abc import Iterator

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, inspect, text
from sqlalchemy.engine import make_url

from app.config import get_settings
from tests.helpers import drop_database, ensure_database

TABLES = {"campaigns", "campaign_creations", "streams", "offers", "stream_offers"}


@pytest.fixture
def scratch() -> Iterator[tuple[Config, Engine]]:
    """Пустая одноразовая база и настроенный на неё Alembic."""
    url = make_url(get_settings().test_database_url)
    address = url.set(database=f"{url.database}_migrations").render_as_string(hide_password=False)
    drop_database(address)  # остаток прерванного прогона
    ensure_database(address)
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", address)
    engine = create_engine(address)
    try:
        yield cfg, engine
    finally:
        engine.dispose()
        drop_database(address)


def test_upgrade_from_scratch_and_downgrade_to_base(scratch: tuple[Config, Engine]) -> None:
    cfg, engine = scratch
    command.upgrade(cfg, "head")
    assert TABLES <= set(inspect(engine).get_table_names())
    command.downgrade(cfg, "base")
    assert set(inspect(engine).get_table_names()) == {"alembic_version"}


def run(engine: Engine, sql: str) -> list:
    with engine.begin() as conn:
        result = conn.execute(text(sql))
        return list(result) if result.returns_rows else []


def test_downgrade_of_0005_refuses_to_lose_campaigns_with_equal_names(
    scratch: tuple[Config, Engine],
) -> None:
    cfg, engine = scratch
    command.upgrade(cfg, "0005")
    run(engine, "INSERT INTO campaigns (kt_campaign_id, name) VALUES (1, 'twin'), (2, 'twin')")

    with pytest.raises(RuntimeError, match="одинаковыми именами.*twin"):
        command.downgrade(cfg, "0004")

    assert run(engine, "SELECT count(*) FROM campaigns") == [(2,)]  # ничего не удалено
    assert run(engine, "SELECT version_num FROM alembic_version") == [("0005",)]


def test_downgrade_of_0005_fills_empty_fetched_at(scratch: tuple[Config, Engine]) -> None:
    cfg, engine = scratch
    command.upgrade(cfg, "0005")
    run(engine, "INSERT INTO campaigns (kt_campaign_id, name) VALUES (1, 'a')")
    command.downgrade(cfg, "0004")
    assert run(engine, "SELECT fetched_at = created_at FROM campaigns") == [(True,)]
