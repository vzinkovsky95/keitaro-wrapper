"""Каркас: /api/health отвечает, ошибки приходят JSON-ом с кодом."""

from fastapi.testclient import TestClient


def test_health_ok(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_unknown_api_path_returns_error_code(client: TestClient) -> None:
    response = client.get("/api/no-such-route")
    assert response.status_code == 404
    assert response.json() == {"error": {"code": "not_found", "details": {}}}


def test_wrong_method_is_http_error_not_internal(client: TestClient) -> None:
    response = client.post("/api/health")
    assert response.status_code == 405
    assert response.json() == {"error": {"code": "http_error", "details": {"status": 405}}}
