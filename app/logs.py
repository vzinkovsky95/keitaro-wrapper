"""Логи приложения: одна строка на событие, читаемо в docker logs.

Настраивается только логгер "app" (и всё внутри него). Корневой логгер не трогаем намеренно:
на DEBUG библиотеки HTTP пишут заголовки запросов, а в них ключ Keitaro. Своих сообщений с
ключом или заголовками у нас нет — это проверяет тест.
"""

import logging

_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def configure_logging(level: str) -> None:
    logger = logging.getLogger("app")
    logger.setLevel(level.upper())  # неизвестный уровень — ошибка при старте
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter(_FORMAT))
        logger.addHandler(handler)
