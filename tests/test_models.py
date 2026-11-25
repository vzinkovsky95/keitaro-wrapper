"""Модель редактора в базе: уникальность, CHECK-инварианты и каскадное удаление.

Проверяем сами ограничения Postgres — они последняя линия защиты, если код ошибётся.
Тесты идут в транзакции с откатом; каждое «плохое» действие — во вложенной транзакции.
"""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Campaign, Offer, Stream, StreamOffer


def make_campaign(session: Session, name: str = "test_unit_a", kt_id: int = 1) -> Campaign:
    campaign = Campaign(kt_campaign_id=kt_id, name=name, fetched_at=datetime.now(UTC))
    session.add(campaign)
    session.flush()
    return campaign


def make_stream(session: Session, campaign: Campaign, kt_id: int = 10) -> Stream:
    stream = Stream(
        campaign_id=campaign.id,
        kt_stream_id=kt_id,
        name="Default",
        type="default",
        position=1,
        kt_snapshot={"id": kt_id},
    )
    session.add(stream)
    session.flush()
    return stream


def link_fields(**overrides: Any) -> dict[str, Any]:
    fields: dict[str, Any] = {
        "kt_offer_id": 500,
        "kt_link_id": None,
        "published_state": None,
        "published_share": None,
        "desired_active": True,
        "desired_share": 100,
        "pinned": False,
    }
    return {**fields, **overrides}


@pytest.fixture
def stream(db_session: Session) -> Stream:
    db_session.add(Offer(kt_offer_id=500, name=None))
    db_session.add(Offer(kt_offer_id=501, name="Known"))
    return make_stream(db_session, make_campaign(db_session))


def add_link(session: Session, stream: Stream, **overrides: Any) -> StreamOffer:
    row = StreamOffer(stream_id=stream.id, **link_fields(**overrides))
    session.add(row)
    session.flush()
    return row


def refused(session: Session, action: Callable[[], object]) -> None:
    with pytest.raises(IntegrityError), session.begin_nested():
        action()


def test_valid_link_states_are_accepted(db_session: Session, stream: Stream) -> None:
    add_link(db_session, stream)  # добавлен у нас, в Keitaro нет
    add_link(
        db_session,
        stream,
        kt_offer_id=501,
        kt_link_id=9001,
        published_state="active",
        published_share=46,  # «кривая» доля из Keitaro хранится как есть
        desired_share=46,
        pinned=True,
    )
    assert db_session.scalar(select(func.count()).select_from(StreamOffer)) == 2


def test_campaign_is_identified_by_keitaro_id_not_by_name(db_session: Session) -> None:
    make_campaign(db_session, name="test_unit_same", kt_id=1)
    make_campaign(db_session, name="test_unit_same", kt_id=2)  # имена могут повторяться
    refused(db_session, lambda: make_campaign(db_session, name="test_unit_other", kt_id=2))


def test_same_offer_twice_in_one_stream_is_refused(db_session: Session, stream: Stream) -> None:
    add_link(db_session, stream)
    refused(db_session, lambda: add_link(db_session, stream))


def test_same_offer_in_two_streams_is_fine(db_session: Session, stream: Stream) -> None:
    other = make_stream(db_session, db_session.get(Campaign, stream.campaign_id), kt_id=11)
    add_link(db_session, stream)
    add_link(db_session, other)


def test_keitaro_link_id_is_unique(db_session: Session, stream: Stream) -> None:
    add_link(db_session, stream, kt_link_id=7, published_state="active", published_share=100)
    refused(
        db_session,
        lambda: add_link(
            db_session,
            stream,
            kt_offer_id=501,
            kt_link_id=7,
            published_state="active",
            published_share=100,
        ),
    )


@pytest.mark.parametrize(
    "bad",
    [
        {"published_state": "active"},  # состояние без доли
        {"published_share": 10},  # доля без состояния
        {"published_state": "weird", "published_share": 10},
        {"desired_share": 101},
        {"desired_share": -1},
        {"desired_active": False, "desired_share": 10},  # убранный оффер с долей
        {"desired_active": False, "desired_share": 0, "pinned": True},  # закреплён убранный
    ],
)
def test_invariants_are_enforced_by_the_database(
    db_session: Session, stream: Stream, bad: dict[str, Any]
) -> None:
    refused(db_session, lambda: add_link(db_session, stream, **bad))


def test_removed_offer_with_zero_share_is_accepted(db_session: Session, stream: Stream) -> None:
    add_link(db_session, stream, desired_active=False, desired_share=0)


def test_link_needs_a_known_offer_row(db_session: Session, stream: Stream) -> None:
    refused(db_session, lambda: add_link(db_session, stream, kt_offer_id=99999))


def test_deleting_campaign_removes_streams_and_links(db_session: Session, stream: Stream) -> None:
    add_link(db_session, stream)
    db_session.execute(delete(Campaign))
    assert db_session.scalar(select(func.count()).select_from(Stream)) == 0
    assert db_session.scalar(select(func.count()).select_from(StreamOffer)) == 0
    assert db_session.scalar(select(func.count()).select_from(Offer)) == 2  # кэш офферов остаётся
