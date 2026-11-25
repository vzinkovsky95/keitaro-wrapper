"""Сигналы расширения: campaigns.kt_changed_at и таблица campaign_list_state (одна строка).

Строку id = 1 с пустыми временами вставляет сама миграция: код её только обновляет.

Revision ID: 0006
Revises: 0005
"""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "campaigns", sa.Column("kt_changed_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_table(
        "campaign_list_state",
        sa.Column("id", sa.SmallInteger(), autoincrement=False, nullable=False),
        sa.Column("kt_changed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("id = 1", name="ck_campaign_list_state_single_row"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.execute("INSERT INTO campaign_list_state (id) VALUES (1)")


def downgrade() -> None:
    op.drop_table("campaign_list_state")
    op.drop_column("campaigns", "kt_changed_at")
