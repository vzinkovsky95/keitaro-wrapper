"""Таблицы базы.

Создатель кампаний (итерация 2):
campaigns          — наши кампании (созданы обёрткой или импортированы из Keitaro): id в
                     Keitaro (он и определяет кампанию; имена могут повторяться), имя, когда
                     заведена у нас и когда мы последний раз тянули её потоки (fetched_at;
                     пусто — ещё ни разу); kt_changed_at — когда пришёл сигнал по кампании в целом.
campaign_list_state — одна строка (id = 1) про список кампаний: kt_changed_at — сигнал «в
                     Keitaro что-то сохраняли» не про наши кампании, fetched_at — когда нажимали
                     «Fetch campaigns from KT». Строку вставляет миграция.
campaign_creations — журнал попыток создания. Строка пишется ДО первой записи в Keitaro и
                     обновляется по ходу, поэтому после сбоя (или падения самого приложения)
                     видно, что было создано и убрано ли: status=started без финала — повод
                     посмотреть в Keitaro, не осталась ли «сирота»-кампания.

Редактор (итерация 3):
streams       — потоки наших кампаний; kt_snapshot хранит ответ Keitaro целиком (на момент
                последнего Fetch/Push) для контрольного чтения; kt_missing_at — когда Fetch
                увидел, что потока в Keitaro больше нет; kt_changed_at — когда контрольное чтение
                нашло расхождение со снимком (основа синего цвета).
offers        — кэш офферов: название может быть пустым (оффер скрыт от роли или удалён);
                известное название пустым не затираем.
stream_offers — связки «поток–оффер» в модели «опубликовано vs желаемое»: published_* —
                что сейчас в Keitaro (по последнему Fetch/Push), kt_link_id — id связки в
                Keitaro, остающийся и после её исчезновения («была в Keitaro»); desired_* и
                pinned — что хотим мы. Жёлтый цвет — расхождение половин; он вычисляется
                (app/states.py), а не хранится. Инварианты держат CHECK-ограничения прямо в базе.
"""

from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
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
    fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Сигнал расширения по кампании без известного потока: синяя вся кампания.
    kt_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CampaignListState(Base):
    __tablename__ = "campaign_list_state"
    __table_args__ = (CheckConstraint("id = 1", name="ck_campaign_list_state_single_row"),)

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, autoincrement=False)
    kt_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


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


class Stream(Base):
    __tablename__ = "streams"

    id: Mapped[int] = mapped_column(primary_key=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey("campaigns.id", ondelete="CASCADE"))
    kt_stream_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    name: Mapped[str] = mapped_column(String)
    type: Mapped[str] = mapped_column(String)  # regular | default | forced
    position: Mapped[int] = mapped_column(Integer)
    kt_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB)
    kt_missing_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Когда мы убедились, что поток в Keitaro отличается от снимка (контрольное чтение).
    # Синий цвет: kt_changed_at > campaigns.fetched_at; Fetch двигает fetched_at вперёд и
    # тем самым гасит синий. То же поле пишет сигнал расширения браузера (app/signals.py).
    kt_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Offer(Base):
    __tablename__ = "offers"

    kt_offer_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    name: Mapped[str | None] = mapped_column(String)
    preview_path: Mapped[str | None] = mapped_column(String)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class StreamOffer(Base):
    __tablename__ = "stream_offers"
    __table_args__ = (
        UniqueConstraint("stream_id", "kt_offer_id", name="uq_stream_offers_stream_offer"),
        # published_state и published_share пусты или заполнены только вместе
        CheckConstraint(
            "(published_state IS NULL) = (published_share IS NULL)", name="ck_published_pair"
        ),
        CheckConstraint("published_state IN ('active', 'disabled')", name="ck_published_state"),
        CheckConstraint("desired_share BETWEEN 0 AND 100", name="ck_desired_share_range"),
        # убранный (серый) оффер имеет долю 0
        CheckConstraint("desired_active OR desired_share = 0", name="ck_removed_share_zero"),
        # закреплять можно только активный оффер (Remove снимает пин)
        CheckConstraint("NOT pinned OR desired_active", name="ck_pinned_only_active"),
    )

    # id растёт в порядке добавления: так стоят добавленные у нас и ещё не отправленные офферы
    id: Mapped[int] = mapped_column(primary_key=True)
    stream_id: Mapped[int] = mapped_column(ForeignKey("streams.id", ondelete="CASCADE"))
    kt_offer_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("offers.kt_offer_id"))

    # --- опубликовано: что сейчас в Keitaro (published_* пусты = связки там нет) ---
    # kt_link_id — id связки в Keitaro. Он СОХРАНЯЕТСЯ, когда связка из Keitaro пропала (удалили
    # в админке или убрали Push-ем): значение «была в Keitaro». Пустой kt_link_id — оффер добавлен
    # у нас и в Keitaro не отправлялся ни разу (такую строку Cancel удаляет).
    kt_link_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)
    published_state: Mapped[str | None] = mapped_column(String)  # active | disabled
    published_share: Mapped[int | None] = mapped_column(Integer)

    # --- желаемое: что хотим мы ---
    desired_active: Mapped[bool] = mapped_column(Boolean)  # False = серый (removed)
    desired_share: Mapped[int] = mapped_column(Integer)
    pinned: Mapped[bool] = mapped_column(Boolean, server_default=false())
