"""Кампании Keitaro. Чтение свободное; запись — только через стража.

delete() в Keitaro переносит кампанию в архив, насовсем её не стирает.
"""

from typing import Any

from app.keitaro.guard import ResourceType, WriteGuard
from app.keitaro.http import KeitaroHttp


class Campaigns:
    def __init__(self, http: KeitaroHttp, guard: WriteGuard):
        self._http = http
        self._guard = guard

    def page(self, offset: int, limit: int) -> list[dict[str, Any]]:
        return self._http.get_list("/campaigns", {"offset": offset, "limit": limit})

    def get(self, campaign_id: int) -> dict[str, Any]:
        return self._http.get_object(f"/campaigns/{campaign_id}")

    def create(self, body: dict[str, Any]) -> dict[str, Any]:
        self._guard.check(ResourceType.CAMPAIGN, body=body)
        return self._http.json(self._http.request("POST", "/campaigns", json=body))

    def delete(self, campaign_id: int) -> None:
        self._guard.check(ResourceType.CAMPAIGN, existing_id=campaign_id)
        self._http.request("DELETE", f"/campaigns/{campaign_id}")
