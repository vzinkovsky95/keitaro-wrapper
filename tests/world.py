"""Стенд для тестов редактора: наша кампания в базе + подставной Keitaro + вызовы API.

Используется test_editor.py и test_control_read.py. Keitaro подменяет respx: в сеть ничего
не уходит.
"""

from typing import Any

import httpx
import respx
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Campaign
from tests.helpers import fixture, own_campaign

KT_ID = 5001  # id нашей кампании в Keitaro
GEO_ID, DEFAULT_ID = 2001, 2002  # id потоков в Keitaro
A, B, C, D = 18813, 1001, 1002, 1003  # офферы: A, B, C видны, D — вымышленный


def kt_link(link_id: int, offer_id: int, share: int, state: str = "active") -> dict[str, Any]:
    return {"id": link_id, "offer_id": offer_id, "state": state, "share": share}


def kt_streams(*links: dict[str, Any]) -> list[dict[str, Any]]:
    """Два потока по образцу эталона: редирект на Google и поток с офферами."""
    geo, default = fixture("streams_example.json")
    return [{**geo, "campaign_id": KT_ID}, {**default, "campaign_id": KT_ID, "offers": list(links)}]


class World:
    """Наша кампания в базе + подставной Keitaro + вызовы API редактора."""

    def __init__(self, api: TestClient, kt: respx.MockRouter, campaign: Campaign, session: Session):
        self.api, self.kt, self.campaign, self.session = api, kt, campaign, session
        self.streams = kt.get(f"/campaigns/{KT_ID}/streams")
        kt.get("/offers").respond(200, json=fixture("offers.json"))
        # страж записи: чей поток и чья кампания
        self.default_stream = kt.get(f"/streams/{DEFAULT_ID}")
        self.default_stream.respond(200, json={"id": DEFAULT_ID, "campaign_id": KT_ID})
        kt.get(f"/streams/{GEO_ID}").respond(200, json={"id": GEO_ID, "campaign_id": KT_ID})
        self.guard = kt.get(f"/campaigns/{KT_ID}").respond(200, json=own_campaign(KT_ID))
        self.put = kt.put(f"/streams/{DEFAULT_ID}")
        for offer_id in (A, B, C):  # проверка оффера по id при Add
            kt.get(f"/offers/{offer_id}").respond(
                200, json=next(o for o in fixture("offers.json") if o["id"] == offer_id)
            )

    def fetch(
        self, *links: dict[str, Any], streams: list[dict[str, Any]] | None = None
    ) -> dict[str, Any]:
        self.keitaro_streams = streams if streams is not None else kt_streams(*links)
        self.streams.respond(200, json=self.keitaro_streams)
        response = self.api.post(f"/api/campaigns/{self.campaign.id}/fetch")
        assert response.status_code == 200, response.text
        self.snapshot_of_default()  # Keitaro дальше отвечает по потоку так же, как при Fetch
        return response.json()

    def snapshot_of_default(self) -> dict[str, Any] | None:
        """Поток с офферами в том виде, в каком его видел последний Fetch (None — потока нет)."""
        found = next((s for s in self.keitaro_streams if s["id"] == DEFAULT_ID), None)
        if found is not None:
            self.default_stream.respond(200, json=found)
        return found

    def keitaro_answers_after_push(self, kt_stream: dict[str, Any]) -> None:
        """GET потока идёт трижды: контрольное чтение, страж (чей поток) — оба видят то же, что
        Fetch, — и перечитывание после PUT (новое состояние)."""
        before = self.snapshot_of_default()
        self.default_stream.side_effect = [
            httpx.Response(200, json=before),
            httpx.Response(200, json=before),
            httpx.Response(200, json=kt_stream),
        ]

    def state(self) -> dict[str, Any]:
        return self.api.get(f"/api/campaigns/{self.campaign.id}").json()

    def stream(self, kt_stream_id: int = DEFAULT_ID) -> dict[str, Any]:
        return next(s for s in self.state()["streams"] if s["kt_stream_id"] == kt_stream_id)

    def sid(self) -> int:
        return self.stream()["id"]

    def link(self, offer_id: int) -> dict[str, Any]:
        return next(o for o in self.stream()["offers"] if o["offer_id"] == offer_id)

    def shares(self) -> dict[int, int]:
        return {o["offer_id"]: o["share"] for o in self.stream()["offers"]}

    def add(self, offer_id: int) -> httpx.Response:
        return self.api.post(f"/api/streams/{self.sid()}/offers", json={"offer_id": offer_id})

    def remove(self, offer_id: int) -> httpx.Response:
        return self.api.post(f"/api/stream-offers/{self.link(offer_id)['id']}/remove")

    def bring_back(self, offer_id: int) -> httpx.Response:
        return self.api.post(f"/api/stream-offers/{self.link(offer_id)['id']}/bring-back")

    def pin(self, offer_id: int, pinned: bool = True, share: int | None = None) -> httpx.Response:
        return self.api.put(
            f"/api/stream-offers/{self.link(offer_id)['id']}/pin",
            json={"pinned": pinned, "share": share},
        )

    def push(self) -> httpx.Response:
        return self.api.post(f"/api/streams/{self.sid()}/push")

    def cancel(self) -> httpx.Response:
        return self.api.post(f"/api/streams/{self.sid()}/cancel")


def error_code(response: httpx.Response) -> str:
    return response.json()["error"]["code"]
