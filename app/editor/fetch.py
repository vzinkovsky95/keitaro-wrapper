"""Fetch: тянет потоки кампании из Keitaro в нашу базу.

Правила (TASK.md):
  * опубликованное := Keitaro; доли берём как есть, даже «кривые» (46/53), не пересчитываем;
  * у НЕжёлтого потока желаемое := опубликованное (пропавший в Keitaro оффер сереет);
    у жёлтого потока черновик не трогаем;
  * поток без офферов сохраняется просто строкой со снимком, содержимое не разбираем;
  * потока в Keitaro больше нет — строка остаётся, kt_missing_at = момент, когда это увидели;
  * один и тот же оффер дважды в потоке — ошибка stream_duplicate_offers, ничего не сохраняем.
Запросы в Keitaro: потоки кампании (1 GET) и список офферов для кэша названий (1 GET).
"""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.db import transaction
from app.editor.links import parse_links, stream_is_dirty, sync_published
from app.editor.store import ensure_offer, links_of, streams_of
from app.keitaro import KeitaroClient
from app.models import Campaign, Stream


def fetch_campaign(kt: KeitaroClient, session: Session, campaign: Campaign) -> None:
    kt_streams = kt.streams.of_campaign(campaign.kt_campaign_id)
    visible_offers = kt.offers.all()
    # Разбор до записи в базу: ошибка (дубль, кривой ответ) не оставит наполовину обновлённого.
    parsed = {kt_stream["id"]: parse_links(kt_stream) for kt_stream in kt_streams}

    now = datetime.now(UTC)
    with transaction(session):
        for offer in visible_offers:
            ensure_offer(session, offer["id"], offer.get("name"), offer.get("preview_path"))

        known = {stream.kt_stream_id: stream for stream in streams_of(session, campaign)}
        for kt_stream in kt_streams:
            stream = known.pop(kt_stream["id"], None)
            if stream is None:
                stream = Stream(campaign_id=campaign.id, kt_stream_id=kt_stream["id"])
                session.add(stream)
            _update_stream(stream, kt_stream)
            session.flush()
            links = links_of(session, stream)
            sync_published(
                session, stream, links, parsed[kt_stream["id"]], mirror=not stream_is_dirty(links)
            )

        for gone in known.values():  # были у нас, в Keitaro больше нет
            if gone.kt_missing_at is None:
                gone.kt_missing_at = now
        campaign.fetched_at = now


def _update_stream(stream: Stream, kt_stream: dict[str, Any]) -> None:
    stream.name = str(kt_stream.get("name") or "")
    stream.type = str(kt_stream.get("type") or "")
    stream.position = int(kt_stream.get("position") or 0)
    stream.kt_snapshot = kt_stream
    stream.kt_missing_at = None
