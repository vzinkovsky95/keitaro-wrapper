"""Расчёт долей: табличные тесты по всем случаям из TASK.md («Веса — верные цифры»)."""

import pytest

from app.errors import AppError, ErrorCode
from app.weights import WeightItem, WeightWarning, distribute, ensure_pushable, ensure_shares_sum


def item(key: str, *, active: bool = True, pinned: bool = False, share: int = 0) -> WeightItem:
    return WeightItem(key=key, active=active, pinned=pinned, share=share)


def free(*keys: str) -> list[WeightItem]:
    return [item(k) for k in keys]


def shares(items: list[WeightItem]) -> list[int]:
    result = distribute(items).shares
    return [result[i.key] for i in items]


# ---------- без пинов: 1..7 офферов ----------


@pytest.mark.parametrize(
    ("count", "expected"),
    [
        (1, [100]),
        (2, [50, 50]),
        (3, [34, 33, 33]),
        (4, [25, 25, 25, 25]),
        (5, [20, 20, 20, 20, 20]),
        (6, [17, 17, 17, 17, 16, 16]),
        (7, [15, 15, 14, 14, 14, 14, 14]),
    ],
)
def test_no_pins_split_evenly_with_remainder_to_first(count: int, expected: list[int]) -> None:
    assert shares(free(*"abcdefg"[:count])) == expected


@pytest.mark.parametrize("count", range(1, 40))
def test_no_pins_always_sum_to_100_and_differ_by_at_most_one(count: int) -> None:
    result = shares(free(*[f"o{i}" for i in range(count)]))
    assert sum(result) == 100
    assert max(result) - min(result) <= 1
    assert result == sorted(result, reverse=True)  # лишние +1 — у первых


def test_order_decides_who_gets_the_extra_point() -> None:
    assert distribute(free("x", "y", "z")).shares == {"x": 34, "y": 33, "z": 33}
    assert distribute(free("z", "y", "x")).shares == {"z": 34, "y": 33, "x": 33}


# ---------- пины ----------


def test_pin_then_add_offer() -> None:
    pin = item("a", pinned=True, share=25)
    assert shares([pin, *free("b", "c")]) == [25, 38, 37]
    assert shares([pin, *free("b", "c", "d")]) == [25, 25, 25, 25]


def test_pin_then_remove_offer() -> None:
    items = [item("a", pinned=True, share=25), item("b", active=False), *free("c", "d")]
    assert shares(items) == [25, 0, 38, 37]


def test_bring_back_with_pin_video_scenario() -> None:
    """Видео 5:00–5:52: пин 25%, вернули оффер, остальные пересчитались, сумма 100."""
    pin = item("a", pinned=True, share=25)
    before = [pin, *free("b", "c"), item("d", active=False)]
    assert shares(before) == [25, 38, 37, 0]
    after = [pin, *free("b", "c", "d")]
    assert shares(after) == [25, 25, 25, 25]


def test_all_pinned_sum_100() -> None:
    items = [item("a", pinned=True, share=60), item("b", pinned=True, share=40)]
    result = distribute(items)
    assert result.shares == {"a": 60, "b": 40}
    assert result.warnings == ()
    ensure_pushable(items)


def test_all_pinned_sum_not_100_is_calculated_but_not_pushable() -> None:
    items = [item("a", pinned=True, share=30), item("b", pinned=True, share=30)]
    assert distribute(items).shares == {"a": 30, "b": 30}
    with pytest.raises(AppError) as err:
        ensure_pushable(items)
    assert err.value.code is ErrorCode.PINNED_SUM_NOT_100
    assert err.value.details == {"pinned_sum": 60}


def test_pins_over_100_are_rejected() -> None:
    items = [item("a", pinned=True, share=60), item("b", pinned=True, share=50), *free("c")]
    with pytest.raises(AppError) as err:
        distribute(items)
    assert err.value.code is ErrorCode.PINS_EXCEED_100
    assert err.value.details == {"pinned_sum": 110}


def test_pins_equal_100_with_free_offers_give_them_zero_and_warn() -> None:
    items = [item("a", pinned=True, share=60), item("b", pinned=True, share=40), *free("c", "d")]
    result = distribute(items)
    assert result.shares == {"a": 60, "b": 40, "c": 0, "d": 0}
    assert result.warnings == (WeightWarning.UNPINNED_GET_ZERO,)


def test_single_pin_100_without_free_offers_has_no_warning() -> None:
    result = distribute([item("a", pinned=True, share=100)])
    assert result.shares == {"a": 100}
    assert result.warnings == ()


def test_pin_of_zero_leaves_everything_to_the_rest() -> None:
    assert shares([item("a", pinned=True, share=0), *free("b")]) == [0, 100]


@pytest.mark.parametrize("pinned_sum", [0, 1, 25, 33, 50, 99])
@pytest.mark.parametrize("free_count", [1, 2, 3, 4, 5])
def test_with_free_offers_sum_is_always_100(pinned_sum: int, free_count: int) -> None:
    items = [item("p", pinned=True, share=pinned_sum), *free(*[f"f{i}" for i in range(free_count)])]
    result = distribute(items).shares
    rest = [v for k, v in result.items() if k != "p"]
    assert result["p"] == pinned_sum
    assert sum(result.values()) == 100
    assert max(rest) - min(rest) <= 1


# ---------- убранные и пустые ----------


def test_removed_offer_gets_zero_even_if_it_was_pinned() -> None:
    """Пин у убранного оффера не считается (его снимает вызывающий код, но 70 не мешает)."""
    items = [item("a", active=False, pinned=True, share=70), *free("b")]
    assert shares(items) == [0, 100]


def test_no_active_offers_all_zero_no_warning() -> None:
    items = [item("a", active=False), item("b", active=False)]
    result = distribute(items)
    assert result.shares == {"a": 0, "b": 0}
    assert result.warnings == ()
    ensure_pushable(items)  # делить нечего — отправлять можно


def test_empty_stream() -> None:
    assert distribute([]).shares == {}
    ensure_pushable([])


# ---------- проверка входа ----------


@pytest.mark.parametrize("bad", [-1, 101, 1000])
def test_pinned_share_out_of_range_is_rejected(bad: int) -> None:
    with pytest.raises(AppError) as err:
        distribute([item("a", pinned=True, share=bad)])
    assert err.value.code is ErrorCode.SHARE_INVALID


def test_share_of_free_offer_is_ignored() -> None:
    assert shares([item("a", share=999), item("b", share=-5)]) == [50, 50]


# ---------- Push ----------


def test_pushable_when_some_offer_is_free() -> None:
    ensure_pushable([item("a", pinned=True, share=40), *free("b")])


def test_single_pinned_offer_with_wrong_share_is_not_pushable() -> None:
    with pytest.raises(AppError) as err:
        ensure_pushable([item("a", pinned=True, share=40)])
    assert err.value.code is ErrorCode.PINNED_SUM_NOT_100


def test_removed_offers_do_not_count_for_push() -> None:
    items = [item("a", pinned=True, share=100), item("b", active=False, pinned=False)]
    ensure_pushable(items)


# ---------- сумма долей перед Push ----------


@pytest.mark.parametrize(
    "shares_",
    [[100], [50, 50], [34, 33, 33], [0, 100], [60, 40, 0]],
)
def test_shares_sum_100_is_pushable(shares_: list[int]) -> None:
    ensure_shares_sum([item(f"o{i}", share=v) for i, v in enumerate(shares_)])


@pytest.mark.parametrize(
    ("shares_", "total"), [([46, 53], 99), ([50, 51], 101), ([40], 40), ([0, 0], 0)]
)
def test_shares_sum_not_100_is_not_pushable(shares_: list[int], total: int) -> None:
    with pytest.raises(AppError) as err:
        ensure_shares_sum([item(f"o{i}", share=v) for i, v in enumerate(shares_)])
    assert err.value.code is ErrorCode.SHARES_SUM_NOT_100
    assert err.value.details == {"sum": total}


def test_shares_sum_ignores_removed_offers_and_empty_streams() -> None:
    ensure_shares_sum([item("a", share=100), item("b", active=False, share=0)])
    ensure_shares_sum([item("a", active=False), item("b", active=False)])  # активных нет
    ensure_shares_sum([])
