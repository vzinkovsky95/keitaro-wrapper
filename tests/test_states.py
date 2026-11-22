"""Цвет потока: жёлтый / синий / оранжевый / белый вычисляются из полей, ничего не хранится."""

from datetime import UTC, datetime, timedelta

import pytest

from app.states import (
    LinkHalves,
    StreamColor,
    has_unfetched_changes,
    link_is_dirty,
    stream_color,
)

NOW = datetime(2026, 11, 22, 12, 0, tzinfo=UTC)


def link(state: str | None, share: int | None, active: bool, desired: int) -> LinkHalves:
    return LinkHalves(state, share, active, desired)


CLEAN = link("active", 50, True, 50)
DIRTY = link(None, None, True, 50)  # добавлен у нас, в Keitaro ещё нет


@pytest.mark.parametrize(
    ("the_link", "dirty"),
    [
        (link("active", 50, True, 50), False),  # совпадает
        (link("active", 46, True, 46), False),  # «кривая» доля из Keitaro — не наша забота
        (link("active", 50, True, 40), True),  # поменяли долю
        (link(None, None, True, 50), True),  # добавили
        (link(None, None, True, 0), True),  # добавили, но доля 0 — всё равно новая связка
        (link("active", 50, False, 0), True),  # убрали (Remove до Push)
        (link(None, None, False, 0), False),  # убрана и уже опубликована: серая в архиве
        (link("disabled", 30, False, 0), False),  # disabled в Keitaro = убрана у нас
        (link("disabled", 30, True, 50), True),  # вернули (Bring back) связку, что disabled
    ],
)
def test_link_is_dirty(the_link: LinkHalves, dirty: bool) -> None:
    assert link_is_dirty(the_link) is dirty


@pytest.mark.parametrize(
    ("changed", "fetched", "blue"),
    [
        (None, NOW, False),  # сигнала нет
        (None, None, False),
        (NOW, None, True),  # сигнал есть, Fetch не делали ни разу
        (NOW + timedelta(seconds=1), NOW, True),  # поменяли позже Fetch
        (NOW, NOW, False),  # одновременно — уже подтянуто
        (NOW - timedelta(seconds=1), NOW, False),  # поменяли раньше Fetch
    ],
)
def test_has_unfetched_changes(
    changed: datetime | None, fetched: datetime | None, blue: bool
) -> None:
    assert has_unfetched_changes(changed, fetched) is blue


def test_colors() -> None:
    later = NOW + timedelta(minutes=1)
    assert stream_color([CLEAN]) is StreamColor.WHITE
    assert stream_color([]) is StreamColor.WHITE  # поток без офферов
    assert stream_color([CLEAN, DIRTY]) is StreamColor.YELLOW
    assert stream_color([CLEAN], kt_changed_at=later, fetched_at=NOW) is StreamColor.BLUE
    assert stream_color([CLEAN, DIRTY], kt_changed_at=later, fetched_at=NOW) is StreamColor.ORANGE
    assert stream_color([CLEAN, DIRTY], kt_changed_at=NOW, fetched_at=NOW) is StreamColor.YELLOW
