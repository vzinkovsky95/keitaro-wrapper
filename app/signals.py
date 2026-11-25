"""Сигнал расширения браузера: «в Keitaro что-то сохраняли». Только пометки в нашей базе —
в Keitaro обёртка по сигналу не ходит.

Куда ставится пометка (синий цвет — когда она позже последнего Fetch):
  * известный поток известной кампании      → streams.kt_changed_at;
  * известная кампания без потока или с незнакомым потоком → campaigns.kt_changed_at;
  * кампании нет в нашей базе или id не передан → campaign_list_state (плашка на списке).
Id в сигнале — из Keitaro, а не наши.
"""

import logging
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import transaction
from app.models import Campaign, CampaignListState, Stream
from app.states import has_unfetched_changes

LIST_ROW_ID = 1  # единственная строка campaign_list_state, вставлена миграцией

logger = logging.getLogger(__name__)


def list_state(session: Session) -> CampaignListState:
    return session.get_one(CampaignListState, LIST_ROW_ID)


def list_changed(session: Session) -> bool:
    state = list_state(session)
    return has_unfetched_changes(state.kt_changed_at, state.fetched_at)


def apply_signal(
    session: Session, kt_campaign_id: int | None, kt_stream_id: int | None
) -> dict[str, Any]:
    """Ставит пометку и возвращает событие для открытых вкладок:
    {"scope": "stream" | "campaign" | "list", "campaign_id": наш id или None}."""
    now = datetime.now(UTC)
    with transaction(session):
        campaign = None
        if kt_campaign_id is not None:
            campaign = session.scalar(
                select(Campaign).where(Campaign.kt_campaign_id == kt_campaign_id)
            )
        if campaign is None:
            list_state(session).kt_changed_at = now
            event = {"scope": "list", "campaign_id": None}
        else:
            stream = None
            if kt_stream_id is not None:
                stream = session.scalar(
                    select(Stream).where(
                        Stream.campaign_id == campaign.id, Stream.kt_stream_id == kt_stream_id
                    )
                )
            marked = stream or campaign
            marked.kt_changed_at = now
            event = {"scope": "stream" if stream else "campaign", "campaign_id": campaign.id}
    logger.info("signal campaign=%s stream=%s -> %s", kt_campaign_id, kt_stream_id, event["scope"])
    return event
