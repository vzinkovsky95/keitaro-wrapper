"""Таблицы базы: создатель кампаний.

campaigns          — наши кампании: id в Keitaro, имя, когда создана и когда мы
                     последний раз тянули её потоки (fetched_at).
campaign_creations — журнал попыток создания. Строка пишется ДО первой записи в Keitaro и
                     обновляется по ходу, поэтому после сбоя (или падения самого приложения)
                     видно, что было создано и убрано ли: status=started без финала — повод
                     посмотреть в Keitaro, не осталась ли «сирота»-кампания.
"""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import BigInteger, DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class CreationStatus(StrEnum):
    STARTED = "started"  # попытка идёт (или приложение упало посреди неё)
    CREATED = "created"  # кампания и оба потока созданы
    FAILED = "failed"  # Keitaro явно отказал в создании кампании (4xx) — её точно нет
    ROLLED_BACK = "rolled_back"  # упали на потоке, кампанию отправили в архив
    ROLLBACK_FAILED = "rollback_failed"  # упали, и убрать кампанию не удалось — разобрать руками
    # Запрос на создание кампании ушёл, но ответа с id нет (обрыв, 5xx, ответ без id): кампания
    # могла создаться. Откатывать нечем — проверить в Keitaro руками по имени.
    UNKNOWN_RESULT = "unknown_result"


class Campaign(Base):
    __tablename__ = "campaigns"

    id: Mapped[int] = mapped_column(primary_key=True)
    kt_campaign_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    name: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CampaignCreation(Base):
    __tablename__ = "campaign_creations"

    id: Mapped[int] = mapped_column(primary_key=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    requested_name: Mapped[str] = mapped_column(String)
    geo: Mapped[str] = mapped_column(String)
    offer_id: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String)
    kt_campaign_id: Mapped[int | None] = mapped_column(BigInteger)
    failed_step: Mapped[str | None] = mapped_column(String)
    error_code: Mapped[str | None] = mapped_column(String)
