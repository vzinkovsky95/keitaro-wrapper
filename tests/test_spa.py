"""Раздача фронта: прямые пути отдают index.html, /api/* остаётся JSON-ошибкой.

Приложение собирается со своим временным каталогом статики — тест не зависит
от того, собран ли настоящий фронт.
"""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def spa(tmp_path: Path) -> Iterator[TestClient]:
    (tmp_path / "index.html").write_text("<html>INDEX</html>")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "app.js").write_text("console.log(1)")
    (tmp_path.parent / "secret.txt").write_text("secret")
    yield TestClient(create_app(tmp_path))


def test_root_and_deep_path_return_index(spa: TestClient) -> None:
    assert "INDEX" in spa.get("/").text
    assert "INDEX" in spa.get("/campaigns/1").text


def test_existing_asset_is_served(spa: TestClient) -> None:
    assert spa.get("/assets/app.js").text == "console.log(1)"


def test_unknown_api_path_is_json_not_index(spa: TestClient) -> None:
    response = spa.get("/api/no-such-route")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_path_traversal_does_not_leak_files(spa: TestClient) -> None:
    response = spa.get("/%2e%2e/secret.txt")
    assert "secret" not in response.text
