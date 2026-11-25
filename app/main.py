"""Точка входа FastAPI.

Собирает приложение: обработчики ошибок, API под /api, а если фронт собран
(каталог статики существует) — отдаёт его. Фронт — одностраничное приложение:
прямой адрес вроде /campaigns/1 должен открыть index.html, а маршрут выберет
сам фронт. Поэтому все GET-пути вне /api отдают файл из статики, а если такого
файла нет — index.html. Неизвестный /api/* остаётся JSON-ошибкой not_found.
"""

from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.responses import FileResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_session
from app.errors import AppError, ErrorCode, register_error_handlers
from app.logs import configure_logging
from app.routes import campaigns, dictionaries, editor, offers, signals


def create_app(static_dir: Path) -> FastAPI:
    app = FastAPI(title="keitaro-wrapper")
    register_error_handlers(app)
    for module in (dictionaries, offers, campaigns, editor, signals):
        app.include_router(module.router)

    @app.get("/api/health")
    def health(session: Annotated[Session, Depends(get_session)]) -> dict[str, str]:
        """Жив ли сервис и отвечает ли база."""
        try:
            session.execute(text("SELECT 1"))
        except SQLAlchemyError as exc:
            raise AppError(ErrorCode.DB_UNAVAILABLE, 503) from exc
        return {"status": "ok"}

    if static_dir.is_dir():
        root = static_dir.resolve()

        # Регистрируется ПОСЛЕ всех API-роутов, поэтому реальные /api/* он не перекрывает.
        @app.get("/{path:path}", include_in_schema=False)
        def frontend(path: str) -> FileResponse:
            if path == "api" or path.startswith("api/"):
                raise AppError(ErrorCode.NOT_FOUND, 404)
            candidate = (root / path).resolve()
            # is_relative_to — защита от выхода из каталога через ../
            if candidate.is_file() and candidate.is_relative_to(root):
                return FileResponse(candidate)
            return FileResponse(root / "index.html")

    return app


configure_logging(get_settings().log_level)
app = create_app(Path(get_settings().static_dir))
