"""Клиент Keitaro Admin API — единственное место, где приложение ходит в Keitaro.

Собирает части в один объект: kt.dictionaries, kt.offers, kt.campaigns, kt.streams.
Все они делят одно HTTP-ядро (http.py) и одного стража записи (guard.py).
Методы добавляются только по потребности итерации; других методов записи нет.
"""

from functools import lru_cache

from app.config import Settings, get_settings
from app.keitaro.campaigns import Campaigns
from app.keitaro.dictionaries import Dictionaries
from app.keitaro.guard import WriteGuard
from app.keitaro.http import KeitaroHttp
from app.keitaro.offers import Offers
from app.keitaro.streams import Streams


class KeitaroClient:
    def __init__(self, settings: Settings):
        self._http = KeitaroHttp(settings)
        guard = WriteGuard(self._http, settings.campaign_prefix)
        self.dictionaries = Dictionaries(self._http, settings.dictionaries_cache_ttl)
        self.offers = Offers(self._http, settings.offers_cache_ttl)
        self.campaigns = Campaigns(self._http, guard)
        self.streams = Streams(self._http, guard)

    def close(self) -> None:
        self._http.close()


@lru_cache
def get_keitaro() -> KeitaroClient:
    """Зависимость FastAPI: один клиент на процесс."""
    return KeitaroClient(get_settings())
