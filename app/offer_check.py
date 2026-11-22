"""Проверка оффера по id перед добавлением (правило боевое, не под песочницу).

200 в Keitaro — можно; 403 («у роли нет доступа») — отказ offer_forbidden, пока не включён
флаг ALLOW_FORBIDDEN_OFFERS; 404 — отказ offer_not_found всегда. Обёртка не помогает обойти
права: то, что Keitaro принимает любой id, — слабость Keitaro, а не наша возможность.
Используется создавателем и (с итерации 5) редактором.
"""

from app.errors import AppError, ErrorCode
from app.keitaro import KeitaroClient
from app.keitaro.offers import OfferAccess, OfferLookup


def ensure_offer_addable(kt: KeitaroClient, offer_id: int, allow_forbidden: bool) -> OfferLookup:
    lookup = kt.offers.get(offer_id)
    if lookup.access is OfferAccess.MISSING:
        raise AppError(ErrorCode.OFFER_NOT_FOUND, 404, {"offer_id": offer_id})
    if lookup.access is OfferAccess.FORBIDDEN and not allow_forbidden:
        raise AppError(ErrorCode.OFFER_FORBIDDEN, 403, {"offer_id": offer_id})
    return lookup
