"""Fetch: тянет потоки кампании из Keitaro в нашу базу.

Правила:
  * опубликованное := Keitaro; доли берём как есть, даже «кривые» (46/53), не пересчитываем;
  * Keitaro главнее обёртки. У потока без черновика желаемое := опубликованное (пропавший в
    Keitaro оффер сереет). У жёлтого потока черновик остаётся, только пока офферы потока в
    Keitaro не меняли; поменяли (состав, доли, вкл/выкл) — черновик сброшен, как при Cancel, а
    id потока возвращается в списке discarded, чтобы экран об этом сказал. Иначе следующий
    Push молча затёр бы правку, которую человек сделал в админке;
  * поток без офферов сохраняется просто строкой со снимком, содержимое не разбираем;
  * потока в Keitaro больше нет — строка остаётся, kt_missing_at = момент, когда это увидели;
  * один и тот же оффер дважды в потоке — ошибка stream_duplicate_offers, ничего не сохраняем;
  * пин снимается, если долю закреплённого оффера изменили в Keitaro (см. mirror_published).
Запросы в Keitaro: потоки кампании (1 GET) и, только если список офферов в памяти устарел
или в нём нет какого-то оффера из потоков, список офферов для названий (ещё 1 GET).

first_fetch — тот же Fetch для только что заведённой кампании (создаватор, импорт): сбой не
отменяет кампанию, а возвращается кодом.
"""

import logging
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.db import transaction
from app.editor.changes import changed_fields
from app.editor.links import discard_draft, parse_links, stream_is_dirty, sync_published
from app.editor.store import ensure_offer, links_of, streams_of
from app.errors import AppError, ErrorCode
from app.keitaro import KeitaroClient
from app.models import Campaign, Stream

logger = logging.getLogger(__name__)


def fetch_campaign(kt: KeitaroClient, session: Session, campaign: Campaign) -> list[int]:
    """Возвращает id наших потоков, у которых черновик сброшен из-за правки в Keitaro."""
    # Время берём ДО чтения: сигнал, пришедший пока мы читаем, должен остаться «новее» Fetch.
    started = datetime.now(UTC)
    kt_streams = kt.streams.of_campaign(campaign.kt_campaign_id)
    # Разбор до записи в базу: ошибка (дубль, кривой ответ) не оставит наполовину обновлённого.
    parsed = {kt_stream["id"]: parse_links(kt_stream) for kt_stream in kt_streams}
    used_offers = {offer_id for links in parsed.values() for _, offer_id, _, _ in links}
    visible_offers = kt.offers.all(used_offers)

    with transaction(session):
        for offer in visible_offers:
            ensure_offer(session, offer["id"], offer.get("name"), offer.get("preview_path"))

        discarded: list[int] = []
        known = {stream.kt_stream_id: stream for stream in streams_of(session, campaign)}
        for kt_stream in kt_streams:
            stream = known.pop(kt_stream["id"], None)
            if stream is None:
                stream = Stream(campaign_id=campaign.id, kt_stream_id=kt_stream["id"])
                session.add(stream)
            offers_changed = bool(stream.kt_snapshot) and "offers" in changed_fields(
                stream.kt_snapshot, kt_stream
            )
            _update_stream(stream, kt_stream)
            session.flush()
            links = links_of(session, stream)
            dirty = stream_is_dirty(links)
            sync_published(session, stream, links, parsed[kt_stream["id"]], mirror=not dirty)
            if dirty and offers_changed:
                discard_draft(session, links)
                discarded.append(stream.id)
                logger.info("draft discarded stream=%s: offers changed in Keitaro", stream.id)

        for gone in known.values():  # были у нас, в Keitaro больше нет
            if gone.kt_missing_at is None:
                gone.kt_missing_at = started
        campaign.fetched_at = started
    return discarded


def first_fetch(kt: KeitaroClient, session: Session, campaign: Campaign) -> str | None:
    """Обычный Fetch сразу после заведения кампании. None — всё загружено, иначе код ошибки:
    кампания остаётся (fetched_at пуст), потоки подтянет кнопка Fetch."""
    try:
        fetch_campaign(kt, session, campaign)
    except AppError as exc:
        logger.warning("first fetch failed campaign=%s code=%s", campaign.id, exc.code.value)
        return exc.code.value
    except Exception:  # кампания уже есть: ответ «ошибка сервера» здесь только запутал бы
        session.rollback()
        logger.exception("first fetch failed campaign=%s", campaign.id)
        return ErrorCode.INTERNAL_ERROR.value
    return None


def _update_stream(stream: Stream, kt_stream: dict[str, Any]) -> None:
    stream.name = str(kt_stream.get("name") or "")
    stream.type = str(kt_stream.get("type") or "")
    stream.position = int(kt_stream.get("position") or 0)
    stream.kt_snapshot = kt_stream
    stream.kt_missing_at = None
