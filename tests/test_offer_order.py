"""Порядок офферов в потоке: активные — как в Keitaro, неотправленные — следом, убранные — в
конце. Этот же порядок получает остаток доли и уходит в Push."""

import json

import pytest

from app.editor.links import display_order
from app.models import StreamOffer
from tests.world import A, B, C, D, World, kt_link, kt_streams


def link(link_id: int, offer_id: int, active: bool = True) -> StreamOffer:
    return StreamOffer(id=link_id, kt_offer_id=offer_id, desired_active=active)


@pytest.mark.parametrize(
    ("in_keitaro", "links", "expected"),
    [
        # порядок Keitaro важнее порядка наших строк
        ([30, 10, 20], [link(1, 10), link(2, 20), link(3, 30)], [30, 10, 20]),
        # неотправленные — после стоящих в Keitaro, по порядку добавления
        ([20], [link(1, 50), link(2, 20), link(3, 40)], [20, 50, 40]),
        # убранные — в конце, даже если в Keitaro ещё стоят первыми
        ([10, 20], [link(1, 10, active=False), link(2, 20), link(3, 30)], [20, 30, 10]),
        # убранные между собой — по порядку добавления
        ([], [link(2, 20, active=False), link(1, 10, active=False)], [10, 20]),
        # снимок без офферов
        (None, [link(2, 20), link(1, 10)], [10, 20]),
    ],
)
def test_display_order(
    in_keitaro: list[int] | None, links: list[StreamOffer], expected: list[int]
) -> None:
    snapshot = {"offers": in_keitaro and [{"offer_id": o} for o in in_keitaro]}
    assert [item.kt_offer_id for item in display_order(snapshot, links)] == expected


def order(world: World) -> list[int]:
    return [o["offer_id"] for o in world.stream()["offers"]]


def restored_in_keitaro(world: World) -> None:
    """Живой случай: B убрали в админке, потом вернули — Keitaro дописал его в конец."""
    world.fetch(kt_link(1, A, 34), kt_link(2, B, 33), kt_link(3, C, 33))
    world.fetch(kt_link(1, A, 50), kt_link(3, C, 50))
    assert order(world) == [A, C, B]  # серый — в конце
    world.fetch(kt_link(1, A, 34), kt_link(3, C, 33), kt_link(4, B, 33))


def test_offer_returned_in_keitaro_takes_its_keitaro_place(world: World) -> None:
    restored_in_keitaro(world)
    assert order(world) == [A, C, B]


def test_remainder_goes_to_the_first_offer_in_keitaro_order(world: World) -> None:
    world.kt.get(f"/offers/{D}").respond(200, json={"id": D, "name": "1003 Fourth"})
    restored_in_keitaro(world)
    world.remove(A)
    world.add(D)
    assert order(world) == [C, B, D, A]
    assert world.shares() == {C: 34, B: 33, D: 33, A: 0}  # лишний процент — C, а не B


def test_push_does_not_reorder_offers_that_are_already_in_keitaro(world: World) -> None:
    world.kt.get(f"/offers/{D}").respond(200, json={"id": D, "name": "1003 Fourth"})
    restored_in_keitaro(world)
    world.add(D)
    world.put.respond(200, json={})
    after = [kt_link(1, A, 25), kt_link(3, C, 25), kt_link(4, B, 25), kt_link(9, D, 25)]
    world.keitaro_answers_after_push(kt_streams(*after)[1])

    assert world.push().status_code == 200

    sent = json.loads(world.put.calls.last.request.content)["offers"]
    assert [o["offer_id"] for o in sent] == [A, C, B, D]
    assert order(world) == [A, C, B, D]


def test_bring_back_before_push_returns_the_offer_to_its_place(world: World) -> None:
    restored_in_keitaro(world)
    world.remove(C)
    assert order(world) == [A, B, C]
    world.bring_back(C)
    assert order(world) == [A, C, B]
