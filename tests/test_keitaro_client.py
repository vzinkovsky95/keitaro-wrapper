"""Клиент Keitaro: чтение, разбор ошибок, страж записи.

Живой Keitaro тесты не трогают никогда: все ответы подставляет respx, а образцы
тел лежат в tests/fixtures (урезанные и обезличенные копии замеров песочницы).
"""

import json
from collections.abc import Iterator

import httpx
import pytest
import respx

from app.config import Settings
from app.errors import AppError, ErrorCode
from app.keitaro import KeitaroClient
from app.keitaro.guard import ResourceType, WriteGuard
from app.keitaro.http import KeitaroHttp
from app.keitaro.offers import OfferAccess
from tests.helpers import KEY, PREFIX, fixture, foreign_campaign, own_campaign


@pytest.fixture
def client(settings: Settings, kt: respx.MockRouter) -> Iterator[KeitaroClient]:
    c = KeitaroClient(settings)
    yield c
    c.close()


# ---------- чтение ----------


def test_reads_parse_probe_shapes(client: KeitaroClient, kt: respx.MockRouter) -> None:
    kt.get("/domains").respond(200, json=fixture("domains.json"))
    kt.get("/traffic_sources").respond(200, json=fixture("traffic_sources.json"))
    groups = kt.get("/groups", params={"type": "campaigns"}).respond(
        200, json=fixture("groups_campaigns.json")
    )
    kt.get("/offers").respond(200, json=fixture("offers.json"))
    kt.get("/campaigns/1001").respond(200, json=fixture("campaign_example.json"))
    kt.get("/campaigns/1001/streams").respond(200, json=fixture("streams_example.json"))
    kt.get("/streams/2002").respond(200, json=fixture("streams_example.json")[1])

    assert client.dictionaries.domains()[0]["id"] == 1813
    assert client.dictionaries.traffic_sources()[0]["id"] == 836
    assert client.dictionaries.campaign_groups()[0]["name"] == "FORTESTS"
    assert groups.called
    assert [o["id"] for o in client.offers.all()] == [18813, 1001, 1002]
    assert client.campaigns.get(1001)["name"] == "test_example_campaign"
    streams = client.streams.of_campaign(1001)
    assert [s["type"] for s in streams] == ["regular", "default"]
    assert client.streams.get(2002)["offers"][0]["offer_id"] == 18813


def test_campaigns_passes_offset_and_limit(client: KeitaroClient, kt: respx.MockRouter) -> None:
    route = kt.get("/campaigns", params={"offset": 20, "limit": 10}).respond(200, json=[])
    assert client.campaigns.page(offset=20, limit=10) == []
    assert route.called


def test_requests_carry_user_agent_and_key(client: KeitaroClient, kt: respx.MockRouter) -> None:
    route = kt.get("/domains").respond(200, json=[])
    client.dictionaries.domains()
    headers = route.calls.last.request.headers
    assert headers["user-agent"] == "unit-test-agent/1.0"
    assert headers["api-key"] == KEY


# ---------- оффер по id: 200 / 403 / 404 — это ответ, а не ошибка ----------


def test_offer_visible(client: KeitaroClient, kt: respx.MockRouter) -> None:
    kt.get("/offers/18813").respond(200, json=fixture("offers.json")[0])
    result = client.offers.get(18813)
    assert result.access is OfferAccess.VISIBLE
    assert result.offer is not None and "Flexacil" in result.offer["name"]


def test_offer_forbidden_is_not_an_error(client: KeitaroClient, kt: respx.MockRouter) -> None:
    body = {"error": "You have no permission to access this page - Offers"}
    kt.get("/offers/18815").respond(403, json=body)
    result = client.offers.get(18815)
    assert result.access is OfferAccess.FORBIDDEN
    assert result.offer is None


def test_offer_missing_html_404(client: KeitaroClient, kt: respx.MockRouter) -> None:
    kt.get("/offers/123").respond(404, html="<html>nginx 404</html>")
    assert client.offers.get(123).access is OfferAccess.MISSING


def test_offer_lookup_still_raises_on_server_error(
    client: KeitaroClient, kt: respx.MockRouter
) -> None:
    kt.get("/offers/1").respond(500)
    with pytest.raises(AppError) as err:
        client.offers.get(1)
    assert err.value.code is ErrorCode.KEITARO_UNAVAILABLE


# ---------- разбор ошибок ----------


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (401, ErrorCode.KEITARO_UNAUTHORIZED),
        (404, ErrorCode.KEITARO_NOT_FOUND),
        (400, ErrorCode.KEITARO_REJECTED),
        (406, ErrorCode.KEITARO_REJECTED),
        (500, ErrorCode.KEITARO_UNAVAILABLE),
        (502, ErrorCode.KEITARO_UNAVAILABLE),
    ],
)
def test_http_status_maps_to_our_code(
    client: KeitaroClient, kt: respx.MockRouter, status: int, code: ErrorCode
) -> None:
    kt.get("/domains").respond(status, text="whatever")
    with pytest.raises(AppError) as err:
        client.dictionaries.domains()
    assert err.value.code is code
    assert err.value.details["status"] == status


def test_403_with_json_is_keitaro_forbidden(client: KeitaroClient, kt: respx.MockRouter) -> None:
    kt.get("/domains").respond(403, json={"error": "You have no permission to access this page"})
    with pytest.raises(AppError) as err:
        client.dictionaries.domains()
    assert err.value.code is ErrorCode.KEITARO_FORBIDDEN


def test_403_from_nginx_means_server_is_closed_not_missing_rights(
    client: KeitaroClient, kt: respx.MockRouter
) -> None:
    kt.get("/domains").respond(403, html="<html><h1>403 Forbidden</h1>nginx</html>")
    with pytest.raises(AppError) as err:
        client.dictionaries.domains()
    assert err.value.code is ErrorCode.KEITARO_UNAVAILABLE
    assert err.value.details["status"] == 403


def test_nginx_403_on_offer_is_not_a_forbidden_offer(
    client: KeitaroClient, kt: respx.MockRouter
) -> None:
    """Закрытый сервер не должен выглядеть как «оффер скрыт от роли»."""
    kt.get("/offers/1001").respond(403, html="<html>nginx</html>")
    with pytest.raises(AppError) as err:
        client.offers.get(1001)
    assert err.value.code is ErrorCode.KEITARO_UNAVAILABLE


def test_network_failure_is_unavailable(client: KeitaroClient, kt: respx.MockRouter) -> None:
    kt.get("/domains").mock(side_effect=httpx.ConnectTimeout("timeout"))
    with pytest.raises(AppError) as err:
        client.dictionaries.domains()
    assert err.value.code is ErrorCode.KEITARO_UNAVAILABLE


def test_non_json_body_is_bad_response(client: KeitaroClient, kt: respx.MockRouter) -> None:
    kt.get("/domains").respond(200, html="<html>login page</html>")
    with pytest.raises(AppError) as err:
        client.dictionaries.domains()
    assert err.value.code is ErrorCode.KEITARO_BAD_RESPONSE


def test_wrong_json_shape_is_bad_response(client: KeitaroClient, kt: respx.MockRouter) -> None:
    kt.get("/domains").respond(200, json={"not": "a list"})
    with pytest.raises(AppError) as err:
        client.dictionaries.domains()
    assert err.value.code is ErrorCode.KEITARO_BAD_RESPONSE


def test_error_details_never_contain_the_key(client: KeitaroClient, kt: respx.MockRouter) -> None:
    kt.get("/domains").respond(401, text=f"bad key {KEY}")
    with pytest.raises(AppError) as err:
        client.dictionaries.domains()
    assert KEY not in json.dumps(err.value.details)


# ---------- страж записи ----------


def test_delete_own_campaign_goes_through(client: KeitaroClient, kt: respx.MockRouter) -> None:
    kt.get("/campaigns/7").respond(200, json=own_campaign(7))
    delete = kt.delete("/campaigns/7").respond(200)
    client.campaigns.delete(7)
    assert delete.call_count == 1


def test_delete_foreign_campaign_is_blocked(client: KeitaroClient, kt: respx.MockRouter) -> None:
    kt.get("/campaigns/8").respond(200, json=foreign_campaign(8))
    delete = kt.delete("/campaigns/8").respond(200)
    with pytest.raises(AppError) as err:
        client.campaigns.delete(8)
    assert err.value.code is ErrorCode.CAMPAIGN_NOT_OWN
    assert not delete.called


def test_create_campaign_requires_prefix_in_name(
    client: KeitaroClient, kt: respx.MockRouter
) -> None:
    post = kt.post("/campaigns").respond(200, json={"id": 1})
    with pytest.raises(AppError) as err:
        client.campaigns.create({"name": "no_prefix_campaign"})
    assert err.value.code is ErrorCode.CAMPAIGN_NOT_OWN
    assert not post.called
    assert client.campaigns.create({"name": f"{PREFIX}new"}) == {"id": 1}
    assert post.call_count == 1


def test_create_stream_in_foreign_campaign_is_blocked(
    client: KeitaroClient, kt: respx.MockRouter
) -> None:
    kt.get("/campaigns/9").respond(200, json=foreign_campaign(9))
    post = kt.post("/streams").respond(200, json={"id": 1})
    with pytest.raises(AppError) as err:
        client.streams.create({"campaign_id": 9, "name": "x"})
    assert err.value.code is ErrorCode.CAMPAIGN_NOT_OWN
    assert not post.called


def test_create_stream_without_campaign_id_is_blocked(
    client: KeitaroClient, kt: respx.MockRouter
) -> None:
    post = kt.post("/streams").respond(200, json={"id": 1})
    with pytest.raises(AppError) as err:
        client.streams.create({"name": "x"})
    assert err.value.code is ErrorCode.CAMPAIGN_NOT_OWN
    assert not post.called


def test_update_stream_checks_campaign_of_the_stream(
    client: KeitaroClient, kt: respx.MockRouter
) -> None:
    kt.get("/streams/50").respond(200, json={"id": 50, "campaign_id": 10})
    kt.get("/campaigns/10").respond(200, json=own_campaign(10))
    put = kt.put("/streams/50").respond(200, json={"id": 50})
    assert client.streams.update(50, {"name": "renamed"}) == {"id": 50}
    assert put.call_count == 1


def test_update_stream_of_foreign_campaign_is_blocked(
    client: KeitaroClient, kt: respx.MockRouter
) -> None:
    kt.get("/streams/51").respond(200, json={"id": 51, "campaign_id": 11})
    kt.get("/campaigns/11").respond(200, json=foreign_campaign(11))
    put = kt.put("/streams/51").respond(200, json={"id": 51})
    with pytest.raises(AppError) as err:
        client.streams.update(51, {"name": "x"})
    assert err.value.code is ErrorCode.CAMPAIGN_NOT_OWN
    assert not put.called


def test_update_stream_cannot_move_it_to_foreign_campaign(
    client: KeitaroClient, kt: respx.MockRouter
) -> None:
    kt.get("/streams/52").respond(200, json={"id": 52, "campaign_id": 12})
    kt.get("/campaigns/12").respond(200, json=own_campaign(12))
    kt.get("/campaigns/13").respond(200, json=foreign_campaign(13))
    put = kt.put("/streams/52").respond(200, json={"id": 52})
    with pytest.raises(AppError) as err:
        client.streams.update(52, {"campaign_id": 13})
    assert err.value.code is ErrorCode.CAMPAIGN_NOT_OWN
    assert not put.called


def test_write_is_not_sent_when_guard_lookup_fails(
    client: KeitaroClient, kt: respx.MockRouter
) -> None:
    kt.get("/campaigns/14").respond(500)
    delete = kt.delete("/campaigns/14").respond(200)
    with pytest.raises(AppError) as err:
        client.campaigns.delete(14)
    assert err.value.code is ErrorCode.KEITARO_UNAVAILABLE
    assert not delete.called


def test_campaign_without_name_is_not_trusted(client: KeitaroClient, kt: respx.MockRouter) -> None:
    kt.get("/campaigns/15").respond(200, json={"id": 15})
    delete = kt.delete("/campaigns/15").respond(200)
    with pytest.raises(AppError) as err:
        client.campaigns.delete(15)
    assert err.value.code is ErrorCode.CAMPAIGN_NOT_OWN
    assert not delete.called


def test_only_get_requests_for_foreign_campaign_attempt(
    client: KeitaroClient, kt: respx.MockRouter
) -> None:
    """Страж сам ничего не пишет: на чужой кампании в Keitaro уходит ровно один GET."""
    get = kt.get("/campaigns/16").respond(200, json=foreign_campaign(16))
    with pytest.raises(AppError):
        client.campaigns.delete(16)
    assert [c.request.method for c in kt.calls] == ["GET"]
    assert get.call_count == 1


# ---------- реестр стража: тип без правила — запись запрещена ----------

_TYPES_WITH_RULES = {ResourceType.CAMPAIGN, ResourceType.STREAM}


@pytest.mark.parametrize("resource", [t for t in ResourceType if t not in _TYPES_WITH_RULES])
def test_resource_without_rule_is_refused_and_nothing_is_sent(
    settings: Settings, kt: respx.MockRouter, resource: ResourceType
) -> None:
    guard = WriteGuard(KeitaroHttp(settings), PREFIX)
    with pytest.raises(AppError) as err:
        guard.check(resource, existing_id=1, body={"name": f"{PREFIX}x"})
    assert err.value.code is ErrorCode.RESOURCE_NOT_WRITABLE
    assert err.value.details == {"resource": resource.value}
    assert len(kt.calls) == 0  # ни GET, ни записи
