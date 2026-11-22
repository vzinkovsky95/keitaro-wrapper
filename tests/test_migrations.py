"""Миграции накатываются на ЧИСТУЮ базу и откатываются назад.

Боевую и тестовую базы тест не трогает: создаёт одноразовую базу рядом, гоняет Alembic
вверх и вниз и удаляет её.
"""

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import make_url

from app.config import get_settings
from tests.helpers import drop_database, ensure_database

TABLES = {"campaigns", "campaign_creations", "streams", "offers", "stream_offers"}


def test_upgrade_from_scratch_and_downgrade_to_base() -> None:
    url = make_url(get_settings().test_database_url)
    scratch = url.set(database=f"{url.database}_migrations").render_as_string(hide_password=False)
    ensure_database(scratch)
    try:
        cfg = Config("alembic.ini")
        cfg.set_main_option("sqlalchemy.url", scratch)
        engine = create_engine(scratch)

        command.upgrade(cfg, "head")
        assert TABLES <= set(inspect(engine).get_table_names())

        command.downgrade(cfg, "base")
        assert set(inspect(engine).get_table_names()) == {"alembic_version"}
        engine.dispose()
    finally:
        drop_database(scratch)
