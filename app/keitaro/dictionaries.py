"""Справочники Keitaro для выпадающих списков: домены, группы кампаний, источники трафика.

Только чтение: группы, источники и домены общие для всех, менять их нельзя.
"""

from typing import Any

from app.keitaro.http import KeitaroHttp


class Dictionaries:
    def __init__(self, http: KeitaroHttp):
        self._http = http

    def domains(self) -> list[dict[str, Any]]:
        return self._http.get_list("/domains")

    def traffic_sources(self) -> list[dict[str, Any]]:
        return self._http.get_list("/traffic_sources")

    def campaign_groups(self) -> list[dict[str, Any]]:
        return self._http.get_list("/groups", {"type": "campaigns"})
