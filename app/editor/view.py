"""Что отдаём фронту: кампания с потоками, связками, цветами и подсказками.

Всё вычисляемое (цвет потока, предупреждения, можно ли отправить) считается здесь на лету
из полей базы — в базе оно не хранится.
"""

from typing import Any
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.editor.links import ensure_can_push, halves, stream_is_dirty, weight_items
from app.editor.ops import is_editable
from app.editor.store import links_of, streams_of
from app.errors import AppError, ErrorCode
from app.models import Campaign, Offer, Stream, StreamOffer
from app.states import has_unfetched_changes, link_is_dirty, stream_color
from app.weights import distribute


def campaign_admin_url(settings: Settings, kt_campaign_id: int) -> str:
    """Адрес кампании в админке Keitaro (кнопка «View in KT»)."""
    return f"{settings.keitaro_admin_url}/#!/campaign/{kt_campaign_id}/main"


def _site_origin(admin_url: str) -> str:
    parsed = urlparse(admin_url)
    return f"{parsed.scheme}://{parsed.netloc}"


def campaign_summary(campaign: Campaign, settings: Settings) -> dict[str, Any]:
    return {
        "id": campaign.id,
        "kt_campaign_id": campaign.kt_campaign_id,
        "name": campaign.name,
        "fetched_at": campaign.fetched_at.isoformat() if campaign.fetched_at else None,
        "admin_url": campaign_admin_url(settings, campaign.kt_campaign_id),
    }


def campaign_list(session: Session, settings: Settings) -> list[dict[str, Any]]:
    query = select(Campaign).order_by(Campaign.id.desc())
    return [campaign_summary(campaign, settings) for campaign in session.scalars(query)]


def _offer_view(link: StreamOffer, offer: Offer, origin: str) -> dict[str, Any]:
    return {
        "id": link.id,
        "offer_id": link.kt_offer_id,
        "name": offer.name,  # None — названия нет (скрыт или удалён): фронт скажет об этом
        "preview_url": f"{origin}{offer.preview_path}" if offer.preview_path else None,
        "active": link.desired_active,
        "share": link.desired_share,
        "pinned": link.pinned,
        "published": link.published_state is not None,
        "published_share": link.published_share,
        "dirty": link_is_dirty(halves(link)),
    }


def stream_view(session: Session, stream: Stream, settings: Settings) -> dict[str, Any]:
    links = links_of(session, stream)
    fetched_at = session.get(Campaign, stream.campaign_id).fetched_at
    changed_in_keitaro = has_unfetched_changes(stream.kt_changed_at, fetched_at)
    offers = {o.kt_offer_id: o for o in session.scalars(select(Offer))}
    origin = _site_origin(settings.keitaro_admin_url)

    warnings: list[str] = []
    try:
        warnings = [w.value for w in distribute(weight_items(links)).warnings]
    except AppError:  # пины > 100 в базе не бывают после наших операций; не ломаем показ
        pass
    push_error: str | None = None
    try:
        ensure_can_push(links)
    except AppError as exc:
        push_error = exc.code.value

    # Конфликт или чужая правка: сначала Fetch (черновик при этом сохранится).
    if changed_in_keitaro:
        push_error = ErrorCode.STREAM_CHANGED_IN_KEITARO.value
    dirty = stream_is_dirty(links)
    editable = is_editable(stream)
    missing = stream.kt_missing_at is not None
    return {
        "id": stream.id,
        "kt_stream_id": stream.kt_stream_id,
        "name": stream.name,
        "type": stream.type,
        "position": stream.position,
        "missing": missing,
        "editable": editable and not missing,
        "color": stream_color(
            [halves(link) for link in links],
            kt_changed_at=stream.kt_changed_at,
            fetched_at=fetched_at,
        ).value,
        "changed_in_keitaro": changed_in_keitaro,
        "can_push": dirty and editable and not missing and push_error is None,
        "push_error": push_error,
        "warnings": warnings,
        "offers": [_offer_view(link, offers[link.kt_offer_id], origin) for link in links],
    }


def campaign_view(session: Session, campaign: Campaign, settings: Settings) -> dict[str, Any]:
    return {
        "campaign": campaign_summary(campaign, settings),
        "streams": [stream_view(session, s, settings) for s in streams_of(session, campaign)],
    }
