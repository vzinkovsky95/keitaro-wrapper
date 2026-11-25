"""Справочники Keitaro для выпадающих списков: домены, группы кампаний, источники трафика.

Только чтение: группы, источники и домены общие для всех, менять их нельзя.
Меняются они редко, поэтому держатся в памяти dictionaries_cache_ttl секунд.
"""

from typing import Any

from app.keitaro.cache import Cached
from app.keitaro.http import KeitaroHttp


class Dictionaries:
    def __init__(self, http: KeitaroHttp, cache_ttl: float):
        self._domains = Cached(cache_ttl, lambda: http.get_list("/domains"))
        self._traffic_sources = Cached(cache_ttl, lambda: http.get_list("/traffic_sources"))
        self._campaign_groups = Cached(
            cache_ttl, lambda: http.get_list("/groups", {"type": "campaigns"})
        )

    def domains(self) -> list[dict[str, Any]]:
        return self._domains.get()

    def traffic_sources(self) -> list[dict[str, Any]]:
        return self._traffic_sources.get()

    def campaign_groups(self) -> list[dict[str, Any]]:
        return self._campaign_groups.get()
