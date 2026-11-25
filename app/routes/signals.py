"""POST /api/signals — сигнал расширения (по отдельному токену), GET /api/events — поток
событий для открытых вкладок обёртки."""

import hmac
from typing import Annotated

from fastapi import APIRouter, Depends, Header
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_session
from app.errors import AppError, ErrorCode
from app.events import broker
from app.signals import apply_signal

router = APIRouter(prefix="/api")


class SignalBody(BaseModel):
    campaign_id: int | None = None  # id кампании в Keitaro
    stream_id: int | None = None  # id потока в Keitaro


def require_signal_token(
    settings: Annotated[Settings, Depends(get_settings)],
    x_signal_token: Annotated[str, Header()] = "",
) -> None:
    expected = settings.signal_token.get_secret_value()
    # compare_digest — сравнение за постоянное время; пустой токен в настройках не принимает никого
    if not expected or not hmac.compare_digest(x_signal_token.encode(), expected.encode()):
        raise AppError(ErrorCode.SIGNAL_UNAUTHORIZED, 401)


@router.post("/signals", dependencies=[Depends(require_signal_token)])
def receive_signal(
    body: SignalBody, session: Annotated[Session, Depends(get_session)]
) -> dict[str, str]:
    event = apply_signal(session, body.campaign_id, body.stream_id)
    broker.publish(event)
    return {"scope": event["scope"]}


@router.get("/events")
async def events(settings: Annotated[Settings, Depends(get_settings)]) -> StreamingResponse:
    return StreamingResponse(
        broker.stream(settings.sse_keepalive_seconds),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
