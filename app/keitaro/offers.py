"""Офферы Keitaro — только чтение (создавать офферы вне задания).

get() различает три случая для оффера по id: 200 — виден, 403 — существует, но скрыт от
роли, 404 — такого нет. Это ответ, а не ошибка.

all() — весь список офферов, он большой (~100 КБ), поэтому держится в памяти offers_cache_ttl
секунд: автокомплит фильтрует его у себя, а не ходит в Keitaro на каждую паузу набора.
Раньше срока список перечитывается, только если нужен id, которого в нём нет (Fetch увидел
новый оффер). Ошибки не запоминаются.
"""

import threading
import time
from collections.abc import Collection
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
    def __init__(self, http: KeitaroHttp, cache_ttl: float):
        self._http = http
        self._ttl = cache_ttl
        self._cached: list[dict[str, Any]] = []
        self._expires_at: float | None = None
        self._lock = threading.Lock()  # два одновременных поиска — всё равно один GET

    def all(self, required_ids: Collection[int] = ()) -> list[dict[str, Any]]:
        with self._lock:
            now = time.monotonic()
            if (
                self._expires_at is None
                or now >= self._expires_at
                or not {offer["id"] for offer in self._cached}.issuperset(required_ids)
            ):
                self._cached = self._http.get_list("/offers")
                self._expires_at = now + self._ttl
            return self._cached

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
