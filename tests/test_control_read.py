"""Контрольное чтение: перед Push и при открытии редактора. Всё на моке Keitaro.

Главное: поток изменили в Keitaro между Fetch и Push → Push отклонён, PUT не ушёл, ничего
не затёрто; при открытии расхождения только помечаются (синий/оранжевый), сами не подтягиваются.
"""

import copy
from typing import Any

import httpx
from sqlalchemy import select

from app.models import Stream
from tests.world import DEFAULT_ID, GEO_ID, KT_ID, A, B, World, error_code, kt_link, kt_streams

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


# ====================== перед Push ======================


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


# ====================== при открытии ======================


def check(world: World) -> httpx.Response:
    return world.api.post(f"/api/campaigns/{world.campaign.id}/check")


def default_of(data: dict[str, Any]) -> dict[str, Any]:
    return next(s for s in data["streams"] if s["kt_stream_id"] == DEFAULT_ID)


def test_open_check_costs_one_request_for_all_streams(world: World) -> None:
    world.fetch(kt_link(1, A, 100))
    before = len(world.kt.calls)
    data = check(world).json()
    assert calls(world)[before:] == [f"GET /campaigns/{KT_ID}/streams"]
    assert [s["color"] for s in data["streams"]] == ["white", "white"]


def test_open_check_marks_a_changed_stream_blue_but_does_not_apply_it(world: World) -> None:
    world.fetch(kt_link(1, A, 100))
    world.streams.respond(200, json=keitaro_changed_stream(world, filters=COUNTRY_DE))

    data = check(world).json()

    changed, untouched = (
        default_of(data),
        next(s for s in data["streams"] if s["kt_stream_id"] == GEO_ID),
    )
    assert (changed["color"], changed["changed_in_keitaro"]) == ("blue", True)
    assert (changed["can_push"], changed["push_error"]) == (False, "stream_changed_in_keitaro")
    assert untouched["color"] == "white"
    stored = world.session.scalars(select(Stream).where(Stream.kt_stream_id == DEFAULT_ID)).one()
    assert stored.kt_snapshot["filters"] == []  # снимок прежний: подтягивает только Fetch
    assert world.shares() == {A: 100}


def test_open_check_on_a_yellow_stream_gives_orange(world: World) -> None:
    yellow_stream(world)
    world.streams.respond(200, json=keitaro_changed_stream(world, position=3))
    stream = default_of(check(world).json())
    assert (stream["color"], stream["can_push"]) == ("orange", False)
    assert world.shares() == {A: 50, B: 50}  # черновик цел


def test_mark_does_not_move_on_repeated_checks(world: World) -> None:
    world.fetch(kt_link(1, A, 100))
    world.streams.respond(200, json=keitaro_changed_stream(world, position=3))
    check(world)
    first = (
        world.session.scalars(select(Stream).where(Stream.kt_stream_id == DEFAULT_ID))
        .one()
        .kt_changed_at
    )
    world.session.expire_all()
    check(world)
    second = (
        world.session.scalars(select(Stream).where(Stream.kt_stream_id == DEFAULT_ID))
        .one()
        .kt_changed_at
    )
    assert first is not None and first == second


def test_mark_is_cleared_when_keitaro_matches_the_snapshot_again(world: World) -> None:
    world.fetch(kt_link(1, A, 100))
    world.streams.respond(200, json=keitaro_changed_stream(world, position=3))
    assert default_of(check(world).json())["color"] == "blue"
    world.streams.respond(200, json=world.keitaro_streams)  # кто-то откатил правку
    assert default_of(check(world).json())["color"] == "white"


def test_fetch_puts_out_the_blue(world: World) -> None:
    world.fetch(kt_link(1, A, 100))
    changed = keitaro_changed_stream(world, filters=COUNTRY_DE)
    world.streams.respond(200, json=changed)
    assert default_of(check(world).json())["color"] == "blue"
    world.fetch(streams=changed)
    assert default_of(world.state())["color"] == "white"
    assert default_of(check(world).json())["color"] == "white"  # и повторная проверка чиста


def test_open_check_sees_a_deleted_stream_but_only_fetch_marks_it_missing(world: World) -> None:
    world.fetch(kt_link(1, A, 100))
    world.streams.respond(200, json=world.keitaro_streams[:1])  # потока с офферами в Keitaro нет
    stream = default_of(check(world).json())
    assert (stream["color"], stream["missing"]) == ("blue", False)
    world.fetch(streams=world.keitaro_streams[:1])
    assert default_of(world.state())["missing"] is True


def test_open_check_failure_does_not_break_the_page(world: World) -> None:
    world.fetch(kt_link(1, A, 100))
    world.streams.respond(403, html="<html>nginx 403</html>")  # песочница закрыта
    assert error_code(check(world)) == "keitaro_unavailable"
    assert default_of(world.state())["color"] == "white"  # из нашей базы всё читается


def test_open_check_of_an_unknown_campaign(world: World) -> None:
    assert error_code(world.api.post("/api/campaigns/999999/check")) == "campaign_not_found"
