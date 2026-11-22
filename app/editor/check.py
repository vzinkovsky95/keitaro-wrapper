"""Контрольное чтение: не изменили ли поток в Keitaro с последнего Fetch/Push.

Два места:
  * перед Push (check_before_push) — GET потока; отличается от снимка → отказ
    stream_changed_in_keitaro, PUT не уходит, чужая правка не затёрта;
  * при открытии редактора (check_campaign) — ОДИН GET потоков кампании на все потоки
    (дешевле, чем по GET на каждый); отличающиеся потоки помечаются (kt_changed_at),
    но не обновляются сами — человек нажимает Fetch.
Сравниваются только значимые поля (changes.py). Пометка пишется в streams.kt_changed_at;
синий цвет — когда она позже campaigns.fetched_at, а Fetch двигает fetched_at и гасит синий.
Совпало снова (кто-то откатил правку) — пометка снимается.
"""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.db import transaction
from app.editor.changes import changed_fields
from app.editor.store import get_campaign, streams_of
from app.errors import AppError, ErrorCode
from app.keitaro import KeitaroClient
from app.models import Campaign, Stream

DELETED = "deleted"  # в Keitaro потока больше нет


def _mark(stream: Stream, changed: list[str], campaign: Campaign, now: datetime) -> None:
    if not changed:
        stream.kt_changed_at = None
    elif stream.kt_changed_at is None or stream.kt_changed_at <= campaign.fetched_at:
        stream.kt_changed_at = now  # уже помеченное после Fetch время не двигаем


def check_campaign(kt: KeitaroClient, session: Session, campaign: Campaign) -> None:
    """Сверяет все известные потоки кампании с Keitaro одним запросом."""
    fresh_by_id: dict[int, dict[str, Any]] = {
        s["id"]: s for s in kt.streams.of_campaign(campaign.kt_campaign_id)
    }
    now = datetime.now(UTC)
    with transaction(session):
        for stream in streams_of(session, campaign):
            if stream.kt_missing_at is not None:
                continue  # о пропаже уже известно, ждём только Fetch
            fresh = fresh_by_id.get(stream.kt_stream_id)
            changed = [DELETED] if fresh is None else changed_fields(stream.kt_snapshot, fresh)
            _mark(stream, changed, campaign, now)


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
