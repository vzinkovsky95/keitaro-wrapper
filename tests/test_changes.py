"""Сравнение потока со снимком: меняется только то, что значимо; шум и порядок не считаются."""

import copy
from typing import Any

import pytest

from app.editor.changes import FIELDS, changed_fields
from tests.helpers import fixture

OFFER_STREAM = fixture("streams_example.json")[1]  # поток с оффером и пустыми фильтрами
GEO_STREAM = fixture("streams_example.json")[0]  # фильтр страны со строкой в payload


def tweak(base: dict[str, Any], **changes: Any) -> dict[str, Any]:
    return {**copy.deepcopy(base), **changes}


def two_offers() -> dict[str, Any]:
    stream = copy.deepcopy(OFFER_STREAM)
    first = stream["offers"][0]
    stream["offers"] = [first, {**first, "id": first["id"] + 1, "offer_id": 1001, "share": 0}]
    return stream


def test_identical_streams_have_no_changes() -> None:
    assert changed_fields(OFFER_STREAM, copy.deepcopy(OFFER_STREAM)) == []
    assert changed_fields(GEO_STREAM, copy.deepcopy(GEO_STREAM)) == []


@pytest.mark.parametrize(
    "noise",
    [
        {"updated_at": "2099-01-01 00:00:00"},
        {"created_at": "2000-01-01 00:00:00"},
        {"comments": "новая заметка"},
        {"weight": 77},
        {"collect_clicks": False},
        {"offer_selection": "after_click"},
        {"id": 999, "campaign_id": 999},
    ],
)
def test_service_fields_are_not_changes(noise: dict[str, Any]) -> None:
    assert changed_fields(OFFER_STREAM, tweak(OFFER_STREAM, **noise)) == []


def test_ids_and_timestamps_inside_offers_and_filters_are_not_changes() -> None:
    offers = [
        {**o, "id": 1, "stream_id": 2, "updated_at": "2099", "created_at": "2000"}
        for o in OFFER_STREAM["offers"]
    ]
    assert changed_fields(OFFER_STREAM, tweak(OFFER_STREAM, offers=offers)) == []
    filters = [{**f, "id": 1, "stream_id": 2, "oid": 3} for f in GEO_STREAM["filters"]]
    assert changed_fields(GEO_STREAM, tweak(GEO_STREAM, filters=filters)) == []


def test_offer_order_does_not_matter() -> None:
    stream = two_offers()
    reordered = tweak(stream, offers=list(reversed(stream["offers"])))
    assert changed_fields(stream, reordered) == []


@pytest.mark.parametrize(
    "mutate",
    [
        lambda s: s["offers"][0].update(share=60),
        lambda s: s["offers"][0].update(state="disabled"),
        lambda s: s["offers"][0].update(offer_id=555),
        lambda s: s["offers"].append({"id": 9, "offer_id": 777, "state": "active", "share": 0}),
        lambda s: s["offers"].clear(),
    ],
)
def test_offer_changes_are_detected(mutate: Any) -> None:
    changed = copy.deepcopy(OFFER_STREAM)
    mutate(changed)
    assert changed_fields(OFFER_STREAM, changed) == ["offers"]


def test_country_filter_string_and_array_are_the_same() -> None:
    as_list = tweak(GEO_STREAM, filters=[{**GEO_STREAM["filters"][0], "payload": ["DE"]}])
    assert GEO_STREAM["filters"][0]["payload"] == "DE"  # в Keitaro бывает строкой
    assert changed_fields(GEO_STREAM, as_list) == []


def test_country_filter_order_does_not_matter() -> None:
    one = tweak(
        GEO_STREAM, filters=[{"name": "country", "mode": "accept", "payload": ["RU", "US"]}]
    )
    two = tweak(
        GEO_STREAM, filters=[{"name": "country", "mode": "accept", "payload": ["US", "RU"]}]
    )
    assert changed_fields(one, two) == []


@pytest.mark.parametrize(
    "new_filters",
    [
        [{"name": "country", "mode": "reject", "payload": ["DE"]}],  # режим
        [{"name": "country", "mode": "accept", "payload": ["DE", "US"]}],  # состав стран
        [{"name": "country", "mode": "accept", "payload": "FR"}],  # другая страна
        [],  # фильтр убрали
        [
            *GEO_STREAM["filters"],
            {"name": "device", "mode": "accept", "payload": ["mobile"]},
        ],  # добавили
    ],
)
def test_filter_changes_are_detected(new_filters: list[dict[str, Any]]) -> None:
    assert changed_fields(GEO_STREAM, tweak(GEO_STREAM, filters=new_filters)) == ["filters"]


@pytest.mark.parametrize("empty", [None, False])
def test_filter_or_empty_equals_missing(empty: Any) -> None:
    bare = {k: v for k, v in OFFER_STREAM.items() if k != "filter_or"}
    assert changed_fields(bare, tweak(OFFER_STREAM, filter_or=empty)) == []


@pytest.mark.parametrize("empty", [None, {}])
def test_action_options_empty_equals_missing(empty: Any) -> None:
    bare = {k: v for k, v in OFFER_STREAM.items() if k != "action_options"}
    assert changed_fields(bare, tweak(OFFER_STREAM, action_options=empty)) == []


def test_action_options_key_order_does_not_matter() -> None:
    one = tweak(OFFER_STREAM, action_options={"folder": "x", "mode": "y"})
    two = tweak(OFFER_STREAM, action_options={"mode": "y", "folder": "x"})
    assert changed_fields(one, two) == []


def test_empty_and_missing_values_are_equal() -> None:
    bare = {k: v for k, v in OFFER_STREAM.items() if k not in ("filters", "action_payload")}
    explicit = tweak(OFFER_STREAM, filters=[], action_payload="")
    assert changed_fields(bare, explicit) == []
    assert changed_fields(tweak(OFFER_STREAM, action_payload=None), explicit) == []


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("action_type", "action"),
        ("action_payload", "https://example.com/"),
        ("action_options", {"folder": "other"}),
        ("filter_or", True),
        ("schema", "redirect"),
        ("type", "regular"),
        ("position", 7),
        ("state", "disabled"),
    ],
)
def test_scalar_changes_are_detected(field: str, value: Any) -> None:
    assert changed_fields(OFFER_STREAM, tweak(OFFER_STREAM, **{field: value})) == [field]


def test_names_come_in_a_fixed_order() -> None:
    changed = tweak(OFFER_STREAM, state="disabled", position=9, filters=[{"name": "x"}])
    changed["offers"] = []
    assert changed_fields(OFFER_STREAM, changed) == ["offers", "filters", "position", "state"]
    assert list(FIELDS) == [
        "offers",
        "filters",
        "filter_or",
        "action_type",
        "action_payload",
        "action_options",
        "schema",
        "type",
        "position",
        "state",
    ]
