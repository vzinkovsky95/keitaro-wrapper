"""Расчёт долей офферов в потоке — чистая функция без базы и сети.

Правила (TASK.md, «Веса — верные цифры»):
  * доли целые, сумма активных ровно 100; убранный (неактивный) оффер получает 0;
  * закреплённая доля не меняется; остаток 100 − Σ закреплённых делится поровну между
    незакреплёнными активными, а остаток от деления раздаётся по +1 первым в порядке
    списка (порядок показа даёт вызывающий — app/editor/links.display_order):
    3 → 34/33/33, 6 → 17/17/17/17/16/16;
  * Σ закреплённых > 100 — отказ pins_exceed_100;
  * Σ закреплённых = 100 при наличии незакреплённых — они получают 0 и предупреждение;
  * все активные закреплены, а сумма ≠ 100 — считать можно, но отправить нельзя
    (ensure_pushable, отказ pinned_sum_not_100);
  * и вообще сумма долей активных ≠ 100 — отправить нельзя (ensure_shares_sum, отказ
    shares_sum_not_100): так бывает после Fetch «кривых» долей (46/53) или когда в жёлтом
    потоке появилась чужая связка. Лечится явным пересчётом.
Снятие пина при Remove и ручной ввод доли — дело вызывающего кода; эта функция только считает.
"""

from collections.abc import Hashable, Sequence
from dataclasses import dataclass, field
from enum import StrEnum

from app.errors import AppError, ErrorCode

TOTAL = 100


class WeightWarning(StrEnum):
    UNPINNED_GET_ZERO = "unpinned_get_zero"  # закреплённые заняли все 100%, остальным 0


@dataclass(frozen=True)
class WeightItem:
    key: Hashable  # чем вызывающий код опознаёт оффер (например, id связки)
    active: bool
    pinned: bool = False
    share: int = 0  # для закреплённых — их значение; у остальных не используется


@dataclass(frozen=True)
class WeightsResult:
    shares: dict[Hashable, int]
    warnings: tuple[WeightWarning, ...] = field(default=())


def _pinned_active(items: Sequence[WeightItem]) -> list[WeightItem]:
    return [item for item in items if item.active and item.pinned]


def distribute(items: Sequence[WeightItem]) -> WeightsResult:
    """Считает доли. В порядке items раздаётся остаток от деления."""
    pinned = _pinned_active(items)
    for item in pinned:
        if not isinstance(item.share, int) or not 0 <= item.share <= TOTAL:
            raise AppError(ErrorCode.SHARE_INVALID, 422, {"share": item.share})

    pinned_sum = sum(item.share for item in pinned)
    if pinned_sum > TOTAL:
        raise AppError(ErrorCode.PINS_EXCEED_100, 422, {"pinned_sum": pinned_sum})

    free = [item for item in items if item.active and not item.pinned]
    shares: dict[Hashable, int] = {item.key: 0 for item in items}
    shares.update({item.key: item.share for item in pinned})

    if free:
        base, extra = divmod(TOTAL - pinned_sum, len(free))
        for index, item in enumerate(free):
            shares[item.key] = base + (1 if index < extra else 0)

    warnings: list[WeightWarning] = []
    if free and pinned_sum == TOTAL:
        warnings.append(WeightWarning.UNPINNED_GET_ZERO)
    return WeightsResult(shares=shares, warnings=tuple(warnings))


def ensure_pushable(items: Sequence[WeightItem]) -> None:
    """Push запрещён, если все активные закреплены и их сумма не 100.
    Поток без активных офферов отправлять можно (делить нечего)."""
    active = [item for item in items if item.active]
    if active and all(item.pinned for item in active):
        total = sum(item.share for item in active)
        if total != TOTAL:
            raise AppError(ErrorCode.PINNED_SUM_NOT_100, 422, {"pinned_sum": total})


def ensure_shares_sum(items: Sequence[WeightItem]) -> None:
    """Push запрещён, если доли активных офферов не дают ровно 100 (кроме потока без активных).
    Берутся ТЕКУЩИЕ доли items (то, что реально уйдёт в Keitaro), а не пересчитанные."""
    active = [item for item in items if item.active]
    total = sum(item.share for item in active)
    if active and total != TOTAL:
        raise AppError(ErrorCode.SHARES_SUM_NOT_100, 422, {"sum": total})
