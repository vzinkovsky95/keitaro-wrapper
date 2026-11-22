"""Состояние потока (цвет) — вычисляется, а не хранится.

  жёлтый  — у нас есть неотправленное: желаемое ≠ опубликованное;
  синий   — в Keitaro есть неподтянутое: kt_changed_at > fetched_at (сигнал расширения);
  оранжевый — оба сразу (конфликт, Push заблокирован);
  белый   — расхождений нет.

Чистые функции: берут значения полей связок и дат, ничего не читают из базы.
Связка в Keitaro со state=disabled для нас то же, что «убранная»: опубликованное = 0.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class StreamColor(StrEnum):
    WHITE = "white"
    YELLOW = "yellow"
    BLUE = "blue"
    ORANGE = "orange"


@dataclass(frozen=True)
class LinkHalves:
    """Две половины связки поток–оффер (поля таблицы stream_offers)."""

    published_state: str | None  # active | disabled | None (в Keitaro связки нет)
    published_share: int | None
    desired_active: bool
    desired_share: int


def link_is_dirty(link: LinkHalves) -> bool:
    published_active = link.published_state == "active"
    if published_active != link.desired_active:
        return True  # добавили, убрали или вернули — в Keitaro иначе
    return link.desired_active and link.published_share != link.desired_share


def has_unpublished_changes(links: Iterable[LinkHalves]) -> bool:
    return any(link_is_dirty(link) for link in links)


def has_unfetched_changes(kt_changed_at: datetime | None, fetched_at: datetime | None) -> bool:
    """Синий: сигнал «в Keitaro поменяли» позже последнего Fetch. Сигнала нет — не синий."""
    if kt_changed_at is None:
        return False
    return fetched_at is None or kt_changed_at > fetched_at


def stream_color(
    links: Iterable[LinkHalves],
    *,
    kt_changed_at: datetime | None = None,
    fetched_at: datetime | None = None,
) -> StreamColor:
    yellow = has_unpublished_changes(links)
    blue = has_unfetched_changes(kt_changed_at, fetched_at)
    if yellow and blue:
        return StreamColor.ORANGE
    if yellow:
        return StreamColor.YELLOW
    if blue:
        return StreamColor.BLUE
    return StreamColor.WHITE
