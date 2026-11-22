"""API редактора: список кампаний, Fetch, операции над потоками и связками, Push, Cancel.

Список кампаний — из нашей таблицы campaigns (создатель пишет туда сразу).
Любая операция возвращает обновлённый поток, Fetch — всю кампанию.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_session
from app.editor import check, fetch, ops, push, store, view
from app.keitaro import KeitaroClient, get_keitaro

router = APIRouter(prefix="/api")

Db = Annotated[Session, Depends(get_session)]
Cfg = Annotated[Settings, Depends(get_settings)]
Kt = Annotated[KeitaroClient, Depends(get_keitaro)]


class AddOfferBody(BaseModel):
    offer_id: int = Field(gt=0)


class PinBody(BaseModel):
    pinned: bool
    share: int | None = None  # ручной ввод доли: закрепить с этим значением


@router.get("/campaigns")
def list_campaigns(session: Db, settings: Cfg) -> list[dict[str, Any]]:
    return view.campaign_list(session, settings)


@router.get("/campaigns/{campaign_id}")
def get_campaign(campaign_id: int, session: Db, settings: Cfg) -> dict[str, Any]:
    return view.campaign_view(session, store.get_campaign(session, campaign_id), settings)


@router.post("/campaigns/{campaign_id}/fetch")
def fetch_streams(campaign_id: int, session: Db, settings: Cfg, kt: Kt) -> dict[str, Any]:
    campaign = store.get_campaign(session, campaign_id)
    fetch.fetch_campaign(kt, session, campaign)
    return view.campaign_view(session, campaign, settings)


@router.post("/campaigns/{campaign_id}/check")
def check_for_changes(campaign_id: int, session: Db, settings: Cfg, kt: Kt) -> dict[str, Any]:
    """Контрольное чтение при открытии: один GET потоков кампании, расхождения только помечаются."""
    campaign = store.get_campaign(session, campaign_id)
    check.check_campaign(kt, session, campaign)
    return view.campaign_view(session, campaign, settings)


@router.post("/streams/{stream_id}/offers")
def add_offer(
    stream_id: int, body: AddOfferBody, session: Db, settings: Cfg, kt: Kt
) -> dict[str, Any]:
    stream = ops.add_offer(kt, session, settings, stream_id, body.offer_id)
    return view.stream_view(session, stream, settings)


@router.post("/stream-offers/{link_id}/remove")
def remove_offer(link_id: int, session: Db, settings: Cfg) -> dict[str, Any]:
    return view.stream_view(session, ops.remove_offer(session, link_id), settings)


@router.post("/stream-offers/{link_id}/bring-back")
def bring_back(link_id: int, session: Db, settings: Cfg, kt: Kt) -> dict[str, Any]:
    return view.stream_view(session, ops.bring_back(kt, session, settings, link_id), settings)


@router.put("/stream-offers/{link_id}/pin")
def pin(link_id: int, body: PinBody, session: Db, settings: Cfg) -> dict[str, Any]:
    stream = ops.set_pin(session, link_id, body.pinned, body.share)
    return view.stream_view(session, stream, settings)


@router.post("/streams/{stream_id}/recalculate")
def recalculate(stream_id: int, session: Db, settings: Cfg) -> dict[str, Any]:
    return view.stream_view(session, ops.recalculate(session, stream_id), settings)


@router.post("/streams/{stream_id}/cancel")
def cancel(stream_id: int, session: Db, settings: Cfg) -> dict[str, Any]:
    return view.stream_view(session, ops.cancel(session, stream_id), settings)


@router.post("/streams/{stream_id}/push")
def push_stream(stream_id: int, session: Db, settings: Cfg, kt: Kt) -> dict[str, Any]:
    return view.stream_view(session, push.push_stream(kt, session, stream_id), settings)
