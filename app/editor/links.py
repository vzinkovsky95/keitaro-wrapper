"""Общие операции над связками потока: пересчёт долей и подтягивание «опубликованного».

display_order — порядок офферов потока, один для показа, пересчёта долей и Push.
recalc — пересчёт желаемых долей после НАШЕЙ операции (Add/Remove/Bring back/Pin).
sync_published — запись того, что сейчас в Keitaro, в «опубликованную» половину
(при Fetch и после Push). Сам Fetch доли не пересчитывает: доли из Keitaro берём как есть.
"""

from typing import Any

from sqlalchemy.orm import Session

from app.editor.store import ensure_offer
from app.errors import AppError, ErrorCode
from app.models import Stream, StreamOffer
from app.states import LinkHalves, link_is_dirty
from app.weights import WeightItem, WeightsResult, distribute, ensure_pushable, ensure_shares_sum

SHARE_MAX = 100


def halves(link: StreamOffer) -> LinkHalves:
    return LinkHalves(
        published_state=link.published_state,
        published_share=link.published_share,
        desired_active=link.desired_active,
        desired_share=link.desired_share,
    )


def weight_items(links: list[StreamOffer]) -> list[WeightItem]:
    return [
        WeightItem(
            key=link.id, active=link.desired_active, pinned=link.pinned, share=link.desired_share
        )
        for link in links
    ]


def display_order(snapshot: dict[str, Any], links: list[StreamOffer]) -> list[StreamOffer]:
    """Активные — в порядке Keitaro (как в снимке последнего Fetch/Push); добавленные у нас и
    ещё не отправленные — следом, в порядке добавления (по id); убранные — в конце."""
    in_keitaro = {
        raw.get("offer_id"): index
        for index, raw in enumerate(snapshot.get("offers") or [])
        if isinstance(raw, dict)
    }

    def place(link: StreamOffer) -> tuple[int, int]:
        if not link.desired_active:
            return 2, link.id
        if link.kt_offer_id in in_keitaro:
            return 0, in_keitaro[link.kt_offer_id]
        return 1, link.id

    return sorted(links, key=place)


def recalc(stream: Stream, links: list[StreamOffer]) -> WeightsResult:
    """Пересчитывает желаемые доли. Убранные получают 0 и теряют пин (Remove снимает пин).
    Остаток от деления достаётся первым в порядке display_order."""
    for link in links:
        if not link.desired_active:
            link.pinned = False
            link.desired_share = 0
    # может отказать: pins_exceed_100
    result = distribute(weight_items(display_order(stream.kt_snapshot, links)))
    for link in links:
        link.desired_share = result.shares[link.id]
    return result


def ensure_can_push(links: list[StreamOffer]) -> None:
    """Все условия отправки: пины не ломают сумму и доли активных дают ровно 100."""
    items = weight_items(links)
    ensure_pushable(items)
    ensure_shares_sum(items)


def stream_is_dirty(links: list[StreamOffer]) -> bool:
    return any(link_is_dirty(halves(link)) for link in links)


def mirror_published(link: StreamOffer) -> None:
    """желаемое := опубликованное (Keitaro-связка disabled или отсутствующая = убрана у нас).
    Так делают Fetch и Cancel. Пин остаётся, только если доля от этого не меняется: иначе
    закреплённым оказалось бы значение, которое никто не закреплял."""
    active = link.published_state == "active"
    share = link.published_share if active and link.published_share is not None else 0
    if not active or share != link.desired_share:
        link.pinned = False
    link.desired_active = active
    link.desired_share = share


def discard_draft(session: Session, links: list[StreamOffer]) -> None:
    """Сброс неопубликованного: желаемое := опубликованное. Так делают Cancel и Fetch, когда
    офферы потока изменили в Keitaro. Строки, которых в Keitaro никогда не было (добавили и не
    отправили), удаляются; строки «когда-то были в Keitaro» (kt_link_id есть) остаются серыми."""
    for link in list(links):
        if link.published_state is None and link.kt_link_id is None:
            session.delete(link)
            links.remove(link)
        else:
            mirror_published(link)
    session.flush()


def _parsed(raw: Any, path: str) -> tuple[int, int, str, int]:
    """(id связки, id оффера, state, share) из элемента offers потока Keitaro."""
    if not isinstance(raw, dict):
        raise AppError(ErrorCode.KEITARO_BAD_RESPONSE, 502, {"path": path})
    link_id, offer_id, state, share = (raw.get(k) for k in ("id", "offer_id", "state", "share"))
    valid = (
        isinstance(link_id, int)
        and isinstance(offer_id, int)
        and state in ("active", "disabled")
        and isinstance(share, int)
        and 0 <= share <= SHARE_MAX
    )
    if not valid:
        raise AppError(ErrorCode.KEITARO_BAD_RESPONSE, 502, {"path": path})
    return link_id, offer_id, state, share


def parse_links(kt_stream: dict[str, Any]) -> list[tuple[int, int, str, int]]:
    """Разбирает связки потока Keitaro; оффер дважды в одном потоке — ошибка с кодом."""
    path = f"/streams/{kt_stream.get('id')}"
    parsed = [_parsed(raw, path) for raw in (kt_stream.get("offers") or [])]
    seen: set[int] = set()
    duplicates: set[int] = set()
    for _, offer_id, _, _ in parsed:
        if offer_id in seen:
            duplicates.add(offer_id)
        seen.add(offer_id)
    if duplicates:
        raise AppError(
            ErrorCode.STREAM_DUPLICATE_OFFERS,
            409,
            {"kt_stream_id": kt_stream.get("id"), "offer_ids": sorted(duplicates)},
        )
    return parsed


def sync_published(
    session: Session,
    stream: Stream,
    links: list[StreamOffer],
    parsed: list[tuple[int, int, str, int]],
    *,
    mirror: bool,
) -> None:
    """Записывает состояние потока из Keitaro в опубликованную половину связок.

    mirror=True — ещё и желаемое := опубликованное (так делает Fetch у потока без черновика); пин
    при этом снимается, если доля меняется (см. mirror_published).
    Новая в Keitaro связка всегда заводится с желаемым = опубликованному: чужой оффер
    не должен выглядеть как «наш, который надо убрать».
    kt_link_id у пропавшей связки сохраняется: по нему видно, что оффер когда-то был в Keitaro
    (Cancel удаляет только никогда не публиковавшиеся строки).
    """
    by_offer = {link.kt_offer_id: link for link in links}
    in_keitaro: set[int] = set()
    for link_id, offer_id, state, share in parsed:
        in_keitaro.add(offer_id)
        ensure_offer(session, offer_id)
        link = by_offer.get(offer_id)
        is_new = link is None
        if link is None:
            link = StreamOffer(
                stream_id=stream.id, kt_offer_id=offer_id, desired_active=False, desired_share=0
            )
            session.add(link)
            links.append(link)
            by_offer[offer_id] = link
        link.kt_link_id = link_id
        link.published_state = state
        link.published_share = share
        if mirror or is_new:
            mirror_published(link)
    for link in links:
        if link.kt_offer_id not in in_keitaro:
            link.published_state = None
            link.published_share = None
            if mirror:
                mirror_published(link)
    session.flush()
