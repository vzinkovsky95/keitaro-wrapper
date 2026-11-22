"""Офферы Keitaro — только чтение (создавать офферы вне задания).

get() различает три случая для оффера по id, потому что роль песочницы видит один оффер:
200 — виден, 403 — существует, но скрыт от роли, 404 — такого нет. Это ответ, а не ошибка.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from app.errors import AppError, ErrorCode
from app.keitaro.http import KeitaroHttp


class OfferAccess(StrEnum):
    VISIBLE = "visible"
    FORBIDDEN = "forbidden"
    MISSING = "missing"


@dataclass(frozen=True)
class OfferLookup:
    access: OfferAccess
    offer: dict[str, Any] | None  # данные оффера только при VISIBLE


class Offers:
    def __init__(self, http: KeitaroHttp):
        self._http = http

    def all(self) -> list[dict[str, Any]]:
        return self._http.get_list("/offers")

    def get(self, offer_id: int) -> OfferLookup:
        try:
            offer = self._http.get_object(f"/offers/{offer_id}")
        except AppError as exc:
            if exc.code is ErrorCode.KEITARO_FORBIDDEN:
                return OfferLookup(OfferAccess.FORBIDDEN, None)
            if exc.code is ErrorCode.KEITARO_NOT_FOUND:
                return OfferLookup(OfferAccess.MISSING, None)
            raise
        return OfferLookup(OfferAccess.VISIBLE, offer)
