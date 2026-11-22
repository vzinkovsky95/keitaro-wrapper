"""Сравнение потока в Keitaro со снимком — только по ЗНАЧИМЫМ полям.

Нужно для контрольного чтения: «в Keitaro что-то поменяли с последнего Fetch/Push?».
Служебные поля (updated_at, created_at, id связок и фильтров, stream_id, oid и т. п.)
не сравниваем — иначе будут ложные конфликты. Значимые поля (по договорённости ревью):
  offers — только (offer_id, share, state), порядок не важен;
  filters — (name, mode, payload); payload «DE» и ["DE"] — одно и то же, порядок не важен;
  filter_or — связка фильтров «ИЛИ» вместо «И» (нет значения ≡ False: так задано по умолчанию);
  action_type, action_payload, action_options (пусто, {} и None равны);
  schema, type, position, state.
Чистые функции: без базы и сети.
"""

import json
from typing import Any

# Порядок, в котором имена изменившихся полей попадают в ответ.
FIELDS = (
    "offers",
    "filters",
    "filter_or",
    "action_type",
    "action_payload",
    "action_options",
    "schema",
    "type",
    "position",
    "state",
)


def _payload(raw: Any) -> tuple[str, ...]:
    """Фильтр страны бывает строкой ("DE") и массивом (["RU", "US"]) — приводим к одному виду."""
    if raw is None or raw == "":
        return ()
    if isinstance(raw, list):
        return tuple(sorted(str(item) for item in raw))
    if isinstance(raw, str | int | float | bool):
        return (str(raw),)
    return (json.dumps(raw, sort_keys=True),)


def _offers(raw: Any) -> list[tuple[Any, Any, Any]]:
    items = [
        (o.get("offer_id"), o.get("share"), o.get("state"))
        for o in raw or []
        if isinstance(o, dict)
    ]
    return sorted(items, key=repr)


def _filters(raw: Any) -> list[tuple[Any, Any, tuple[str, ...]]]:
    items = [
        (f.get("name"), f.get("mode"), _payload(f.get("payload")))
        for f in raw or []
        if isinstance(f, dict)
    ]
    return sorted(items, key=repr)


def significant(stream: dict[str, Any]) -> dict[str, Any]:
    return {
        "offers": _offers(stream.get("offers")),
        "filters": _filters(stream.get("filters")),
        "filter_or": bool(stream.get("filter_or")),
        "action_type": stream.get("action_type") or None,
        "action_payload": stream.get("action_payload") or None,
        "action_options": stream.get("action_options") or None,
        "schema": stream.get("schema"),
        "type": stream.get("type"),
        "position": stream.get("position"),
        "state": stream.get("state"),
    }


def changed_fields(snapshot: dict[str, Any], fresh: dict[str, Any]) -> list[str]:
    """Какие значимые поля отличаются (пустой список — поток не менялся)."""
    before, after = significant(snapshot), significant(fresh)
    return [name for name in FIELDS if before[name] != after[name]]
