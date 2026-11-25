"""Страж записи: реестр «как узнать владельца» для каждого типа ресурса.

Правило безопасности проекта: в Keitaro можно писать только в свои кампании (имя начинается
с CAMPAIGN_PREFIX) и в их потоки. Владельца всегда спрашиваем у Keitaro (GET), локальную базу
не используем. Каждый метод записи в пакете сначала вызывает WriteGuard.check().

Реестр _RULES — единственное место, где написано, КАК узнать владельца у типа ресурса.
Типа нет в реестре (оффер, группа, домен, источник) — запись запрещена по умолчанию:
запрос в Keitaro не уходит. Чтобы разрешить запись в новый тип, нужно осознанно написать
для него правило здесь.
"""

import logging
from collections.abc import Callable
from enum import StrEnum
from typing import Any

from app.errors import AppError, ErrorCode
from app.keitaro.http import KeitaroHttp

logger = logging.getLogger(__name__)


class ResourceType(StrEnum):
    CAMPAIGN = "campaign"
    STREAM = "stream"
    # Типы ниже в Keitaro есть, но правил владения для них НЕТ — писать в них нельзя.
    OFFER = "offer"
    GROUP = "group"
    DOMAIN = "domain"
    TRAFFIC_SOURCE = "traffic_source"


class WriteGuard:
    def __init__(self, http: KeitaroHttp, campaign_prefix: str):
        self._http = http
        self._prefix = campaign_prefix

    def check(
        self,
        resource: ResourceType,
        *,
        existing_id: int | None = None,
        body: dict[str, Any] | None = None,
    ) -> None:
        """Разрешает запись или бросает AppError. existing_id — id изменяемого объекта
        (None, если объект создаётся), body — тело будущего запроса."""
        try:
            rule = _RULES.get(resource)
            if rule is None:
                raise AppError(ErrorCode.RESOURCE_NOT_WRITABLE, 403, {"resource": resource.value})
            rule(self, existing_id, body or {})
        except AppError as exc:
            # Не прошла проверка или не удалось её сделать — запись в обоих случаях не уходит.
            logger.warning(
                "guard refused write resource=%s id=%s code=%s",
                resource.value,
                existing_id,
                exc.code.value,
            )
            raise

    def _is_own_name(self, name: Any) -> bool:
        return isinstance(name, str) and name.startswith(self._prefix)

    def _require_own_campaign(self, campaign_id: Any) -> None:
        """Имя существующей кампании берём у Keitaro (GET), а не из нашей базы."""
        if not isinstance(campaign_id, int):
            raise AppError(ErrorCode.CAMPAIGN_NOT_OWN, 403, {"campaign_id": campaign_id})
        name = self._http.get_object(f"/campaigns/{campaign_id}").get("name")
        if not self._is_own_name(name):
            raise AppError(ErrorCode.CAMPAIGN_NOT_OWN, 403, {"campaign_id": campaign_id})

    def _require_stream_in_own_campaign(self, stream_id: int) -> None:
        stream = self._http.get_object(f"/streams/{stream_id}")
        self._require_own_campaign(stream.get("campaign_id"))


def _campaign_rule(guard: WriteGuard, existing_id: int | None, body: dict[str, Any]) -> None:
    if existing_id is None:
        # Новая кампания: спрашивать Keitaro не у кого, проверяем имя в самом запросе.
        if not guard._is_own_name(body.get("name")):
            raise AppError(ErrorCode.CAMPAIGN_NOT_OWN, 403, {"name": body.get("name")})
        return
    guard._require_own_campaign(existing_id)


def _stream_rule(guard: WriteGuard, existing_id: int | None, body: dict[str, Any]) -> None:
    if existing_id is None:
        guard._require_own_campaign(body.get("campaign_id"))  # поток создаётся в кампании из тела
        return
    guard._require_stream_in_own_campaign(existing_id)
    # Если в теле указана кампания — поток нельзя «переселить» в чужую.
    if "campaign_id" in body:
        guard._require_own_campaign(body["campaign_id"])


_Rule = Callable[[WriteGuard, int | None, dict[str, Any]], None]

_RULES: dict[ResourceType, _Rule] = {
    ResourceType.CAMPAIGN: _campaign_rule,
    ResourceType.STREAM: _stream_rule,
}
