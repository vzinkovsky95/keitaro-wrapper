"""Помощники тестов: создание отдельных баз в Postgres."""

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url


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
