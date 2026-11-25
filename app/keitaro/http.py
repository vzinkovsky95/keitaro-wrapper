"""Ядро клиента Keitaro: HTTP-запросы, заголовки, таймауты, разбор ошибок.

Здесь нет знания про кампании или офферы — только «как говорить с Keitaro»:
  * явный User-Agent (сервер режет стандартный Python-urllib → 403) и ключ в заголовке;
  * таймауты из настроек, чтобы медленный Keitaro не вешал наше приложение;
  * любой сбой превращается в наш AppError с кодом; ключ в ошибки не попадает,
    тело ответа кладётся в details только для отказов 4xx (нужно для отладки записи);
  * каждый запрос — одна строка в логе (метод, путь, код ответа, время), запись (не GET)
    помечена словом write и итогом. Заголовки и тела в лог не пишутся.
Остальные модули пакета (campaigns, streams, ...) работают через этот класс.
"""

import logging
import time
from typing import Any

import httpx

from app.config import Settings
from app.errors import AppError, ErrorCode

logger = logging.getLogger(__name__)

# Сколько символов тела отказа Keitaro (4xx) кладём в details.
_REJECTED_BODY_LIMIT = 500


class KeitaroHttp:
    def __init__(self, settings: Settings):
        self._http = httpx.Client(
            base_url=settings.keitaro_api_url,
            headers={
                "Api-Key": settings.keitaro_api_key.get_secret_value(),
                "User-Agent": settings.keitaro_user_agent,
                "Accept": "application/json",
            },
            timeout=httpx.Timeout(
                connect=settings.keitaro_connect_timeout,
                read=settings.keitaro_read_timeout,
                write=settings.keitaro_read_timeout,
                pool=settings.keitaro_connect_timeout,
            ),
        )

    def close(self) -> None:
        self._http.close()

    def request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        started = time.monotonic()
        try:
            response = self._http.request(method, path, **kwargs)
        except httpx.HTTPError as exc:  # таймаут, обрыв, DNS
            _log_request(method, path, type(exc).__name__, started, failed=True)
            raise AppError(ErrorCode.KEITARO_UNAVAILABLE, 502, {"path": path}) from exc
        failed = response.status_code >= 400
        _log_request(method, path, response.status_code, started, failed=failed)
        if failed:
            raise _error_for(response, path)
        return response

    def json(self, response: httpx.Response) -> Any:
        try:
            return response.json()
        except ValueError as exc:
            path = response.request.url.path
            raise AppError(ErrorCode.KEITARO_BAD_RESPONSE, 502, {"path": path}) from exc

    def get_list(self, path: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        data = self.json(self.request("GET", path, params=params))
        if not isinstance(data, list):
            raise AppError(ErrorCode.KEITARO_BAD_RESPONSE, 502, {"path": path})
        return data

    def get_object(self, path: str) -> dict[str, Any]:
        data = self.json(self.request("GET", path))
        if not isinstance(data, dict):
            raise AppError(ErrorCode.KEITARO_BAD_RESPONSE, 502, {"path": path})
        return data


def _log_request(
    method: str, path: str, outcome: int | str, started: float, *, failed: bool
) -> None:
    """outcome — код ответа, а если ответа нет — тип сетевой ошибки."""
    kind = "read" if method == "GET" else "write"
    logger.log(
        logging.WARNING if failed else logging.INFO,
        "keitaro %s %s %s -> %s %s %dms",
        kind,
        method,
        path,
        outcome,
        "failed" if failed else "ok",
        (time.monotonic() - started) * 1000,
    )


def _is_json(response: httpx.Response) -> bool:
    try:
        response.json()
    except ValueError:
        return False
    return True


def _error_for(response: httpx.Response, path: str) -> AppError:
    """Статус ответа Keitaro → наш код ошибки."""
    status = response.status_code
    details: dict[str, Any] = {"status": status, "path": path}
    if status == 401:
        return AppError(ErrorCode.KEITARO_UNAUTHORIZED, 502, details)
    if status == 403:
        # 403 с JSON — ответ самого Keitaro: у роли ключа нет прав. 403 без JSON (страница
        # nginx и т. п.) — сервер закрыт перед Keitaro, ключ и права тут ни при чём.
        if _is_json(response):
            return AppError(ErrorCode.KEITARO_FORBIDDEN, 502, details)
        return AppError(ErrorCode.KEITARO_UNAVAILABLE, 502, details)
    if status == 404:
        return AppError(ErrorCode.KEITARO_NOT_FOUND, 404, details)
    if status >= 500:
        return AppError(ErrorCode.KEITARO_UNAVAILABLE, 502, details)
    details["body"] = response.text[:_REJECTED_BODY_LIMIT]
    return AppError(ErrorCode.KEITARO_REJECTED, 502, details)
