"""Проверка оффера по id перед добавлением (правило боевое, не под песочницу).

200 в Keitaro — можно; 403 («у роли нет доступа») — отказ offer_forbidden; 404 — отказ
offer_not_found. Обёртка не помогает обойти права: то, что Keitaro принимает любой id, —
слабость Keitaro, а не наша возможность. Используется создаватором, редактором и формой.
"""

from typing import Any

from app.errors import AppError, ErrorCode
from app.keitaro import KeitaroClient
from app.keitaro.offers import OfferAccess


def ensure_offer_addable(kt: KeitaroClient, offer_id: int) -> dict[str, Any]:
    """Возвращает оффер из Keitaro или бросает отказ."""
    lookup = kt.offers.get(offer_id)
    if lookup.access is OfferAccess.MISSING:
        raise AppError(ErrorCode.OFFER_NOT_FOUND, 404, {"offer_id": offer_id})
    if lookup.access is OfferAccess.FORBIDDEN:
        raise AppError(ErrorCode.OFFER_FORBIDDEN, 403, {"offer_id": offer_id})
    return lookup.offer
