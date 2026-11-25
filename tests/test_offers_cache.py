"""Списки из Keitaro в памяти (офферы и справочники): один GET на TTL; офферы перечитываются
ещё и по незнакомому id."""

from collections.abc import Iterator

import pytest
import respx
from fastapi.testclient import TestClient

from app.keitaro import cache as cache_module
from tests.helpers import fixture
from tests.world import A, World, kt_link


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[float]]:
    """Подменные часы кэша: тест сам двигает время."""
    now = [1000.0]
    monkeypatch.setattr(cache_module.time, "monotonic", lambda: now[0])
    yield now


def test_typing_does_not_reload_the_catalog_until_ttl(
    api: TestClient, kt: respx.MockRouter, clock: list[float]
) -> None:
    route = kt.get("/offers").respond(200, json=fixture("offers.json"))
    for q in ("1", "10", "100", "1001"):
        api.get("/api/offers", params={"q": q})
    assert route.call_count == 1
    clock[0] += 299
    api.get("/api/offers", params={"q": "1"})
    assert route.call_count == 1
    clock[0] += 1  # TTL = 300 с
    api.get("/api/offers", params={"q": "1"})
    assert route.call_count == 2


def test_failed_load_is_not_remembered(api: TestClient, kt: respx.MockRouter) -> None:
    route = kt.get("/offers")
    route.respond(500)
    assert api.get("/api/offers", params={"q": "1"}).status_code == 502
    route.respond(200, json=fixture("offers.json"))
    assert api.get("/api/offers", params={"q": "1001"}).json()[0]["id"] == 1001
    assert route.call_count == 2


def offers_requests(world: World) -> int:
    return sum(c.request.url.path.endswith("/offers") for c in world.kt.calls)


def test_second_fetch_costs_one_request(world: World) -> None:
    world.fetch(kt_link(1, A, 100))
    before = len(world.kt.calls)
    world.fetch(kt_link(1, A, 100))
    assert len(world.kt.calls) - before == 1  # только потоки кампании


def test_fetch_reloads_the_catalog_for_an_offer_it_does_not_know(world: World) -> None:
    world.fetch(kt_link(1, A, 100))
    assert offers_requests(world) == 1
    world.fetch(kt_link(1, A, 50), kt_link(2, 99999, 50))
    assert offers_requests(world) == 2


def test_new_campaign_form_does_not_reload_dictionaries_until_ttl(
    api: TestClient, kt: respx.MockRouter, clock: list[float]
) -> None:
    routes = [
        kt.get("/domains").respond(200, json=fixture("domains.json")),
        kt.get("/groups").respond(200, json=fixture("groups_campaigns.json")),
        kt.get("/traffic_sources").respond(200, json=fixture("traffic_sources.json")),
    ]
    api.get("/api/dictionaries")
    api.get("/api/dictionaries")
    assert [route.call_count for route in routes] == [1, 1, 1]
    clock[0] += 300
    api.get("/api/dictionaries")
    assert [route.call_count for route in routes] == [2, 2, 2]
