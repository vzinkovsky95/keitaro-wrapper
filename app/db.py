"""Подключение к Postgres: движок, фабрика сессий, базовый класс моделей.

Движок создаётся лениво, при первом обращении, чтобы импорт модуля не требовал
живой базы (нужно, например, для запуска ruff и сбора тестов).
"""

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    """Общий предок всех моделей; его metadata читает Alembic."""


@lru_cache
def get_engine() -> Engine:
    return create_engine(get_settings().database_url, pool_pre_ping=True)


def get_session() -> Iterator[Session]:
    """Зависимость FastAPI: одна сессия на запрос."""
    with sessionmaker(get_engine())() as session:
        yield session


@contextmanager
def transaction(session: Session) -> Iterator[Session]:
    """Блок «всё или ничего»: без ошибки — commit, с ошибкой — rollback и ошибка летит дальше."""
    try:
        yield session
        session.commit()
    except BaseException:
        session.rollback()
        raise
