"""Редактор потоков: Fetch, Add/Remove/Bring back, Pin, Cancel, Push — всё на моке Keitaro.

В Keitaro ничего не уходит: ответы подставляет respx. База — настоящая тестовая, в транзакции
с откатом. Доли в тестах проверяем по id оффера (offer_id), а не по порядку.
"""

import json
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
import respx
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.main import app
from app.models import Campaign, Stream, StreamOffer
from tests.helpers import BASE_PATH, fixture, foreign_campaign, own_campaign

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
        self.streams.respond(200, json=streams if streams is not None else kt_streams(*links))
        response = self.api.post(f"/api/campaigns/{self.campaign.id}/fetch")
        assert response.status_code == 200, response.text
        return response.json()

    def keitaro_answers_after_push(self, kt_stream: dict[str, Any]) -> None:
        """GET потока идёт дважды: страж перед PUT (чей поток) и перечитывание после PUT."""
        before = httpx.Response(200, json={"id": DEFAULT_ID, "campaign_id": KT_ID})
        self.default_stream.side_effect = [before, httpx.Response(200, json=kt_stream)]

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


@pytest.fixture
def world(api: TestClient, kt: respx.MockRouter, db_session: Session) -> World:
    campaign = Campaign(kt_campaign_id=KT_ID, name="test_unit_editor", fetched_at=datetime.now(UTC))
    db_session.add(campaign)
    db_session.commit()
    return World(api, kt, campaign, db_session)


def error_code(response: httpx.Response) -> str:
    return response.json()["error"]["code"]


# ====================== список и открытие ======================


def test_campaign_list_comes_from_our_table(world: World) -> None:
    items = world.api.get("/api/campaigns").json()
    assert [(i["id"], i["kt_campaign_id"], i["name"]) for i in items] == [
        (world.campaign.id, KT_ID, "test_unit_editor")
    ]
    assert items[0]["admin_url"] == f"https://keitaro.test/admin/#!/campaign/{KT_ID}/main"


def test_unknown_campaign_is_404(world: World) -> None:
    response = world.api.get("/api/campaigns/999999")
    assert (response.status_code, error_code(response)) == (404, "campaign_not_found")


def test_before_fetch_the_campaign_has_no_streams(world: World) -> None:
    assert world.state()["streams"] == []


# ====================== Fetch ======================


def test_fetch_stores_streams_and_offers(world: World) -> None:
    data = world.fetch(kt_link(3001, A, 100))
    geo, default = data["streams"]
    # поток без офферов — только имя и шапка, править нельзя
    assert (geo["name"], geo["kt_stream_id"], geo["editable"], geo["offers"]) == (
        "GEO - Google",
        GEO_ID,
        False,
        [],
    )
    assert (default["name"], default["editable"], default["color"]) == (
        "Default - Offer",
        True,
        "white",
    )
    (offer,) = default["offers"]
    assert (offer["offer_id"], offer["share"], offer["active"], offer["pinned"]) == (
        A,
        100,
        True,
        False,
    )
    assert offer["name"].startswith("18813 Flexacil")
    assert offer["preview_url"].startswith("https://keitaro.test/lander/")


def test_fetch_keeps_crooked_shares_as_they_are(world: World) -> None:
    world.fetch(kt_link(1, A, 46), kt_link(2, B, 53))
    assert world.shares() == {A: 46, B: 53}  # 99 — не пересчитываем
    assert world.stream()["color"] == "white"


def test_offer_without_a_visible_name_is_a_normal_state(world: World) -> None:
    world.fetch(kt_link(1, A, 50), kt_link(2, 99999, 50))
    hidden = world.link(99999)
    assert (hidden["name"], hidden["preview_url"], hidden["active"]) == (None, None, True)


def test_second_fetch_changes_nothing(world: World) -> None:
    world.fetch(kt_link(1, A, 50), kt_link(2, B, 50))
    before = world.state()["streams"]
    world.fetch(kt_link(1, A, 50), kt_link(2, B, 50))
    assert world.state()["streams"] == before


def test_offer_deleted_in_keitaro_becomes_gray_on_a_clean_stream(world: World) -> None:
    world.fetch(kt_link(1, A, 50), kt_link(2, B, 50))
    world.fetch(kt_link(1, A, 100))
    gone = world.link(B)
    assert (gone["active"], gone["share"], gone["published"]) == (False, 0, False)
    assert world.shares()[A] == 100
    assert world.stream()["color"] == "white"  # серая «в архиве» строка — не жёлтый


def test_fetch_does_not_touch_the_draft_of_a_yellow_stream(world: World) -> None:
    world.fetch(kt_link(1, A, 100))
    assert world.add(B).status_code == 200  # поток жёлтый: A=50, B=50
    world.fetch(kt_link(1, A, 100))  # в Keitaro всё как было
    assert world.shares() == {A: 50, B: 50}
    assert world.stream()["color"] == "yellow"
    assert world.link(A)["published_share"] == 100  # опубликованное обновилось


def test_new_offer_added_in_keitaro_to_a_yellow_stream_is_kept(world: World) -> None:
    world.fetch(kt_link(1, A, 100))
    world.add(B)
    world.fetch(kt_link(1, A, 100), kt_link(3, C, 0))  # кто-то добавил C в админке
    assert world.link(C)["active"] is True  # чужой оффер не превращаем в «наш, на удаление»


def test_disabled_link_in_keitaro_is_gray_for_us(world: World) -> None:
    world.fetch(kt_link(1, A, 100), kt_link(2, B, 30, state="disabled"))
    assert (world.link(B)["active"], world.link(B)["share"]) == (False, 0)
    assert world.stream()["color"] == "white"


def test_duplicate_offer_in_keitaro_stream_is_an_error_and_nothing_is_saved(world: World) -> None:
    streams = kt_streams(kt_link(1, A, 50), kt_link(2, A, 50))
    world.streams.respond(200, json=streams)
    response = world.api.post(f"/api/campaigns/{world.campaign.id}/fetch")
    assert (response.status_code, error_code(response)) == (409, "stream_duplicate_offers")
    assert response.json()["error"]["details"] == {"kt_stream_id": DEFAULT_ID, "offer_ids": [A]}
    assert world.state()["streams"] == []


@pytest.mark.parametrize("bad", [150, -1, "50", None])
def test_bad_share_from_keitaro_is_a_bad_response(world: World, bad: Any) -> None:
    world.streams.respond(
        200, json=kt_streams({"id": 1, "offer_id": A, "state": "active", "share": bad})
    )
    response = world.api.post(f"/api/campaigns/{world.campaign.id}/fetch")
    assert error_code(response) == "keitaro_bad_response"
    assert world.state()["streams"] == []


def test_stream_deleted_in_keitaro_stays_but_is_marked(world: World) -> None:
    world.fetch(kt_link(1, A, 100))
    geo_only = kt_streams()[:1]
    world.fetch(streams=geo_only)
    default = world.stream()
    assert (default["missing"], default["editable"]) == (True, False)
    assert world.shares() == {A: 100}  # строки остались
    assert error_code(world.add(B)) == "stream_missing_in_keitaro"
    assert error_code(world.push()) == "stream_missing_in_keitaro"
    world.fetch(kt_link(1, A, 100))  # поток вернулся
    assert world.stream()["missing"] is False


# ====================== Add ======================


def test_add_recalculates_shares_and_turns_the_stream_yellow(world: World) -> None:
    world.fetch(kt_link(1, A, 100))
    assert world.add(B).status_code == 200
    assert world.shares() == {A: 50, B: 50}
    assert (world.stream()["color"], world.stream()["can_push"]) == ("yellow", True)
    world.add(C)
    assert world.shares() == {A: 34, B: 33, C: 33}  # остаток — первому в порядке добавления
    assert world.link(C)["published"] is False


def test_add_changes_nothing_in_keitaro(world: World) -> None:
    world.fetch(kt_link(1, A, 100))
    world.add(B)
    assert [c.request.method for c in world.kt.calls if c.request.method != "GET"] == []


def test_add_forbidden_offer_is_refused_by_default(world: World) -> None:
    world.fetch(kt_link(1, A, 100))
    world.kt.get("/offers/18815").respond(403, json={"error": "no permission - Offers"})
    response = world.add(18815)
    assert (response.status_code, error_code(response)) == (403, "offer_forbidden")
    assert world.shares() == {A: 100}


def test_add_forbidden_offer_is_allowed_by_the_flag(world: World, settings: Settings) -> None:
    app.dependency_overrides[get_settings] = lambda: settings.model_copy(
        update={"allow_forbidden_offers": True}
    )
    world.fetch(kt_link(1, A, 100))
    world.kt.get("/offers/18815").respond(403, json={"error": "no permission - Offers"})
    assert world.add(18815).status_code == 200
    assert world.link(18815)["name"] is None  # «#id — нет доступа»
    assert world.shares() == {A: 50, 18815: 50}


def test_add_missing_offer_is_always_refused(world: World) -> None:
    world.fetch(kt_link(1, A, 100))
    world.kt.get("/offers/123").respond(404, html="<html>nginx</html>")
    assert error_code(world.add(123)) == "offer_not_found"


def test_add_offer_that_is_already_in_the_stream(world: World) -> None:
    world.fetch(kt_link(1, A, 100))
    response = world.add(A)
    assert (response.status_code, error_code(response)) == (409, "offer_already_active")


def test_add_of_a_removed_offer_brings_it_back_in_the_same_row(world: World) -> None:
    world.fetch(kt_link(1, A, 50), kt_link(2, B, 50))
    world.remove(B)
    link_id = world.link(B)["id"]
    world.add(B)
    assert (world.link(B)["id"], world.link(B)["active"]) == (link_id, True)
    assert world.shares() == {A: 50, B: 50}


def test_add_to_a_stream_without_offers_is_refused(world: World) -> None:
    world.fetch(kt_link(1, A, 100))
    geo_id = world.stream(GEO_ID)["id"]
    response = world.api.post(f"/api/streams/{geo_id}/offers", json={"offer_id": B})
    assert (response.status_code, error_code(response)) == (409, "stream_not_editable")


def test_add_validates_input(world: World) -> None:
    world.fetch(kt_link(1, A, 100))
    assert (
        error_code(world.api.post(f"/api/streams/{world.sid()}/offers", json={"offer_id": 0}))
        == "validation_error"
    )
    assert (
        error_code(world.api.post("/api/streams/999999/offers", json={"offer_id": B}))
        == "stream_not_found"
    )


# ====================== Remove / Bring back ======================


def test_remove_makes_the_offer_gray_and_redistributes(world: World) -> None:
    world.fetch(kt_link(1, A, 34), kt_link(2, B, 33), kt_link(3, C, 33))
    assert world.remove(A).status_code == 200
    gone = world.link(A)
    assert (gone["active"], gone["share"], gone["pinned"]) == (False, 0, False)
    assert world.shares() == {A: 0, B: 50, C: 50}
    assert world.stream()["color"] == "yellow"


def test_remove_of_a_pinned_offer_drops_the_pin(world: World) -> None:
    world.fetch(kt_link(1, A, 50), kt_link(2, B, 50))
    world.pin(A, share=70)
    world.remove(A)
    assert world.link(A)["pinned"] is False
    assert world.shares() == {A: 0, B: 100}


def test_remove_twice_and_remove_unknown(world: World) -> None:
    world.fetch(kt_link(1, A, 50), kt_link(2, B, 50))
    world.remove(A)
    assert error_code(world.remove(A)) == "offer_not_active"
    assert (
        error_code(world.api.post("/api/stream-offers/999999/remove")) == "stream_offer_not_found"
    )


def test_removing_everything_leaves_zero_shares(world: World) -> None:
    world.fetch(kt_link(1, A, 100))
    world.remove(A)
    assert world.shares() == {A: 0}
    assert world.stream()["warnings"] == []


def test_bring_back_with_a_pin_video_scenario(world: World) -> None:
    """Видео 5:00–5:52: пин 25%, вернули оффер, остальные пересчитались, сумма 100."""
    world.kt.get(f"/offers/{D}").respond(
        200, json={**fixture("offers.json")[1], "id": D, "name": "1003 Fourth"}
    )
    world.fetch(kt_link(1, A, 25), kt_link(2, B, 25), kt_link(3, C, 25), kt_link(4, D, 25))
    world.pin(A)  # закрепили 25
    world.remove(D)
    assert world.shares() == {A: 25, B: 38, C: 37, D: 0}
    world.bring_back(D)
    assert world.shares() == {A: 25, B: 25, C: 25, D: 25}
    assert world.link(A)["pinned"] is True and world.link(D)["pinned"] is False


def test_bring_back_is_refused_for_a_forbidden_offer(world: World) -> None:
    world.fetch(kt_link(1, A, 50), kt_link(2, 18815, 50))
    world.remove(18815)
    world.kt.get("/offers/18815").respond(403, json={"error": "no permission - Offers"})
    assert error_code(world.bring_back(18815)) == "offer_forbidden"
    assert world.link(18815)["active"] is False


def test_bring_back_of_an_active_offer_is_refused(world: World) -> None:
    world.fetch(kt_link(1, A, 100))
    assert error_code(world.bring_back(A)) == "offer_already_active"


# ====================== Pin / ручная доля ======================


def test_pin_with_a_value_is_a_manual_share(world: World) -> None:
    world.fetch(kt_link(1, A, 50), kt_link(2, B, 50))
    assert world.pin(A, share=40).status_code == 200
    assert world.shares() == {A: 40, B: 60}
    assert (world.link(A)["pinned"], world.stream()["color"]) == (True, "yellow")


def test_pin_without_a_value_pins_the_current_share(world: World) -> None:
    world.fetch(kt_link(1, A, 34), kt_link(2, B, 33), kt_link(3, C, 33))
    world.pin(B)
    world.remove(C)
    assert world.shares() == {A: 67, B: 33, C: 0}  # закреплённое не двигается


def test_unpin_redistributes(world: World) -> None:
    world.fetch(kt_link(1, A, 50), kt_link(2, B, 50))
    world.pin(A, share=70)
    world.pin(A, pinned=False)
    assert world.shares() == {A: 50, B: 50}


def test_pins_over_100_are_refused_and_nothing_changes(world: World) -> None:
    world.fetch(kt_link(1, A, 50), kt_link(2, B, 50))
    world.pin(A, share=60)
    response = world.pin(B, share=50)
    assert (response.status_code, error_code(response)) == (422, "pins_exceed_100")
    assert world.shares() == {A: 60, B: 40}
    assert world.link(B)["pinned"] is False


@pytest.mark.parametrize("bad", [-1, 101])
def test_share_out_of_range_is_refused(world: World, bad: int) -> None:
    world.fetch(kt_link(1, A, 50), kt_link(2, B, 50))
    assert error_code(world.pin(A, share=bad)) == "share_invalid"
    assert world.shares() == {A: 50, B: 50}


def test_pin_of_a_removed_offer_is_refused(world: World) -> None:
    world.fetch(kt_link(1, A, 50), kt_link(2, B, 50))
    world.remove(B)
    assert error_code(world.pin(B, share=10)) == "offer_not_active"


def test_pins_equal_to_100_warn_that_the_rest_get_zero(world: World) -> None:
    world.fetch(kt_link(1, A, 50), kt_link(2, B, 50))
    world.pin(A, share=100)
    assert world.shares() == {A: 100, B: 0}
    assert world.stream()["warnings"] == ["unpinned_get_zero"]


# ====================== Cancel ======================


def test_cancel_returns_to_the_published_state(world: World) -> None:
    world.fetch(kt_link(1, A, 46), kt_link(2, B, 53))
    world.add(C)
    world.remove(A)
    assert world.stream()["color"] == "yellow"
    assert world.cancel().status_code == 200
    assert world.shares() == {A: 46, B: 53}  # «кривые» доли тоже возвращаются как были
    assert world.stream()["color"] == "white"
    assert all(o["offer_id"] != C for o in world.stream()["offers"])  # добавленное отвязано


def test_cancel_keeps_offers_that_once_were_in_keitaro_as_gray(world: World) -> None:
    world.fetch(kt_link(1, A, 50), kt_link(2, B, 50))
    world.fetch(kt_link(1, A, 100))  # B пропал в Keitaro → серый в архиве
    world.bring_back(B)
    assert world.stream()["color"] == "yellow"
    world.cancel()
    assert (world.link(B)["active"], world.link(B)["share"]) == (False, 0)


def test_cancel_keeps_an_active_pin_and_does_not_bring_back_a_pin_dropped_by_remove(
    world: World,
) -> None:
    world.fetch(kt_link(1, A, 50), kt_link(2, B, 50))
    world.pin(A, share=70)
    world.pin(B, share=30)
    world.remove(B)
    world.cancel()
    assert world.shares() == {A: 50, B: 50}
    assert world.link(A)["pinned"] is True  # остаётся закреплённым на опубликованной доле
    assert world.link(B)["pinned"] is False  # Remove снял пин, Cancel его не воскрешает


def test_cancel_on_a_clean_stream_is_harmless(world: World) -> None:
    world.fetch(kt_link(1, A, 100))
    before = world.stream()
    assert world.cancel().status_code == 200
    assert world.stream() == before


# ====================== Push ======================


def put_body(world: World) -> dict[str, Any]:
    return json.loads(world.put.calls.last.request.content)


def test_push_sends_only_the_offers_and_then_takes_keitaro_as_published(world: World) -> None:
    world.fetch(kt_link(1, A, 100))
    world.add(B)
    world.put.respond(200, json={"id": DEFAULT_ID})
    world.keitaro_answers_after_push(kt_streams(kt_link(1, A, 50), kt_link(7, B, 50))[1])

    response = world.push()

    assert response.status_code == 200
    assert put_body(world) == {
        "offers": [
            {"offer_id": A, "state": "active", "share": 50},
            {"offer_id": B, "state": "active", "share": 50},
        ]
    }  # ровно {"offers": [...]}: фильтры и редирект потока не отправляем
    data = response.json()
    assert data["color"] == "white"
    assert all(o["published"] for o in data["offers"])
    assert [c.request.method for c in world.kt.calls if c.request.method == "PUT"] == ["PUT"]


def test_push_does_not_send_removed_offers_and_keeps_them_as_gray_archive(world: World) -> None:
    world.fetch(kt_link(1, A, 50), kt_link(2, B, 50))
    world.remove(B)
    world.put.respond(200, json={})
    world.keitaro_answers_after_push(kt_streams(kt_link(1, A, 100))[1])

    data = world.push().json()

    assert put_body(world) == {"offers": [{"offer_id": A, "state": "active", "share": 100}]}
    gone = next(o for o in data["offers"] if o["offer_id"] == B)
    assert (gone["active"], gone["published"], data["color"]) == (False, False, "white")


def test_push_blocked_when_all_active_are_pinned_and_sum_is_not_100(world: World) -> None:
    world.fetch(kt_link(1, A, 50), kt_link(2, B, 50))
    world.pin(A, share=30)
    world.pin(B, share=30)
    response = world.push()
    assert (response.status_code, error_code(response)) == (422, "pinned_sum_not_100")
    assert world.stream()["push_error"] == "pinned_sum_not_100"
    assert world.stream()["can_push"] is False
    assert not world.put.called


def yellow_stream_with_a_foreign_link(world: World) -> None:
    """Поток жёлтый (мы добавили B), а в Keitaro кто-то добавил C: черновик A50+B50+C1 = 101."""
    world.fetch(kt_link(1, A, 100))
    world.add(B)
    world.fetch(kt_link(1, A, 100), kt_link(3, C, 1))


def test_push_is_refused_when_active_shares_do_not_add_up_to_100(world: World) -> None:
    yellow_stream_with_a_foreign_link(world)
    assert sum(world.shares().values()) == 101
    response = world.push()
    assert (response.status_code, error_code(response)) == (422, "shares_sum_not_100")
    assert response.json()["error"]["details"] == {"sum": 101}
    assert world.stream()["push_error"] == "shares_sum_not_100"
    assert world.stream()["can_push"] is False
    assert not world.put.called


def test_recalculate_fixes_the_sum_and_unblocks_push(world: World) -> None:
    yellow_stream_with_a_foreign_link(world)
    response = world.api.post(f"/api/streams/{world.sid()}/recalculate")
    assert response.status_code == 200
    assert world.shares() == {A: 34, B: 33, C: 33}
    assert (world.stream()["push_error"], world.stream()["can_push"]) == (None, True)
    world.put.respond(200, json={})
    world.keitaro_answers_after_push(
        kt_streams(kt_link(1, A, 34), kt_link(7, B, 33), kt_link(3, C, 33))[1]
    )
    assert world.push().status_code == 200


def test_recalculate_keeps_pins(world: World) -> None:
    yellow_stream_with_a_foreign_link(world)
    world.pin(A, share=60)
    world.api.post(f"/api/streams/{world.sid()}/recalculate")
    assert world.shares() == {A: 60, B: 20, C: 20}
    assert world.link(A)["pinned"] is True


def test_recalculate_makes_crooked_keitaro_shares_yellow_and_even(world: World) -> None:
    world.fetch(kt_link(1, A, 46), kt_link(2, B, 53))  # 99 из Keitaro, поток белый
    assert world.stream()["color"] == "white"
    world.api.post(f"/api/streams/{world.sid()}/recalculate")
    assert world.shares() == {A: 50, B: 50}
    assert world.stream()["color"] == "yellow"


def test_recalculate_is_refused_for_streams_without_offers(world: World) -> None:
    world.fetch(kt_link(1, A, 100))
    response = world.api.post(f"/api/streams/{world.stream(GEO_ID)['id']}/recalculate")
    assert error_code(response) == "stream_not_editable"


def test_push_of_an_empty_list_is_allowed_when_every_offer_is_removed(world: World) -> None:
    """Живой замер (в): PUT {"offers": []} — наш код такой Push не блокирует."""
    world.fetch(kt_link(1, A, 100))
    world.remove(A)
    world.put.respond(200, json={})
    world.keitaro_answers_after_push(kt_streams()[1])  # в Keitaro после PUT пусто

    data = world.push().json()

    assert put_body(world) == {"offers": []}
    gone = data["offers"][0]
    assert (gone["active"], gone["published"], data["color"]) == (False, False, "white")


def test_push_of_a_clean_stream_is_refused(world: World) -> None:
    world.fetch(kt_link(1, A, 100))
    assert error_code(world.push()) == "nothing_to_push"
    assert not world.put.called


def test_failed_push_leaves_the_draft_untouched(world: World) -> None:
    world.fetch(kt_link(1, A, 100))
    world.add(B)
    world.put.respond(500)
    response = world.push()
    assert error_code(response) == "keitaro_unavailable"
    assert world.stream()["color"] == "yellow"
    assert world.shares() == {A: 50, B: 50}


def test_push_into_a_foreign_campaign_is_blocked_by_the_guard(world: World) -> None:
    world.fetch(kt_link(1, A, 100))
    world.add(B)
    world.guard.respond(200, json=foreign_campaign(KT_ID))  # в Keitaro кампания «не наша»
    response = world.push()
    assert error_code(response) == "campaign_not_own"
    assert not world.put.called


def test_push_to_a_stream_without_offers_is_refused(world: World) -> None:
    world.fetch(kt_link(1, A, 100))
    geo_id = world.stream(GEO_ID)["id"]
    assert error_code(world.api.post(f"/api/streams/{geo_id}/push")) == "stream_not_editable"


# ====================== база ======================


def test_rows_are_stored_in_published_vs_desired_halves(world: World) -> None:
    world.fetch(kt_link(11, A, 100))
    world.add(B)
    rows = {r.kt_offer_id: r for r in world.session.scalars(select(StreamOffer))}
    assert (rows[A].kt_link_id, rows[A].published_state, rows[A].published_share) == (
        11,
        "active",
        100,
    )
    assert (rows[A].desired_active, rows[A].desired_share) == (True, 50)
    assert (rows[B].kt_link_id, rows[B].published_state) == (None, None)  # ещё не в Keitaro
    assert world.session.scalars(select(Stream)).all()[1].kt_snapshot["id"] == DEFAULT_ID


def test_only_get_requests_reach_keitaro_before_push(world: World) -> None:
    world.fetch(kt_link(1, A, 50), kt_link(2, B, 50))
    world.add(C)
    world.remove(A)
    world.pin(B, share=30)
    world.cancel()
    assert {c.request.method for c in world.kt.calls} == {"GET"}
    assert BASE_PATH  # путь клиента к API не пуст (проверка хелпера)
