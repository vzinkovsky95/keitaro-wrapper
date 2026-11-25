"""Логи: что пишется (запросы, записи, отказы стража, ошибки) и что не пишется никогда (ключ)."""

import logging

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from app.config import Settings
from app.errors import AppError
from app.keitaro import KeitaroClient
from tests.helpers import KEY, PREFIX, foreign_campaign, own_campaign


def lines(caplog: pytest.LogCaptureFixture) -> list[tuple[str, str]]:
    return [(r.levelname, r.getMessage()) for r in caplog.records if r.name.startswith("app")]


def test_requests_writes_refusals_and_errors_are_logged_without_the_key(
    settings: Settings, kt: respx.MockRouter, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger="app")
    client = KeitaroClient(settings)
    kt.get("/campaigns/1").respond(200, json=own_campaign(1))
    kt.get("/campaigns/2").respond(200, json=foreign_campaign(2))
    kt.delete("/campaigns/1").respond(200)
    # тело отказа с ключом внутри (вдруг сервер вернёт его эхом) в лог не должно попасть
    kt.post("/campaigns").respond(400, text=f"bad key {KEY}")
    kt.get("/domains").mock(side_effect=httpx.ConnectError(f"boom {KEY}"))

    client.campaigns.delete(1)
    for action in (
        lambda: client.campaigns.delete(2),
        lambda: client.campaigns.create({"name": f"{PREFIX}x"}),
        client.dictionaries.domains,
    ):
        with pytest.raises(AppError):
            action()
    client.close()

    text = "\n".join(f"{level} {message}" for level, message in lines(caplog))
    assert "INFO keitaro read GET /campaigns/1 -> 200 ok" in text
    assert "INFO keitaro write DELETE /campaigns/1 -> 200 ok" in text
    assert "WARNING keitaro write POST /campaigns -> 400 failed" in text
    assert "WARNING keitaro read GET /domains -> ConnectError failed" in text
    assert "WARNING guard refused write resource=campaign id=2 code=campaign_not_own" in text
    assert KEY not in caplog.text


def test_api_errors_are_logged_with_their_code(
    api: TestClient, kt: respx.MockRouter, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger="app")
    kt.get("/offers/5").respond(401, json={"error": "Unauthorized"})

    api.get("/api/offers/5")
    api.get("/api/campaigns/999999")

    messages = lines(caplog)
    assert (
        "ERROR",
        "error code=keitaro_unauthorized status=502 GET /api/offers/5",
    ) in messages
    assert (
        "WARNING",
        "error code=campaign_not_found status=404 GET /api/campaigns/999999",
    ) in messages
    assert KEY not in caplog.text
