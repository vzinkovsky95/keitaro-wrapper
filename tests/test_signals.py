"""Сигналы расширения: токен, куда ставится пометка, гашение Fetch, события SSE. Всё на моке:
в Keitaro по сигналу не уходит ничего."""

import asyncio
import json
from typing import Any

import pytest
import respx
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select

from app.config import Settings, get_settings
from app.events import EventBroker, broker
from app.main import app
from app.models import Campaign, Stream
from app.routes.signals import events
from tests.helpers import SIGNAL_TOKEN
from tests.world import DEFAULT_ID, GEO_ID, KT_ID, A, B, World, kt_link

HEADERS = {"X-Signal-Token": SIGNAL_TOKEN}


def signal(
    api: TestClient, campaign_id: int | None, stream_id: int | None = None
) -> dict[str, Any]:
    response = api.post(
        "/api/signals", json={"campaign_id": campaign_id, "stream_id": stream_id}, headers=HEADERS
    )
    assert response.status_code == 200, response.text
    return response.json()


def colors(world: World) -> dict[int, str]:
    return {s["kt_stream_id"]: s["color"] for s in world.state()["streams"]}


def list_flag(api: TestClient) -> bool:
    return api.get("/api/list-state").json()["changed_in_keitaro"]


@pytest.mark.parametrize(
    "headers", [{}, {"X-Signal-Token": "wrong"}, {"X-Signal-Token": SIGNAL_TOKEN + "x"}]
)
def test_signal_without_the_right_token_changes_nothing(
    world: World, headers: dict[str, str]
) -> None:
    world.fetch(kt_link(1, A, 100))
    response = world.api.post("/api/signals", json={"campaign_id": KT_ID}, headers=headers)
    assert (response.status_code, response.json()["error"]["code"]) == (401, "signal_unauthorized")
    assert colors(world) == {GEO_ID: "white", DEFAULT_ID: "white"}
    assert list_flag(world.api) is False


def test_empty_token_in_settings_accepts_nobody(api: TestClient, settings: Settings) -> None:
    app.dependency_overrides[get_settings] = lambda: settings.model_copy(
        update={"signal_token": SecretStr("")}
    )
    for headers in ({}, {"X-Signal-Token": ""}):
        assert api.post("/api/signals", json={}, headers=headers).status_code == 401


def test_known_stream_turns_only_that_stream_blue(world: World) -> None:
    world.fetch(kt_link(1, A, 100))
    before = len(world.kt.calls)
    assert signal(world.api, KT_ID, DEFAULT_ID) == {"scope": "stream"}
    assert colors(world) == {GEO_ID: "white", DEFAULT_ID: "blue"}
    campaign = world.state()["campaign"]
    assert (campaign["changed_in_keitaro"], campaign["changed_as_a_whole"]) == (True, False)
    assert list_flag(world.api) is False
    assert len(world.kt.calls) == before  # в Keitaro по сигналу не ходим


@pytest.mark.parametrize("stream_id", [None, 999999])
def test_campaign_without_a_known_stream_turns_whole_campaign_blue(
    world: World, stream_id: int | None
) -> None:
    world.fetch(kt_link(1, A, 100))
    assert signal(world.api, KT_ID, stream_id) == {"scope": "campaign"}
    assert colors(world) == {GEO_ID: "blue", DEFAULT_ID: "blue"}
    assert world.state()["campaign"]["changed_as_a_whole"] is True
    stored = world.session.scalars(select(Stream)).all()
    assert all(s.kt_changed_at is None for s in stored)  # пометка на кампании, не на потоках


def test_stream_of_another_campaign_marks_the_campaign_from_the_signal(world: World) -> None:
    world.fetch(kt_link(1, A, 100))
    other = Campaign(kt_campaign_id=77, name="test_unit_other")
    world.session.add(other)
    world.session.commit()
    assert signal(world.api, 77, DEFAULT_ID) == {"scope": "campaign"}
    assert colors(world) == {GEO_ID: "white", DEFAULT_ID: "white"}


@pytest.mark.parametrize("campaign_id", [None, 424242])
def test_unknown_or_missing_campaign_is_a_list_signal(
    world: World, campaign_id: int | None
) -> None:
    world.fetch(kt_link(1, A, 100))
    assert list_flag(world.api) is False
    assert signal(world.api, campaign_id, DEFAULT_ID) == {"scope": "list"}
    assert list_flag(world.api) is True
    assert colors(world) == {GEO_ID: "white", DEFAULT_ID: "white"}


def test_fetch_campaigns_puts_out_the_list_flag_until_the_next_signal(
    api: TestClient, kt: respx.MockRouter
) -> None:
    kt.get("/campaigns").respond(200, json=[])
    signal(api, None)
    assert list_flag(api) is True
    api.post("/api/keitaro-campaigns")
    assert list_flag(api) is False
    signal(api, None)
    assert list_flag(api) is True


def test_failed_fetch_campaigns_keeps_the_list_flag(api: TestClient, kt: respx.MockRouter) -> None:
    kt.get("/campaigns").respond(500)
    signal(api, None)
    api.post("/api/keitaro-campaigns")
    assert list_flag(api) is True


@pytest.mark.parametrize("stream_id", [DEFAULT_ID, None])
def test_fetch_puts_out_the_blue(world: World, stream_id: int | None) -> None:
    world.fetch(kt_link(1, A, 100))
    signal(world.api, KT_ID, stream_id)
    world.fetch(kt_link(1, A, 100))
    assert colors(world) == {GEO_ID: "white", DEFAULT_ID: "white"}
    assert world.state()["campaign"]["changed_in_keitaro"] is False


def test_signal_that_arrives_during_fetch_is_not_lost(world: World) -> None:
    world.fetch(kt_link(1, A, 100))

    def answer_after_a_signal(request: Any) -> Any:
        signal(world.api, KT_ID)  # человек сохранил в админке, пока мы читали
        return respx.MockResponse(200, json=world.keitaro_streams)

    world.streams.mock(side_effect=answer_after_a_signal)
    world.api.post(f"/api/campaigns/{world.campaign.id}/fetch")
    assert colors(world)[DEFAULT_ID] == "blue"


@pytest.mark.parametrize("stream_id", [DEFAULT_ID, None])
def test_signal_on_a_yellow_stream_gives_orange_and_blocks_push_keeping_the_draft(
    world: World, stream_id: int | None
) -> None:
    world.fetch(kt_link(1, A, 100))
    world.add(B)
    signal(world.api, KT_ID, stream_id)
    stream = world.stream()
    assert (stream["color"], stream["can_push"], stream["push_error"]) == (
        "orange",
        False,
        "stream_changed_in_keitaro",
    )
    world.fetch(kt_link(1, A, 100))
    assert (world.stream()["color"], world.shares()) == ("yellow", {A: 50, B: 50})


# ====================== события ======================


def data_of(chunk: str) -> dict[str, Any]:
    assert chunk.startswith("data: ") and chunk.endswith("\n\n"), chunk
    return json.loads(chunk.removeprefix("data: "))


async def read(stream: Any) -> str:
    """Следующая порция потока; таймаут — чтобы тест не повис."""
    return await asyncio.wait_for(anext(stream), 5)


def test_signal_reaches_an_open_event_stream(world: World, settings: Settings) -> None:
    world.fetch(kt_link(1, A, 100))

    async def scenario() -> None:
        response = await events(settings)
        assert response.media_type == "text/event-stream"
        stream = response.body_iterator
        assert await read(stream) == "retry: 3000\n\n"
        await asyncio.to_thread(signal, world.api, KT_ID, DEFAULT_ID)
        assert data_of(await read(stream)) == {"scope": "stream", "campaign_id": world.campaign.id}
        await asyncio.to_thread(signal, world.api, None)
        assert data_of(await read(stream)) == {"scope": "list", "campaign_id": None}
        await stream.aclose()

    asyncio.run(scenario())
    assert broker.subscribers == 0  # закрытый поток отписался


def test_idle_stream_sends_keepalive_and_every_tab_gets_the_event() -> None:
    async def scenario() -> None:
        local = EventBroker()
        first, second = local.stream(0.01), local.stream(5)
        await read(first)
        await read(second)
        assert await read(first) == ": keepalive\n\n"
        local.publish({"scope": "list", "campaign_id": None})
        assert data_of(await read(second))["scope"] == "list"
        await first.aclose()
        await second.aclose()
        assert local.subscribers == 0

    asyncio.run(scenario())


def test_signals_are_logged_without_the_token(
    api: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("DEBUG", logger="app")
    signal(api, 424242, 5)
    api.post("/api/signals", json={}, headers={"X-Signal-Token": "guess"})
    assert "signal campaign=424242 stream=5 -> list" in caplog.text
    assert "code=signal_unauthorized" in caplog.text
    assert SIGNAL_TOKEN not in caplog.text and "guess" not in caplog.text
