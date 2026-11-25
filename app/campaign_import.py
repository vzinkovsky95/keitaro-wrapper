"""«Fetch campaigns from KT»: заводим в нашу базу кампании, уже существующие в Keitaro.

Только по нажатию, без таймеров. «Наша» кампания — имя начинается с CAMPAIGN_PREFIX; кампанию
определяет её id в Keitaro (имена могут повторяться).
  * list_importable — GET /campaigns страницами до конца; наши, которых ещё нет в базе;
    заодно отмечает, что список читали (гасит плашку сигнала);
  * import_campaign — GET кампании (имя и «наша ли» берём у Keitaro, а не из запроса браузера),
    строка в базе и сразу обычный Fetch. Уже заведённая — возвращается без запросов.
"""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import transaction
from app.editor.fetch import first_fetch
from app.errors import AppError, ErrorCode
from app.keitaro import KeitaroClient
from app.models import Campaign
from app.signals import list_state


def _is_own(campaign: dict[str, Any], prefix: str) -> bool:
    name = campaign.get("name")
    return isinstance(name, str) and name.startswith(prefix)


def _all_campaigns(kt: KeitaroClient, page_size: int) -> list[dict[str, Any]]:
    """Все кампании постранично. Конец — неполная страница; страница без новых id тоже конец
    (защита от бесконечного цикла, если сервер не учитывает offset)."""
    found: dict[int, dict[str, Any]] = {}
    offset = 0
    while True:
        page = kt.campaigns.page(offset=offset, limit=page_size)
        new = {c["id"]: c for c in page if isinstance(c.get("id"), int) and c["id"] not in found}
        found.update(new)
        if len(page) < page_size or not new:
            return list(found.values())
        offset += len(page)


def list_importable(
    kt: KeitaroClient, session: Session, settings: Settings
) -> list[dict[str, Any]]:
    started = datetime.now(UTC)  # до чтения — по той же причине, что и в Fetch кампании
    campaigns = _all_campaigns(kt, settings.keitaro_page_size)
    with transaction(session):
        list_state(session).fetched_at = started  # гасит плашку «в Keitaro есть изменения»
    known = set(session.scalars(select(Campaign.kt_campaign_id)))
    return [
        {"kt_campaign_id": c["id"], "name": c["name"]}
        for c in campaigns
        if _is_own(c, settings.campaign_prefix) and c["id"] not in known
    ]


def import_campaign(
    kt: KeitaroClient, session: Session, settings: Settings, kt_campaign_id: int
) -> tuple[Campaign, str | None]:
    """Возвращает нашу строку кампании и код ошибки первого Fetch (None — без ошибки)."""
    existing = session.scalar(select(Campaign).where(Campaign.kt_campaign_id == kt_campaign_id))
    if existing is not None:
        return existing, None
    found = kt.campaigns.get(kt_campaign_id)
    if not _is_own(found, settings.campaign_prefix):
        raise AppError(ErrorCode.CAMPAIGN_NOT_OWN, 403, {"campaign_id": kt_campaign_id})
    campaign = Campaign(kt_campaign_id=kt_campaign_id, name=found["name"])
    session.add(campaign)
    session.commit()
    return campaign, first_fetch(kt, session, campaign)
