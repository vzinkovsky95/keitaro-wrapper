"""Офферы для формы: поиск для автокомплита и проверка оффера по введённому id."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends

from app.config import Settings, get_settings
from app.keitaro import KeitaroClient, get_keitaro
from app.offer_check import ensure_offer_addable

router = APIRouter(prefix="/api")


@router.get("/offers")
def search_offers(
    kt: Annotated[KeitaroClient, Depends(get_keitaro)], q: str = ""
) -> list[dict[str, Any]]:
    """Поиск по id и названию. Keitaro не умеет искать и листать офферы сам, поэтому
    берём все видимые роли офферы одним запросом и фильтруем у себя."""
    needle = q.strip().lower()
    return [
        {"id": offer["id"], "name": offer["name"]}
        for offer in kt.offers.all()
        if needle in str(offer["id"]) or needle in str(offer["name"]).lower()
    ]


@router.get("/offers/{offer_id}")
def check_offer(
    offer_id: int,
    kt: Annotated[KeitaroClient, Depends(get_keitaro)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    """Можно ли добавить оффер с таким id. Нельзя — вернётся ошибка с кодом (404/403).
    name = null, если оффер существует, но роль его названия не видит."""
    lookup = ensure_offer_addable(kt, offer_id, settings.allow_forbidden_offers)
    name = lookup.offer["name"] if lookup.offer else None
    return {"id": offer_id, "name": name, "access": lookup.access.value}
