"""Нулевая миграция: таблиц ещё нет.

Нужна, чтобы цепочка Alembic и применение при старте контейнера работали с
первого дня. Схема редактора приедет в итерации 3 отдельной миграцией.

Revision ID: 0001
Revises:
"""

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
