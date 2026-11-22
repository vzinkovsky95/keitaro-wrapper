"""Операции редактора над черновиком («желаемое»): Add, Remove, Bring back, Pin, Cancel.

Все они меняют только нашу базу — в Keitaro ничего не уходит (кроме проверки оффера по id).
Поток после них становится жёлтым, если желаемое разошлось с опубликованным.
Push (отправка в Keitaro) — в push.py. Любая ошибка откатывает операцию целиком.
"""

from sqlalchemy.orm import Session

from app.config import Settings
from app.db import transaction
from app.editor.links import mirror_published, recalc
from app.editor.store import ensure_offer, get_link, get_stream, links_of
from app.errors import AppError, ErrorCode
from app.keitaro import KeitaroClient
from app.models import Stream, StreamOffer
from app.offer_check import ensure_offer_addable
from app.weights import TOTAL


def is_editable(stream: Stream) -> bool:
    """Офферы есть у потоков со схемой landings; у редиректов и «действий» содержимое не трогаем."""
    return stream.kt_snapshot.get("schema") == "landings"


def _require_live(stream: Stream) -> None:
    if stream.kt_missing_at is not None:
        raise AppError(ErrorCode.STREAM_MISSING_IN_KEITARO, 409, {"stream_id": stream.id})


def require_editable(stream: Stream) -> None:
    _require_live(stream)
    if not is_editable(stream):
        raise AppError(ErrorCode.STREAM_NOT_EDITABLE, 409, {"stream_id": stream.id})


def add_offer(
    kt: KeitaroClient, session: Session, settings: Settings, stream_id: int, offer_id: int
) -> Stream:
    stream = get_stream(session, stream_id)
    require_editable(stream)
    lookup = ensure_offer_addable(kt, offer_id, settings.allow_forbidden_offers)  # 1 GET
    with transaction(session):
        offer = lookup.offer or {}
        ensure_offer(session, offer_id, offer.get("name"), offer.get("preview_path"))
        links = links_of(session, stream)
        link = next((item for item in links if item.kt_offer_id == offer_id), None)
        if link is not None and link.desired_active:
            raise AppError(ErrorCode.OFFER_ALREADY_ACTIVE, 409, {"link_id": link.id})
        if link is None:  # убранный оффер возвращаем той же строкой, новый — добавляем
            link = StreamOffer(
                stream_id=stream.id, kt_offer_id=offer_id, desired_active=True, desired_share=0
            )
            session.add(link)
            links.append(link)
            session.flush()
        link.desired_active, link.pinned, link.desired_share = True, False, 0
        recalc(links)
    return stream


def remove_offer(session: Session, link_id: int) -> Stream:
    link = get_link(session, link_id)
    stream = get_stream(session, link.stream_id)
    _require_live(stream)
    if not link.desired_active:
        raise AppError(ErrorCode.OFFER_NOT_ACTIVE, 409, {"link_id": link.id})
    with transaction(session):
        link.desired_active, link.pinned, link.desired_share = False, False, 0
        recalc(links_of(session, stream))
    return stream


def bring_back(kt: KeitaroClient, session: Session, settings: Settings, link_id: int) -> Stream:
    link = get_link(session, link_id)
    stream = get_stream(session, link.stream_id)
    _require_live(stream)
    if link.desired_active:
        raise AppError(ErrorCode.OFFER_ALREADY_ACTIVE, 409, {"link_id": link.id})
    ensure_offer_addable(
        kt, link.kt_offer_id, settings.allow_forbidden_offers
    )  # то же правило, что при Add
    with transaction(session):
        link.desired_active, link.pinned, link.desired_share = True, False, 0
        recalc(links_of(session, stream))
    return stream


def set_pin(session: Session, link_id: int, pinned: bool, share: int | None) -> Stream:
    """pinned=True [+ share] — закрепить (с новой долей, если передана); pinned=False — открепить.
    Ручной ввод доли — это закрепление с этим значением."""
    link = get_link(session, link_id)
    stream = get_stream(session, link.stream_id)
    _require_live(stream)
    if not link.desired_active:
        raise AppError(ErrorCode.OFFER_NOT_ACTIVE, 409, {"link_id": link.id})
    if share is not None and not 0 <= share <= TOTAL:
        raise AppError(ErrorCode.SHARE_INVALID, 422, {"share": share})
    with transaction(session):
        link.pinned = pinned
        if pinned and share is not None:
            link.desired_share = share
        recalc(links_of(session, stream))
    return stream


def recalculate(session: Session, stream_id: int) -> Stream:
    """Явный пересчёт долей потока (кнопка «Recalculate shares»): закреплённые остаются,
    остальные активные делят остаток поровну. Нужен, когда после Fetch доли «кривые» (46/53)
    и Push отказывает с shares_sum_not_100."""
    stream = get_stream(session, stream_id)
    require_editable(stream)
    with transaction(session):
        recalc(links_of(session, stream))
    return stream


def cancel(session: Session, stream_id: int) -> Stream:
    """Откат неопубликованного: желаемое := опубликованное.

    Строки, которых в Keitaro никогда не было (добавили и не отправили), удаляются.
    Строки «когда-то были в Keitaro» (kt_link_id есть) остаются серыми в архиве.
    Активный закреплённый оффер остаётся закреплённым на опубликованной доле.
    """
    stream = get_stream(session, stream_id)
    _require_live(stream)
    with transaction(session):
        for link in links_of(session, stream):
            if link.published_state is None and link.kt_link_id is None:
                session.delete(link)
            else:
                mirror_published(link)
    return stream
