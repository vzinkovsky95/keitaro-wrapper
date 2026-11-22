"""GET /api/dictionaries — всё для формы создания: списки домен/группа/источник,
значения по умолчанию из .env и префикс кампаний (форма показывает его перед именем)."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends

from app.config import Settings, get_settings
from app.keitaro import KeitaroClient, get_keitaro

router = APIRouter(prefix="/api")


def _id_name(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{"id": item["id"], "name": item["name"]} for item in items]


@router.get("/dictionaries")
def dictionaries(
    kt: Annotated[KeitaroClient, Depends(get_keitaro)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    return {
        "campaign_prefix": settings.campaign_prefix,
        "domains": _id_name(kt.dictionaries.domains()),
        "groups": _id_name(kt.dictionaries.campaign_groups()),
        "traffic_sources": _id_name(kt.dictionaries.traffic_sources()),
        "defaults": {
            "domain_id": settings.default_domain_id,
            "group_id": settings.default_group_id,
            "traffic_source_id": settings.default_traffic_source_id,
        },
    }
