"""Push: отправляет желаемое состояние потока в Keitaro.

PUT /streams/{id} уходит ТОЛЬКО с {"offers": [...]} — активные связки с их долями. Тело из
снимка не собираем: устаревший снимок затёр бы чужие фильтры и редирект. Убранные и
disabled-связки не отправляются. Отправить можно, только если доли активных дают ровно 100%
(или активных нет вовсе).
PUT заменяет список offers ЦЕЛИКОМ (замер на стенде 25.11, FACTS.md): что не отправили, того
в потоке не станет. Остальные поля потока PUT не трогает.
После успеха опубликованное := то, что Keitaro вернул на повторном чтении.
Запросы: 1 GET контрольного чтения, 2 GET стража (поток, его кампания), PUT, 1 GET потока.
"""

from sqlalchemy.orm import Session

from app.db import transaction
from app.editor.check import check_before_push
from app.editor.links import (
    display_order,
    ensure_can_push,
    parse_links,
    stream_is_dirty,
    sync_published,
)
from app.editor.ops import require_editable
from app.editor.store import get_stream, links_of
from app.errors import AppError, ErrorCode
from app.keitaro import KeitaroClient
from app.models import Stream


def push_stream(kt: KeitaroClient, session: Session, stream_id: int) -> Stream:
    stream = get_stream(session, stream_id)
    require_editable(stream)
    # в Keitaro офферы уходят в том же порядке, в каком показаны: уже стоявшие не переставляются
    links = display_order(stream.kt_snapshot, links_of(session, stream))
    if not stream_is_dirty(links):
        raise AppError(ErrorCode.NOTHING_TO_PUSH, 409, {"stream_id": stream.id})
    ensure_can_push(links)
    # Поток изменили в Keitaro после Fetch? Тогда отказ, и PUT не уходит.
    check_before_push(kt, session, stream)

    offers = [
        {"offer_id": link.kt_offer_id, "state": "active", "share": link.desired_share}
        for link in links
        if link.desired_active
    ]
    kt.streams.update(stream.kt_stream_id, {"offers": offers})
    fresh = kt.streams.get(stream.kt_stream_id)

    with transaction(session):
        stream.kt_snapshot = fresh
        sync_published(session, stream, links, parse_links(fresh), mirror=False)
    return stream
