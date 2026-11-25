"""Коды ошибок API и обработчики, превращающие любую ошибку в JSON.

Формат ответа всегда один: {"error": {"code": "...", "details": {...}}}.
Текстов для людей бэкенд не пишет — фронт берёт текст по коду из en.json.
Все коды живут в одном перечислении ErrorCode ниже.
"""

import logging
from enum import StrEnum
from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)


class ErrorCode(StrEnum):
    INTERNAL_ERROR = "internal_error"
    VALIDATION_ERROR = "validation_error"
    NOT_FOUND = "not_found"
    HTTP_ERROR = "http_error"  # любая другая HTTP-ошибка (405 и т.п.); статус — в details
    DB_UNAVAILABLE = "db_unavailable"
    # Ошибки Keitaro: ответ сервера разобран в наш код, текст сервера наружу не идёт
    KEITARO_UNAUTHORIZED = "keitaro_unauthorized"  # 401: ключ неверный или удалён
    KEITARO_FORBIDDEN = "keitaro_forbidden"  # 403: у роли ключа нет прав
    KEITARO_NOT_FOUND = "keitaro_not_found"  # 404
    KEITARO_REJECTED = "keitaro_rejected"  # прочие 4xx: Keitaro отклонил запрос
    KEITARO_UNAVAILABLE = "keitaro_unavailable"  # 5xx, таймаут, обрыв связи
    KEITARO_BAD_RESPONSE = "keitaro_bad_response"  # ответ не того вида, что ждали
    # Страж записи: кампания не наша (имя без префикса) — запрос в Keitaro не ушёл
    CAMPAIGN_NOT_OWN = "campaign_not_own"
    RESOURCE_NOT_WRITABLE = "resource_not_writable"  # для типа ресурса нет правила владения
    # Сигналы расширения браузера
    SIGNAL_UNAUTHORIZED = "signal_unauthorized"  # 401: нет токена сигналов или он неверный
    # Создаватор кампаний
    CAMPAIGN_NAME_TAKEN = "campaign_name_taken"  # такая кампания уже есть в нашей таблице
    GEO_REQUIRED = "geo_required"
    GEO_INVALID = "geo_invalid"  # details.invalid — список неизвестных кодов стран
    OFFER_NOT_FOUND = "offer_not_found"  # 404 в Keitaro
    OFFER_FORBIDDEN = "offer_forbidden"  # 403 в Keitaro: у роли ключа нет прав на оффер
    REFERENCE_NOT_FOUND = "reference_not_found"  # домена/группы/источника нет в Keitaro
    # Расчёт долей (app/weights.py)
    SHARE_INVALID = "share_invalid"  # доля вне 0..100
    PINS_EXCEED_100 = "pins_exceed_100"  # сумма закреплённых долей больше 100
    PINNED_SUM_NOT_100 = "pinned_sum_not_100"  # все активные закреплены, а сумма не 100
    SHARES_SUM_NOT_100 = "shares_sum_not_100"  # сумма долей активных офферов не 100: Push нельзя
    # Редактор потоков (app/editor)
    CAMPAIGN_NOT_FOUND = "campaign_not_found"  # нет такой кампании в нашей таблице
    STREAM_NOT_FOUND = "stream_not_found"
    STREAM_OFFER_NOT_FOUND = "stream_offer_not_found"  # нет такой связки поток–оффер
    STREAM_MISSING_IN_KEITARO = "stream_missing_in_keitaro"  # поток удалён в Keitaro
    STREAM_NOT_EDITABLE = "stream_not_editable"  # поток не с офферами (редирект и т. п.)
    OFFER_ALREADY_ACTIVE = "offer_already_active"
    OFFER_NOT_ACTIVE = "offer_not_active"  # убранному офферу нельзя ни закрепить, ни убрать
    NOTHING_TO_PUSH = "nothing_to_push"  # поток не жёлтый — отправлять нечего
    STREAM_DUPLICATE_OFFERS = "stream_duplicate_offers"  # в потоке Keitaro оффер дважды
    STREAM_CHANGED_IN_KEITARO = "stream_changed_in_keitaro"  # со времени Fetch поток изменили
    CAMPAIGN_CREATE_FAILED = "campaign_create_failed"  # сбой на шаге; см. details.rolled_back


class AppError(Exception):
    """Ожидаемая ошибка с кодом; сюда же будут сворачиваться ошибки Keitaro."""

    def __init__(self, code: ErrorCode, status_code: int, details: dict[str, Any] | None = None):
        super().__init__(code)
        self.code = code
        self.status_code = status_code
        self.details = details or {}


def _response(code: ErrorCode, status_code: int, details: dict[str, Any]) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code.value, "details": jsonable_encoder(details)}},
    )


def _log_error(request: Request, code: ErrorCode, status_code: int, extra: str = "") -> None:
    """Строка лога об ответе с ошибкой. details не пишем: в них бывает тело ответа Keitaro."""
    level = logging.ERROR if status_code >= 500 else logging.WARNING
    logger.log(
        level,
        "error code=%s status=%s %s %s%s",
        code.value,
        status_code,
        request.method,
        request.url.path,
        extra,
    )


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(request: Request, exc: AppError) -> JSONResponse:
        _log_error(request, exc.code, exc.status_code)
        return _response(exc.code, exc.status_code, exc.details)

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        _log_error(request, ErrorCode.VALIDATION_ERROR, 422)
        return _response(ErrorCode.VALIDATION_ERROR, 422, {"errors": exc.errors()})

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        if exc.status_code == 404:
            _log_error(request, ErrorCode.NOT_FOUND, 404)
            return _response(ErrorCode.NOT_FOUND, 404, {})
        _log_error(request, ErrorCode.HTTP_ERROR, exc.status_code)
        return _response(ErrorCode.HTTP_ERROR, exc.status_code, {"status": exc.status_code})

    @app.exception_handler(Exception)
    async def _unexpected(request: Request, exc: Exception) -> JSONResponse:
        # Только тип исключения: трассировку следом пишет сам uvicorn.
        _log_error(request, ErrorCode.INTERNAL_ERROR, 500, f" type={type(exc).__name__}")
        return _response(ErrorCode.INTERNAL_ERROR, 500, {})
