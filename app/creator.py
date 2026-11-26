"""Создаватор кампаний: кампания + два потока, с откатом и журналом.

Порядок (и число запросов в Keitaro, если всё хорошо):
  1. проверки без записи: гео (без сети), оффер (1 GET), домен/группа/источник (3 GET);
  2. POST /campaigns        — кампания с префиксом в имени;
  3. POST /streams (geo)    — «страны из Geo → редирект на Google»;
  4. POST /streams (default)— «все остальные → оффер, 100%»  (шаги 3–4 ещё по одному GET стража).
  5. обычный Fetch новой кампании (app/editor/fetch.py): потоки и «Fetched» на экране
     редактора настоящие. Fetch не удался — кампания всё равно создана и не откатывается,
     клиент получает код в fetch_error.
Если шаг 3 или 4 упал — кампания уходит в архив (DELETE, через стража), клиент получает
campaign_create_failed. Каждый шаг фиксируется в журнале campaign_creations ДО и ПОСЛЕ записи.
Формат тел — по образцу настоящей кампании Keitaro. Конкретных id тут нет: всё приходит параметрами.
"""

from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.editor.fetch import first_fetch
from app.errors import AppError, ErrorCode
from app.geo import parse_geo
from app.keitaro import KeitaroClient
from app.models import Campaign, CampaignCreation, CreationStatus
from app.offer_check import ensure_offer_addable

# Названия потоков и тип ротации — как у эталонной кампании.
ROTATION_TYPE = "position"
GEO_STREAM_NAME = "GEO - Google"
DEFAULT_STREAM_NAME = "Default - Offer"


@dataclass(frozen=True)
class CreateRequest:
    name: str  # без префикса, как ввёл пользователь
    geo: str  # как ввёл пользователь: "mx, AU"
    offer_id: int
    domain_id: int
    group_id: int
    traffic_source_id: int


@dataclass(frozen=True)
class CreatedCampaign:
    local_id: int  # id строки в нашей таблице campaigns (по нему открывается редактор)
    kt_campaign_id: int
    name: str
    fetch_error: str | None  # код ошибки первого Fetch; None — потоки загружены


def campaign_body(name: str, req: CreateRequest) -> dict[str, Any]:
    # group_id — строкой: так в спецификации Keitaro (в ответах он число)
    return {
        "name": name,
        "type": ROTATION_TYPE,
        "domain_id": req.domain_id,
        "group_id": str(req.group_id),
        "traffic_source_id": req.traffic_source_id,
    }


def geo_stream_body(campaign_id: int, countries: list[str], google_url: str) -> dict[str, Any]:
    return {
        "campaign_id": campaign_id,
        "type": "regular",
        "name": GEO_STREAM_NAME,
        "position": 1,
        "schema": "redirect",
        "action_type": "http",
        "action_payload": google_url,
        "collect_clicks": True,
        "filters": [{"name": "country", "mode": "accept", "payload": countries}],
        "offers": [],
    }


def default_stream_body(campaign_id: int, offer_id: int) -> dict[str, Any]:
    return {
        "campaign_id": campaign_id,
        "type": "default",
        "name": DEFAULT_STREAM_NAME,
        "position": 2,
        "schema": "landings",
        "action_type": "http",
        "collect_clicks": True,
        "filters": [],
        "offers": [{"offer_id": offer_id, "state": "active", "share": 100}],
    }


def _ensure_reference(items: list[dict[str, Any]], item_id: int, field: str) -> None:
    if not any(item.get("id") == item_id for item in items):
        raise AppError(ErrorCode.REFERENCE_NOT_FOUND, 422, {"field": field, "id": item_id})


def _ensure_name_free(session: Session, full_name: str) -> None:
    if session.scalar(select(Campaign.id).where(Campaign.name == full_name)) is not None:
        raise AppError(ErrorCode.CAMPAIGN_NAME_TAKEN, 409, {"name": full_name})


def create_campaign(
    kt: KeitaroClient, session: Session, settings: Settings, req: CreateRequest
) -> CreatedCampaign:
    # 1. Проверки без записи: если что-то не так — в Keitaro ничего не пишем и журнал не ведём.
    countries = parse_geo(req.geo)
    full_name = settings.campaign_prefix + req.name
    _ensure_name_free(session, full_name)  # по нашей таблице, до любых запросов в Keitaro
    ensure_offer_addable(kt, req.offer_id)
    _ensure_reference(kt.dictionaries.domains(), req.domain_id, "domain_id")
    _ensure_reference(kt.dictionaries.campaign_groups(), req.group_id, "group_id")
    _ensure_reference(kt.dictionaries.traffic_sources(), req.traffic_source_id, "traffic_source_id")

    journal = CampaignCreation(
        requested_name=full_name,
        geo=",".join(countries),
        offer_id=req.offer_id,
        status=CreationStatus.STARTED,
    )
    session.add(journal)
    session.commit()  # запись в журнале должна пережить любое падение дальше

    # 2. Кампания. Если упали здесь — откатывать нечего.
    step = "campaign"
    kt_id: int | None = None
    try:
        created = kt.campaigns.create(campaign_body(full_name, req))
        kt_id = created.get("id") if isinstance(created, dict) else None
        if not isinstance(kt_id, int):  # Keitaro ответил, но id кампании не вернул
            kt_id = None
            raise AppError(ErrorCode.KEITARO_BAD_RESPONSE, 502, {"path": "/campaigns"})
        journal.kt_campaign_id = kt_id
        session.commit()

        # 3–4. Потоки.
        step = "geo_stream"
        kt.streams.create(geo_stream_body(kt_id, countries, settings.google_redirect_url))
        step = "default_stream"
        kt.streams.create(default_stream_body(kt_id, req.offer_id))
    except Exception as exc:
        rolled_back = _rollback(kt, kt_id)
        journal.failed_step = step
        journal.error_code = exc.code.value if isinstance(exc, AppError) else type(exc).__name__
        status = _failure_status(kt_id, rolled_back, exc)
        journal.status = status
        session.commit()
        if isinstance(exc, AppError):
            raise AppError(
                ErrorCode.CAMPAIGN_CREATE_FAILED,
                502,
                {
                    "step": step,
                    "cause": exc.code.value,
                    "cause_details": exc.details,
                    "kt_campaign_id": kt_id,
                    "rolled_back": rolled_back,
                    "result_unknown": status is CreationStatus.UNKNOWN_RESULT,
                    "name": full_name,
                },
            ) from exc
        raise

    # 5. Успех: запоминаем кампанию как нашу и подтягиваем её потоки.
    ours = Campaign(kt_campaign_id=kt_id, name=full_name)
    session.add(ours)
    journal.status = CreationStatus.CREATED
    session.commit()
    local_id = ours.id
    fetch_error = first_fetch(kt, session, ours)
    return CreatedCampaign(
        local_id=local_id,
        kt_campaign_id=kt_id,
        name=full_name,
        fetch_error=fetch_error,
    )


def _rollback(kt: KeitaroClient, kt_id: int | None) -> bool:
    """Убирает недосозданную кампанию в архив. True — убрали (или убирать было нечего)."""
    if kt_id is None:
        return True
    try:
        kt.campaigns.delete(kt_id)
    except AppError:
        return False
    return True


# Коды, при которых Keitaro ЯВНО отказал: запрос не принят, кампании точно нет.
_DEFINITE_REFUSALS = {
    ErrorCode.KEITARO_REJECTED,
    ErrorCode.KEITARO_UNAUTHORIZED,
    ErrorCode.KEITARO_FORBIDDEN,
    ErrorCode.KEITARO_NOT_FOUND,
}


def _failure_status(kt_id: int | None, rolled_back: bool, exc: Exception) -> CreationStatus:
    if kt_id is not None:
        return CreationStatus.ROLLED_BACK if rolled_back else CreationStatus.ROLLBACK_FAILED
    # id кампании у нас нет. Если Keitaro явно отказал — кампании точно нет; во всех остальных
    # случаях (обрыв, 5xx, ответ без id, наша ошибка) она могла создаться — результат неизвестен.
    if isinstance(exc, AppError) and exc.code in _DEFINITE_REFUSALS:
        return CreationStatus.FAILED
    return CreationStatus.UNKNOWN_RESULT
