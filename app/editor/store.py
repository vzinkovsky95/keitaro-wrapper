"""Загрузчики объектов редактора из нашей базы (с ошибками «не найдено»)."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import AppError, ErrorCode
from app.models import Campaign, Offer, Stream, StreamOffer


def get_campaign(session: Session, campaign_id: int) -> Campaign:
    campaign = session.get(Campaign, campaign_id)
    if campaign is None:
        raise AppError(ErrorCode.CAMPAIGN_NOT_FOUND, 404, {"campaign_id": campaign_id})
    return campaign


def get_stream(session: Session, stream_id: int) -> Stream:
    stream = session.get(Stream, stream_id)
    if stream is None:
        raise AppError(ErrorCode.STREAM_NOT_FOUND, 404, {"stream_id": stream_id})
    return stream


def get_link(session: Session, link_id: int) -> StreamOffer:
    link = session.get(StreamOffer, link_id)
    if link is None:
        raise AppError(ErrorCode.STREAM_OFFER_NOT_FOUND, 404, {"link_id": link_id})
    return link


def streams_of(session: Session, campaign: Campaign) -> list[Stream]:
    query = select(Stream).where(Stream.campaign_id == campaign.id)
    return list(session.scalars(query.order_by(Stream.position, Stream.id)))


def links_of(session: Session, stream: Stream) -> list[StreamOffer]:
    """Связки потока в порядке добавления (по id) — в этом порядке раздаётся остаток доли."""
    query = select(StreamOffer).where(StreamOffer.stream_id == stream.id)
    return list(session.scalars(query.order_by(StreamOffer.id)))


def ensure_offer(
    session: Session, offer_id: int, name: str | None = None, preview_path: str | None = None
) -> Offer:
    """Строка кэша оффера. Известное название/превью пустым не затираем."""
    offer = session.get(Offer, offer_id)
    if offer is None:
        offer = Offer(kt_offer_id=offer_id, name=name, preview_path=preview_path)
        session.add(offer)
        session.flush()
        return offer
    if name is not None:
        offer.name = name
    if preview_path is not None:
        offer.preview_path = preview_path
    return offer
