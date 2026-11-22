"""Потоки Keitaro. Чтение свободное; запись — только через стража (владелец — кампания потока)."""

from typing import Any

from app.keitaro.guard import ResourceType, WriteGuard
from app.keitaro.http import KeitaroHttp


class Streams:
    def __init__(self, http: KeitaroHttp, guard: WriteGuard):
        self._http = http
        self._guard = guard

    def of_campaign(self, campaign_id: int) -> list[dict[str, Any]]:
        return self._http.get_list(f"/campaigns/{campaign_id}/streams")

    def get(self, stream_id: int) -> dict[str, Any]:
        return self._http.get_object(f"/streams/{stream_id}")

    def create(self, body: dict[str, Any]) -> dict[str, Any]:
        self._guard.check(ResourceType.STREAM, body=body)
        return self._http.json(self._http.request("POST", "/streams", json=body))

    def update(self, stream_id: int, body: dict[str, Any]) -> dict[str, Any]:
        self._guard.check(ResourceType.STREAM, existing_id=stream_id, body=body)
        return self._http.json(self._http.request("PUT", f"/streams/{stream_id}", json=body))
