"""Создаватор кампаний через API: порядок запросов, тела, проверки, откат и журнал.

Keitaro подставляет respx (в сеть ничего не уходит), база — настоящая тестовая в транзакции
с откатом. Тела запросов сверяем буквально: это то, что реально уйдёт в Keitaro.
"""

from datetime import UTC, datetime

import httpx
import pytest
import respx
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Campaign, CampaignCreation
from tests.helpers import BASE_PATH, PREFIX, fixture, own_campaign

OFFER_ID = 1001  # вымышленный оффер из tests/fixtures/offers.json
NEW_ID = 5001  # id «созданной» кампании


def mock_reads(kt: respx.MockRouter) -> None:
    """Всё, что создаватор читает до записи: оффер и три справочника."""
    kt.get(f"/offers/{OFFER_ID}").respond(200, json=fixture("offers.json")[1])
    kt.get("/domains").respond(200, json=fixture("domains.json"))
    kt.get("/groups", params={"type": "campaigns"}).respond(
        200, json=fixture("groups_campaigns.json")
    )
    kt.get("/traffic_sources").respond(200, json=fixture("traffic_sources.json"))


def created_streams() -> list[dict[str, object]]:
    """Что Keitaro отдаёт по потокам только что созданной кампании."""
    geo, default = fixture("streams_example.json")
    offers = [{"id": 1, "offer_id": OFFER_ID, "state": "active", "share": 100}]
    return [
        {**geo, "id": 7001, "campaign_id": NEW_ID},
        {**default, "id": 7002, "campaign_id": NEW_ID, "offers": offers},
    ]


def mock_writes(kt: respx.MockRouter) -> dict[str, respx.Route]:
    """Запись: кампания, два потока, GET стража и откат; и то, что читает Fetch после создания."""
    routes = {
        "campaign": kt.post("/campaigns").respond(200, json={"id": NEW_ID}),
        "guard": kt.get(f"/campaigns/{NEW_ID}").respond(200, json=own_campaign(NEW_ID)),
        "stream": kt.post("/streams"),
        "delete": kt.delete(f"/campaigns/{NEW_ID}").respond(200),
        "fetch": kt.get(f"/campaigns/{NEW_ID}/streams").respond(200, json=created_streams()),
    }
    kt.get("/offers").respond(200, json=fixture("offers.json"))
    routes["stream"].side_effect = [
        httpx.Response(200, json={"id": 7001, "name": "GEO - Google", "type": "regular"}),
        httpx.Response(200, json={"id": 7002, "name": "Default - Offer", "type": "default"}),
    ]
    return routes


def writes(kt: respx.MockRouter) -> list[str]:
    return [
        f"{c.request.method} {c.request.url.path.removeprefix(BASE_PATH)}"
        for c in kt.calls
        if c.request.method != "GET"
    ]


def request(**overrides: object) -> dict[str, object]:
    return {"name": "demo", "geo": "mx, au", "offer_id": OFFER_ID, **overrides}


# ---------- успех ----------


def test_creates_campaign_and_two_streams_with_exact_bodies(
    api: TestClient, kt: respx.MockRouter, db_session: Session
) -> None:
    mock_reads(kt)
    routes = mock_writes(kt)

    response = api.post("/api/campaigns", json=request(name="  demo  "))

    assert response.status_code == 201
    body = response.json()
    assert body["campaign"] == {
        "id": NEW_ID,
        "local_id": db_session.scalars(select(Campaign)).one().id,
        "name": f"{PREFIX}demo",
    }
    assert set(body) == {"campaign", "fetch_error"}
    assert writes(kt) == ["POST /campaigns", "POST /streams", "POST /streams"]

    import json

    assert json.loads(routes["campaign"].calls.last.request.content) == {
        "name": f"{PREFIX}demo",
        "type": "position",
        "domain_id": 1813,
        "group_id": "10332",
        "traffic_source_id": 836,
    }
    geo_body, default_body = (json.loads(c.request.content) for c in routes["stream"].calls)
    assert geo_body == {
        "campaign_id": NEW_ID,
        "type": "regular",
        "name": "GEO - Google",
        "position": 1,
        "schema": "redirect",
        "action_type": "http",
        "action_payload": "https://google.test/",
        "collect_clicks": True,
        "filters": [{"name": "country", "mode": "accept", "payload": ["MX", "AU"]}],
        "offers": [],
    }
    assert default_body == {
        "campaign_id": NEW_ID,
        "type": "default",
        "name": "Default - Offer",
        "position": 2,
        "schema": "landings",
        "action_type": "http",
        "collect_clicks": True,
        "filters": [],
        "offers": [{"offer_id": OFFER_ID, "state": "active", "share": 100}],
    }

    ours = db_session.scalars(select(Campaign)).one()
    assert (ours.kt_campaign_id, ours.name) == (NEW_ID, f"{PREFIX}demo")
    assert ours.fetched_at is not None
    journal = db_session.scalars(select(CampaignCreation)).one()
    assert (journal.status, journal.kt_campaign_id, journal.geo) == ("created", NEW_ID, "MX,AU")
    # сразу обычный Fetch: один GET потоков, и редактор показывает настоящие потоки
    assert body["fetch_error"] is None
    assert routes["fetch"].call_count == 1
    editor = api.get(f"/api/campaigns/{ours.id}").json()
    assert [s["kt_stream_id"] for s in editor["streams"]] == [7001, 7002]


@pytest.mark.parametrize(
    ("answer", "code"),
    [
        (httpx.Response(500), "keitaro_unavailable"),
        (httpx.Response(200, json=[{"no": "id"}]), "internal_error"),
    ],
)
def test_failed_fetch_after_creation_keeps_the_campaign(
    api: TestClient,
    kt: respx.MockRouter,
    db_session: Session,
    answer: httpx.Response,
    code: str,
) -> None:
    mock_reads(kt)
    routes = mock_writes(kt)
    routes["fetch"].side_effect = [answer]

    response = api.post("/api/campaigns", json=request())

    assert (response.status_code, response.json()["fetch_error"]) == (201, code)
    assert not routes["delete"].called  # не откатываем
    assert db_session.scalars(select(CampaignCreation)).one().status == "created"
    ours = db_session.scalars(select(Campaign)).one()
    editor = api.get(f"/api/campaigns/{ours.id}").json()
    assert (editor["campaign"]["fetched_at"], editor["streams"]) == (None, [])


def test_explicit_domain_group_source_are_used(api: TestClient, kt: respx.MockRouter) -> None:
    mock_reads(kt)
    routes = mock_writes(kt)
    response = api.post(
        "/api/campaigns", json=request(domain_id=1813, group_id=10332, traffic_source_id=836)
    )
    assert response.status_code == 201
    assert routes["campaign"].called


# ---------- проверки до записи: в Keitaro ничего не пишется ----------


def test_invalid_geo_is_refused_without_any_request(api: TestClient, kt: respx.MockRouter) -> None:
    response = api.post("/api/campaigns", json=request(geo="MX,ZJ"))
    assert response.status_code == 422
    assert response.json()["error"] == {"code": "geo_invalid", "details": {"invalid": ["ZJ"]}}
    assert len(kt.calls) == 0


def test_empty_geo_is_refused(api: TestClient, kt: respx.MockRouter) -> None:
    response = api.post("/api/campaigns", json=request(geo=" , "))
    assert response.json()["error"]["code"] == "geo_required"
    assert len(kt.calls) == 0


def test_missing_offer_is_refused(api: TestClient, kt: respx.MockRouter) -> None:
    kt.get(f"/offers/{OFFER_ID}").respond(404, html="<html>nginx</html>")
    response = api.post("/api/campaigns", json=request())
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "offer_not_found"
    assert writes(kt) == []


def test_forbidden_offer_is_refused(api: TestClient, kt: respx.MockRouter) -> None:
    kt.get(f"/offers/{OFFER_ID}").respond(403, json={"error": "no permission - Offers"})
    response = api.post("/api/campaigns", json=request())
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "offer_forbidden"
    assert writes(kt) == []


@pytest.mark.parametrize("field", ["domain_id", "group_id", "traffic_source_id"])
def test_unknown_reference_is_refused(api: TestClient, kt: respx.MockRouter, field: str) -> None:
    mock_reads(kt)
    response = api.post("/api/campaigns", json=request(**{field: 999}))
    assert response.status_code == 422
    assert response.json()["error"] == {
        "code": "reference_not_found",
        "details": {"field": field, "id": 999},
    }
    assert writes(kt) == []


def test_bad_input_is_validation_error(api: TestClient, kt: respx.MockRouter) -> None:
    assert (
        api.post("/api/campaigns", json=request(name="   ")).json()["error"]["code"]
        == "validation_error"
    )
    assert (
        api.post("/api/campaigns", json=request(offer_id=0)).json()["error"]["code"]
        == "validation_error"
    )
    assert len(kt.calls) == 0


# ---------- сбой на середине: откат и журнал ----------


def test_stream_failure_archives_the_campaign(
    api: TestClient, kt: respx.MockRouter, db_session: Session
) -> None:
    mock_reads(kt)
    routes = mock_writes(kt)
    routes["stream"].side_effect = [
        httpx.Response(200, json={"id": 7001, "name": "GEO - Google", "type": "regular"}),
        httpx.Response(500),
    ]

    response = api.post("/api/campaigns", json=request())

    assert response.status_code == 502
    error = response.json()["error"]
    assert error["code"] == "campaign_create_failed"
    assert error["details"]["step"] == "default_stream"
    assert error["details"]["cause"] == "keitaro_unavailable"
    assert error["details"]["rolled_back"] is True
    assert error["details"]["kt_campaign_id"] == NEW_ID
    assert writes(kt) == [
        "POST /campaigns",
        "POST /streams",
        "POST /streams",
        f"DELETE /campaigns/{NEW_ID}",
    ]
    assert db_session.scalars(select(Campaign)).all() == []  # нашей кампанией её не записываем
    journal = db_session.scalars(select(CampaignCreation)).one()
    assert (journal.status, journal.failed_step, journal.error_code) == (
        "rolled_back",
        "default_stream",
        "keitaro_unavailable",
    )


def test_failed_rollback_is_recorded_for_manual_cleanup(
    api: TestClient, kt: respx.MockRouter, db_session: Session
) -> None:
    mock_reads(kt)
    routes = mock_writes(kt)
    routes["stream"].side_effect = [httpx.Response(400, text="bad stream")]
    routes["delete"].respond(500)

    error = api.post("/api/campaigns", json=request()).json()["error"]

    assert error["code"] == "campaign_create_failed"
    assert error["details"]["step"] == "geo_stream"
    assert error["details"]["cause"] == "keitaro_rejected"
    assert error["details"]["cause_details"]["body"] == "bad stream"
    assert error["details"]["rolled_back"] is False
    journal = db_session.scalars(select(CampaignCreation)).one()
    assert (journal.status, journal.kt_campaign_id) == ("rollback_failed", NEW_ID)


def test_campaign_post_failure_leaves_nothing_to_roll_back(
    api: TestClient, kt: respx.MockRouter, db_session: Session
) -> None:
    mock_reads(kt)
    routes = mock_writes(kt)
    routes["campaign"].respond(400, text="alias is required")

    error = api.post("/api/campaigns", json=request()).json()["error"]

    assert error["code"] == "campaign_create_failed"
    assert error["details"]["step"] == "campaign"
    assert error["details"]["cause_details"]["body"] == "alias is required"
    assert error["details"]["kt_campaign_id"] is None
    assert writes(kt) == ["POST /campaigns"]  # ни потоков, ни отката
    journal = db_session.scalars(select(CampaignCreation)).one()
    assert (journal.status, journal.kt_campaign_id) == ("failed", None)


def test_campaign_response_without_id_leaves_result_unknown(
    api: TestClient, kt: respx.MockRouter, db_session: Session
) -> None:
    mock_reads(kt)
    routes = mock_writes(kt)
    routes["campaign"].respond(200, json={})

    error = api.post("/api/campaigns", json=request()).json()["error"]

    assert error["code"] == "campaign_create_failed"
    assert (error["details"]["step"], error["details"]["cause"]) == (
        "campaign",
        "keitaro_bad_response",
    )
    assert error["details"]["result_unknown"] is True
    assert writes(kt) == ["POST /campaigns"]  # откатывать нечем: id неизвестен
    journal = db_session.scalars(select(CampaignCreation)).one()
    assert (journal.status, journal.kt_campaign_id) == ("unknown_result", None)


@pytest.mark.parametrize(
    ("answer", "status", "unknown"),
    [
        (httpx.Response(400, text="bad"), "failed", False),  # Keitaro явно отказал
        (httpx.Response(401), "failed", False),
        (httpx.Response(500), "unknown_result", True),  # мог успеть создать
        (httpx.ReadTimeout("slow"), "unknown_result", True),  # ответ не дождались
    ],
)
def test_campaign_post_failure_status_depends_on_certainty(
    api: TestClient,
    kt: respx.MockRouter,
    db_session: Session,
    answer: httpx.Response | Exception,
    status: str,
    unknown: bool,
) -> None:
    mock_reads(kt)
    routes = mock_writes(kt)
    routes["campaign"].side_effect = [answer]

    error = api.post("/api/campaigns", json=request()).json()["error"]

    assert error["code"] == "campaign_create_failed"
    assert error["details"]["result_unknown"] is unknown
    assert db_session.scalars(select(CampaignCreation)).one().status == status


# ---------- повтор имени ----------


def test_taken_name_is_refused_before_any_keitaro_request(
    api: TestClient, kt: respx.MockRouter, db_session: Session
) -> None:
    db_session.add(Campaign(kt_campaign_id=42, name=f"{PREFIX}demo", fetched_at=datetime.now(UTC)))
    db_session.commit()

    response = api.post("/api/campaigns", json=request(name="demo"))

    assert response.status_code == 409
    assert response.json()["error"] == {
        "code": "campaign_name_taken",
        "details": {"name": f"{PREFIX}demo"},
    }
    assert len(kt.calls) == 0  # ни одного запроса в Keitaro
    assert db_session.scalars(select(CampaignCreation)).all() == []  # и журнал не заведён


def test_similar_name_is_not_taken(
    api: TestClient, kt: respx.MockRouter, db_session: Session
) -> None:
    db_session.add(Campaign(kt_campaign_id=42, name=f"{PREFIX}demo", fetched_at=datetime.now(UTC)))
    db_session.commit()
    mock_reads(kt)
    mock_writes(kt)
    assert api.post("/api/campaigns", json=request(name="demo2")).status_code == 201


# ---------- справочники и офферы для формы ----------


def test_dictionaries_for_the_form(api: TestClient, kt: respx.MockRouter) -> None:
    mock_reads(kt)
    data = api.get("/api/dictionaries").json()
    assert data["campaign_prefix"] == PREFIX
    assert data["domains"] == [{"id": 1813, "name": "kylovoa.com"}]
    assert data["groups"] == [{"id": 10332, "name": "FORTESTS"}]
    assert data["traffic_sources"] == [{"id": 836, "name": "FORTESTS"}]
    assert data["defaults"] == {"domain_id": 1813, "group_id": 10332, "traffic_source_id": 836}


@pytest.mark.parametrize(
    ("q", "ids"),
    [
        ("", [18813, 1001, 1002]),
        ("1001", [1001]),
        ("sample", [1002]),
        ("EXAMPLE", [1001]),
        ("zzz", []),
    ],
)
def test_offer_search_by_id_and_name(
    api: TestClient, kt: respx.MockRouter, q: str, ids: list[int]
) -> None:
    kt.get("/offers").respond(200, json=fixture("offers.json"))
    assert [o["id"] for o in api.get("/api/offers", params={"q": q}).json()] == ids


def test_offer_check_endpoint(api: TestClient, kt: respx.MockRouter) -> None:
    kt.get("/offers/1001").respond(200, json=fixture("offers.json")[1])
    kt.get("/offers/18815").respond(403, json={"error": "no permission"})
    kt.get("/offers/123").respond(404, html="<html>nginx</html>")

    ok = api.get("/api/offers/1001")
    assert ok.json() == {
        "id": 1001,
        "name": "1001 Example Product [EX-DE] landing",
    }
    assert api.get("/api/offers/18815").json()["error"]["code"] == "offer_forbidden"
    assert api.get("/api/offers/123").json()["error"]["code"] == "offer_not_found"
