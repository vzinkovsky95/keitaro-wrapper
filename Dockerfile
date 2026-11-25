# Многоступенчатая сборка: сначала фронт (Node), потом образ приложения (Python).
# Node в итоговый образ не попадает — от него остаётся только собранная статика.
FROM node:24-slim AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
# Dev-зависимости (pytest, ruff) тоже ставим: тесты гоняются в этом же образе.
COPY requirements.txt requirements-dev.txt ./
RUN pip install --no-cache-dir -r requirements-dev.txt
COPY pyproject.toml alembic.ini ./
COPY app ./app
COPY migrations ./migrations
COPY tests ./tests
COPY --from=frontend /frontend/dist ./static

# Приложение работает не от root. Код остаётся root-овым (приложение его не меняет); своему
# пользователю отданы только каталоги кэша pytest и ruff — тесты и линтер гоняются в этом образе.
RUN useradd --create-home --uid 10001 app \
    && mkdir .pytest_cache .ruff_cache \
    && chown app:app .pytest_cache .ruff_cache
USER app

# Миграции накатываются при каждом старте, потом поднимается сервер.
# exec — чтобы сигнал остановки получал сам uvicorn; открытые потоки событий (SSE) сами не
# закрываются, поэтому на завершение им даётся не больше трёх секунд.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --timeout-graceful-shutdown 3"]
