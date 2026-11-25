"""Контрольное чтение перед Push: не изменили ли поток в Keitaro с последнего Fetch/Push.

GET потока; отличается от снимка → отказ stream_changed_in_keitaro, PUT не уходит, чужая
правка не затёрта. Сравниваются только значимые поля (changes.py). Пометка пишется в
streams.kt_changed_at; синий цвет — когда она позже campaigns.fetched_at, а Fetch двигает
fetched_at и гасит синий. Поток снова совпал со снимком (правку откатили) — пометка снимается.
Других проверок «само по себе» (при открытии, по таймеру) нет.
"""

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.db import transaction
from app.editor.changes import changed_fields
from app.editor.store import get_campaign
from app.errors import AppError, ErrorCode
from app.keitaro import KeitaroClient
from app.models import Campaign, Stream

DELETED = "deleted"  # в Keitaro потока больше нет


def _mark(stream: Stream, changed: list[str], campaign: Campaign, now: datetime) -> None:
    if not changed:
        stream.kt_changed_at = None
    elif stream.kt_changed_at is None or stream.kt_changed_at <= campaign.fetched_at:
        stream.kt_changed_at = now  # уже помеченное после Fetch время не двигаем


def check_before_push(kt: KeitaroClient, session: Session, stream: Stream) -> None:
    """Перечитывает поток перед Push; отличается от снимка — отказ (пометка сохраняется)."""
    try:
        changed = changed_fields(stream.kt_snapshot, kt.streams.get(stream.kt_stream_id))
    except AppError as exc:
        if exc.code is not ErrorCode.KEITARO_NOT_FOUND:
            raise
        changed = [DELETED]
    campaign = get_campaign(session, stream.campaign_id)
    with transaction(session):
        _mark(stream, changed, campaign, datetime.now(UTC))
    if changed:
        raise AppError(
            ErrorCode.STREAM_CHANGED_IN_KEITARO, 409, {"stream_id": stream.id, "fields": changed}
        )
