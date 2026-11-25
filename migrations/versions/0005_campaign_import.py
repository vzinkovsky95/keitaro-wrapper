"""Кампании из Keitaro: fetched_at может быть пустым, имя кампании не уникально.

fetched_at пуст — потоки ещё ни разу не загружались (первый Fetch не удался). Имя перестало
быть уникальным: кампанию определяет kt_campaign_id, а Keitaro допускает одинаковые имена.

Откат: если одинаковые имена уже есть, он падает с объяснением и ничего не меняет — какую из
кампаний убрать, решает человек. Пустые fetched_at при откате получают значение created_at.

Revision ID: 0005
Revises: 0004
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "campaigns", "fetched_at", existing_type=sa.DateTime(timezone=True), nullable=True
    )
    op.drop_constraint("uq_campaigns_name", "campaigns", type_="unique")


def downgrade() -> None:
    duplicates = (
        op.get_bind()
        .execute(sa.text("SELECT name FROM campaigns GROUP BY name HAVING count(*) > 1"))
        .scalars()
        .all()
    )
    if duplicates:
        raise RuntimeError(
            "Откат 0005 невозможен: в таблице campaigns есть кампании с одинаковыми именами ("
            + ", ".join(sorted(duplicates))
            + "). Уберите или переименуйте лишние строки вручную и повторите откат."
        )
    op.create_unique_constraint("uq_campaigns_name", "campaigns", ["name"])
    op.execute("UPDATE campaigns SET fetched_at = created_at WHERE fetched_at IS NULL")
    op.alter_column(
        "campaigns", "fetched_at", existing_type=sa.DateTime(timezone=True), nullable=False
    )
