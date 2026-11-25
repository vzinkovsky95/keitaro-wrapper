"""Заведение кампаний: создание с двумя потоками (app/creator.py) и импорт уже существующих
из Keitaro (app/campaign_import.py)."""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy.orm import Session

from app.campaign_import import import_campaign, list_importable
from app.config import Settings, get_settings
from app.creator import CreateRequest, create_campaign
from app.db import get_session
from app.keitaro import KeitaroClient, get_keitaro

router = APIRouter(prefix="/api")


class CampaignCreateBody(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    geo: str
    offer_id: int = Field(gt=0)
    # Не передали — берём значения по умолчанию из .env
    domain_id: int | None = None
    group_id: int | None = None
    traffic_source_id: int | None = None


@router.post("/campaigns", status_code=201)
def create(
    body: CampaignCreateBody,
    kt: Annotated[KeitaroClient, Depends(get_keitaro)],
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, object]:
    created = create_campaign(
        kt,
        session,
        settings,
        CreateRequest(
            name=body.name,
            geo=body.geo,
            offer_id=body.offer_id,
            domain_id=body.domain_id or settings.default_domain_id,
            group_id=body.group_id or settings.default_group_id,
            traffic_source_id=body.traffic_source_id or settings.default_traffic_source_id,
        ),
    )
    return {
        "campaign": {
            "id": created.kt_campaign_id,
            "local_id": created.local_id,  # id в нашей таблице: по нему открывается редактор
            "name": created.name,
        },
        "fetch_error": created.fetch_error,
    }


class CampaignImportBody(BaseModel):
    kt_campaign_id: int = Field(gt=0)


@router.post("/keitaro-campaigns")
def importable_campaigns(
    kt: Annotated[KeitaroClient, Depends(get_keitaro)],
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> list[dict[str, object]]:
    """«Fetch campaigns from KT»: наши (по префиксу) кампании из Keitaro, которых ещё нет в базе.
    POST, потому что отмечает в базе, что список читали."""
    return list_importable(kt, session, settings)


@router.post("/campaigns/import", status_code=201)
def import_from_keitaro(
    body: CampaignImportBody,
    kt: Annotated[KeitaroClient, Depends(get_keitaro)],
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, object]:
    campaign, fetch_error = import_campaign(kt, session, settings, body.kt_campaign_id)
    return {"campaign": {"local_id": campaign.id}, "fetch_error": fetch_error}
