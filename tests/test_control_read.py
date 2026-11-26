"""Контрольное чтение перед Push. Всё на моке Keitaro.

Главное: поток изменили в Keitaro между Fetch и Push → Push отклонён, PUT не ушёл, ничего
не затёрто; поток помечается (оранжевый, без черновика — синий), пока не нажмут Fetch.
"""

import copy
from typing import Any

import httpx

from tests.world import DEFAULT_ID, KT_ID, A, B, C, World, error_code, kt_link, kt_streams

COUNTRY_DE = [{"name": "country", "mode": "accept", "payload": ["DE"]}]


def changed_default(world: World, **changes: Any) -> dict[str, Any]:
    """Поток с офферами таким, каким он стал в Keitaro после чужой правки."""
    return {**copy.deepcopy(world.snapshot_of_default()), **changes}


def keitaro_changed_stream(world: World, **changes: Any) -> list[dict[str, Any]]:
    """Список потоков кампании в Keitaro после чужой правки потока с офферами."""
    streams = copy.deepcopy(world.keitaro_streams)
    streams[1].update(changes)
    return streams


def calls(world: World) -> list[str]:
    return [
        f"{c.request.method} {c.request.url.path.rsplit('/admin_api/v1', 1)[-1]}"
        for c in world.kt.calls
    ]


def yellow_stream(world: World) -> None:
    world.fetch(kt_link(1, A, 100))
    world.add(B)  # черновик: A 50 / B 50 — поток жёлтый


def test_push_is_refused_when_the_stream_was_changed_in_keitaro_after_fetch(world: World) -> None:
    yellow_stream(world)
    world.default_stream.respond(200, json=changed_default(world, filters=COUNTRY_DE))

    response = world.push()

    assert (response.status_code, error_code(response)) == (409, "stream_changed_in_keitaro")
    assert response.json()["error"]["details"]["fields"] == ["filters"]
    assert not world.put.called  # ничего не отправлено, чужая правка цела
    assert not world.guard.called  # отказали ещё на контрольном чтении
    assert world.shares() == {A: 50, B: 50}  # наш черновик на месте


def test_offers_changed_by_someone_else_are_detected_too(world: World) -> None:
    yellow_stream(world)
    others = [
        *world.snapshot_of_default()["offers"],
        {"id": 9, "offer_id": 777, "state": "active", "share": 0},
    ]
    world.default_stream.respond(200, json=changed_default(world, offers=others))
    assert world.push().json()["error"]["details"]["fields"] == ["offers"]
    assert not world.put.called


def test_refusal_turns_the_stream_orange_and_keeps_it_marked(world: World) -> None:
    yellow_stream(world)
    assert world.stream()["color"] == "yellow"
    world.default_stream.respond(200, json=changed_default(world, position=5))
    world.push()
    stream = world.stream()  # перечитано из базы: пометка сохранилась
    assert (stream["color"], stream["changed_in_keitaro"]) == ("orange", True)
    assert (stream["can_push"], stream["push_error"]) == (False, "stream_changed_in_keitaro")


def test_fetch_resolves_the_conflict_and_keeps_the_draft(world: World) -> None:
    yellow_stream(world)
    world.default_stream.respond(200, json=changed_default(world, filters=COUNTRY_DE))
    world.push()
    assert world.stream()["color"] == "orange"

    world.fetch(streams=keitaro_changed_stream(world, filters=COUNTRY_DE))  # человек жмёт Fetch

    stream = world.stream()
    assert (stream["color"], stream["changed_in_keitaro"], stream["can_push"]) == (
        "yellow",
        False,
        True,
    )
    assert world.shares() == {A: 50, B: 50}  # черновик не тронут

    world.put.respond(200, json={})
    world.keitaro_answers_after_push(
        {**world.snapshot_of_default(), "offers": [kt_link(1, A, 50), kt_link(7, B, 50)]}
    )
    assert world.push().status_code == 200
    body = world.put.calls.last.request.content
    assert b"filters" not in body  # новый фильтр из Keitaro мы не затираем и не отправляем


def test_fetch_after_a_conflict_over_offers_shows_keitaro_and_discards_the_draft(
    world: World,
) -> None:
    """Сценарий ролика: черновик + доли поменяли в админке → оранжевый → Fetch → как в Keitaro."""
    yellow_stream(world)
    changed_offers = [kt_link(1, A, 100), kt_link(9, C, 0)]  # C добавили в админке
    world.default_stream.respond(200, json=changed_default(world, offers=changed_offers))
    world.push()
    assert world.stream()["color"] == "orange"

    answer = world.fetch(streams=keitaro_changed_stream(world, offers=changed_offers))

    stream = world.stream()
    assert (stream["color"], stream["can_push"]) == ("white", False)
    assert world.shares() == {A: 100, C: 0}  # B из черновика отвязан, в Keitaro его не было
    assert answer["discarded_streams"] == [stream["id"]]


def test_service_noise_does_not_block_push(world: World) -> None:
    yellow_stream(world)
    snapshot = world.snapshot_of_default()
    noisy = {**snapshot, "updated_at": "2099-01-01 00:00:00", "comments": "заметка"}
    world.put.respond(200, json={})
    world.default_stream.side_effect = [
        httpx.Response(200, json=noisy),  # контрольное чтение
        httpx.Response(200, json=snapshot),  # страж
        httpx.Response(200, json={**snapshot, "offers": [kt_link(1, A, 50), kt_link(7, B, 50)]}),
    ]
    assert world.push().status_code == 200
    assert world.put.call_count == 1


def test_country_payload_string_versus_array_is_not_a_conflict(world: World) -> None:
    streams = kt_streams(kt_link(1, A, 100))
    streams[1]["filters"] = [{"name": "country", "mode": "accept", "payload": "DE"}]  # строкой
    world.fetch(streams=streams)
    world.add(B)
    again = {**streams[1], "filters": [{"name": "country", "mode": "accept", "payload": ["DE"]}]}
    world.put.respond(200, json={})
    world.default_stream.side_effect = [
        httpx.Response(200, json=again),
        httpx.Response(200, json=streams[1]),
        httpx.Response(200, json={**streams[1], "offers": [kt_link(1, A, 50), kt_link(7, B, 50)]}),
    ]
    assert world.push().status_code == 200


def test_stream_deleted_in_keitaro_before_push(world: World) -> None:
    yellow_stream(world)
    world.default_stream.respond(404, html="<html>nginx 404</html>")
    response = world.push()
    assert (response.status_code, error_code(response)) == (409, "stream_changed_in_keitaro")
    assert response.json()["error"]["details"]["fields"] == ["deleted"]
    assert not world.put.called


def test_control_read_failure_blocks_push(world: World) -> None:
    yellow_stream(world)
    world.default_stream.respond(500)
    assert error_code(world.push()) == "keitaro_unavailable"
    assert not world.put.called
    assert world.stream()["color"] == "yellow"  # ничего не помечено: мы не знаем, менялось ли


def test_push_makes_exactly_five_keitaro_requests(world: World) -> None:
    """Контрольное чтение (1) + страж (2) + PUT (1) + перечитывание (1)."""
    yellow_stream(world)
    world.put.respond(200, json={})
    world.keitaro_answers_after_push(
        {**world.snapshot_of_default(), "offers": [kt_link(1, A, 50), kt_link(7, B, 50)]}
    )
    before = len(world.kt.calls)
    assert world.push().status_code == 200
    assert calls(world)[before:] == [
        f"GET /streams/{DEFAULT_ID}",  # контрольное чтение
        f"GET /streams/{DEFAULT_ID}",  # страж: чей поток
        f"GET /campaigns/{KT_ID}",  # страж: чья кампания
        f"PUT /streams/{DEFAULT_ID}",
        f"GET /streams/{DEFAULT_ID}",  # перечитывание
    ]


# ====================== пометка после отказа ======================


def refused_push(world: World, **changes: Any) -> None:
    yellow_stream(world)
    world.default_stream.respond(200, json=changed_default(world, **changes))
    assert error_code(world.push()) == "stream_changed_in_keitaro"


def test_cancel_after_a_refusal_leaves_the_stream_blue_until_fetch(world: World) -> None:
    refused_push(world, filters=COUNTRY_DE)
    world.cancel()
    stream = world.stream()
    assert (stream["color"], stream["changed_in_keitaro"], stream["can_push"]) == (
        "blue",
        True,
        False,
    )
    world.fetch(streams=keitaro_changed_stream(world, filters=COUNTRY_DE))
    assert world.stream()["color"] == "white"


def test_mark_is_cleared_when_push_finds_keitaro_matching_the_snapshot_again(
    world: World,
) -> None:
    refused_push(world, position=5)
    snapshot = world.keitaro_streams[1]  # кто-то откатил правку
    world.put.respond(200, json={})
    world.keitaro_answers_after_push({**snapshot, "offers": [kt_link(1, A, 50), kt_link(7, B, 50)]})
    response = world.push()
    assert (response.status_code, response.json()["color"]) == (200, "white")


def test_opening_the_editor_makes_no_keitaro_requests(world: World) -> None:
    world.fetch(kt_link(1, A, 100))
    before = len(world.kt.calls)
    world.api.get(f"/api/campaigns/{world.campaign.id}")
    assert len(world.kt.calls) == before
