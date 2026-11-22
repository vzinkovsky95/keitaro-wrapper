"""Разбор гео: регистр, пробелы, повторы и проверка по списку ISO-3166 alpha-2."""

import pytest

from app.errors import AppError, ErrorCode
from app.geo import parse_geo
from app.iso_countries import ISO_COUNTRIES


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("MX", ["MX"]),
        ("mx", ["MX"]),
        ("MX,AU,RO", ["MX", "AU", "RO"]),
        (" mx , au ,ro ", ["MX", "AU", "RO"]),
        ("MX,mx,MX", ["MX"]),  # повторы убираются
        ("AU,MX,AU", ["AU", "MX"]),  # порядок первого появления
        ("MX,,AU,", ["MX", "AU"]),  # пустые куски игнорируются
    ],
)
def test_parse_geo_normalizes(raw: str, expected: list[str]) -> None:
    assert parse_geo(raw) == expected


@pytest.mark.parametrize("raw", ["", "   ", ",", " , , "])
def test_empty_geo_is_required(raw: str) -> None:
    with pytest.raises(AppError) as err:
        parse_geo(raw)
    assert err.value.code is ErrorCode.GEO_REQUIRED


@pytest.mark.parametrize(
    ("raw", "invalid"),
    [
        ("ZJ", ["ZJ"]),  # Keitaro такое принимает, мы — нет
        ("MX,ZJ,AU", ["ZJ"]),
        ("zz,qq", ["ZZ", "QQ"]),
        ("M X", ["M X"]),
        ("MEX", ["MEX"]),
        ("1", ["1"]),
    ],
)
def test_unknown_codes_are_rejected(raw: str, invalid: list[str]) -> None:
    with pytest.raises(AppError) as err:
        parse_geo(raw)
    assert err.value.code is ErrorCode.GEO_INVALID
    assert err.value.details == {"invalid": invalid}


def test_iso_list_has_all_249_codes_and_known_ones() -> None:
    assert len(ISO_COUNTRIES) == 249
    assert {"MX", "AU", "RO", "US", "DE", "RU"} <= ISO_COUNTRIES
    assert "ZJ" not in ISO_COUNTRIES
