"""Разбор поля Geo в создавателе: "mx, AU,mx" → ["MX", "AU"].

Приводим к верхнему регистру, убираем пробелы и повторы (порядок сохраняем) и проверяем
каждый код по списку ISO-3166 alpha-2. Чистая функция: без сети и базы.
"""

from app.errors import AppError, ErrorCode
from app.iso_countries import ISO_COUNTRIES


def parse_geo(raw: str) -> list[str]:
    parts = [part.strip().upper() for part in raw.split(",")]
    codes = list(dict.fromkeys(part for part in parts if part))  # без пустых и повторов
    if not codes:
        raise AppError(ErrorCode.GEO_REQUIRED, 422)
    invalid = [code for code in codes if code not in ISO_COUNTRIES]
    if invalid:
        raise AppError(ErrorCode.GEO_INVALID, 422, {"invalid": invalid})
    return codes
