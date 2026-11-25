"""«Fetch campaigns from KT»: список наших кампаний из Keitaro и импорт. Всё на моке."""

from typing import Any

import respx
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.main import app
from app.models import Campaign
from tests.helpers import BASE_PATH, PREFIX, fixture


def kt_campaign(campaign_id: int, name: str) -> dict[str, Any]:
    return {**fixture("campaign_example.json"), "id": campaign_id, "name": name}


def calls(kt: respx.MockRouter) -> list[str]:
    return [f"{c.request.method} {c.request.url.path.removeprefix(BASE_PATH)}" for c in kt.calls]


def page_size(settings: Settings, size: int) -> None:
    app.dependency_overrides[get_settings] = lambda: settings.model_copy(
        update={"keitaro_page_size": size}
    )


def mock_campaign(kt: respx.MockRouter, campaign_id: int, name: str) -> respx.Route:
    """Кампания и всё, что читает первый Fetch."""
    kt.get(f"/campaigns/{campaign_id}").respond(200, json=kt_campaign(campaign_id, name))
    kt.get("/offers").respond(200, json=fixture("offers.json"))
    return kt.get(f"/campaigns/{campaign_id}/streams").respond(
        200, json=fixture("streams_example.json")
    )


def test_list_reads_all_pages_and_shows_only_our_unknown_campaigns(
    api: TestClient, kt: respx.MockRouter, db_session: Session, settings: Settings
) -> None:
    page_size(settings, 2)
    db_session.add(Campaign(kt_campaign_id=3, name=f"{PREFIX}known"))
    db_session.commit()
    pages = {
        0: [kt_campaign(5, f"{PREFIX}twin"), kt_campaign(4, "someone_else")],
        2: [kt_campaign(3, f"{PREFIX}known"), kt_campaign(2, f"{PREFIX}twin")],
        4: [kt_campaign(1, f"{PREFIX}old")],
    }
    for offset, page in pages.items():
        kt.get("/campaigns", params={"offset": offset, "limit": 2}).respond(200, json=page)

    response = api.post("/api/keitaro-campaigns")

    assert response.json() == [
        {"kt_campaign_id": 5, "name": f"{PREFIX}twin"},
        {"kt_campaign_id": 2, "name": f"{PREFIX}twin"},
        {"kt_campaign_id": 1, "name": f"{PREFIX}old"},
    ]
    assert len(kt.calls) == 3


def test_list_stops_if_keitaro_ignores_the_offset(
    api: TestClient, kt: respx.MockRouter, settings: Settings
) -> None:
    page_size(settings, 1)
    kt.get("/campaigns").respond(200, json=[kt_campaign(1, f"{PREFIX}a")])
    assert len(api.post("/api/keitaro-campaigns").json()) == 1
    assert len(kt.calls) == 2


def test_import_adds_the_campaign_and_fetches_it(
    api: TestClient, kt: respx.MockRouter, db_session: Session
) -> None:
    mock_campaign(kt, 77, f"{PREFIX}imported")

    response = api.post("/api/campaigns/import", json={"kt_campaign_id": 77})

    ours = db_session.scalars(select(Campaign)).one()
    assert response.status_code == 201
    assert response.json() == {"campaign": {"local_id": ours.id}, "fetch_error": None}
    assert (ours.kt_campaign_id, ours.name) == (77, f"{PREFIX}imported")
    assert ours.fetched_at is not None
    assert calls(kt) == ["GET /campaigns/77", "GET /campaigns/77/streams", "GET /offers"]
    assert len(api.get(f"/api/campaigns/{ours.id}").json()["streams"]) == 2


def test_import_accepts_a_name_that_is_already_in_the_list(
    api: TestClient, kt: respx.MockRouter, db_session: Session
) -> None:
    db_session.add(Campaign(kt_campaign_id=1, name=f"{PREFIX}twin"))
    db_session.commit()
    mock_campaign(kt, 2, f"{PREFIX}twin")
    assert api.post("/api/campaigns/import", json={"kt_campaign_id": 2}).status_code == 201
    listed = api.get("/api/campaigns").json()
    assert [(c["kt_campaign_id"], c["name"]) for c in listed] == [
        (2, f"{PREFIX}twin"),
        (1, f"{PREFIX}twin"),
    ]


def test_import_of_a_foreign_campaign_is_refused(
    api: TestClient, kt: respx.MockRouter, db_session: Session
) -> None:
    mock_campaign(kt, 9, "someone_else")
    response = api.post("/api/campaigns/import", json={"kt_campaign_id": 9})
    assert response.json()["error"]["code"] == "campaign_not_own"
    assert db_session.scalars(select(Campaign)).all() == []
    assert calls(kt) == ["GET /campaigns/9"]


def test_import_twice_returns_the_same_row_without_requests(
    api: TestClient, kt: respx.MockRouter
) -> None:
    mock_campaign(kt, 77, f"{PREFIX}imported")
    first = api.post("/api/campaigns/import", json={"kt_campaign_id": 77}).json()
    before = len(kt.calls)
    assert api.post("/api/campaigns/import", json={"kt_campaign_id": 77}).json() == first
    assert len(kt.calls) == before


def test_failed_fetch_after_import_keeps_the_campaign(
    api: TestClient, kt: respx.MockRouter, db_session: Session
) -> None:
    mock_campaign(kt, 77, f"{PREFIX}imported").respond(500)
    response = api.post("/api/campaigns/import", json={"kt_campaign_id": 77})
    assert response.json()["fetch_error"] == "keitaro_unavailable"
    assert db_session.scalars(select(Campaign)).one().fetched_at is None
