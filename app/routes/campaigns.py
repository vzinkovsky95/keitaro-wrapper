"""POST /api/campaigns — создание кампании с двумя потоками (логика — в app/creator.py)."""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.creator import CreateRequest, create_campaign
from app.db import get_session
from app.editor.view import campaign_admin_url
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
            # адрес кампании в админке Keitaro (для кнопки «View in KT»)
            "admin_url": campaign_admin_url(settings, created.kt_campaign_id),
        },
        "streams": [
            {"id": s.get("id"), "name": s.get("name"), "type": s.get("type")}
            for s in created.streams
        ],
    }
