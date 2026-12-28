"""Requests go in; responses come out."""

import pytest
from fastapi.testclient import TestClient

from manufacturing_data_intelligence.api.app import create_app
from manufacturing_data_intelligence.api.settings import Settings


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(Settings(allowed_origins=[])))


def test_health_reports_that_the_api_is_running(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_unknown_address_uses_the_shared_error_format(client: TestClient) -> None:
    response = client.get("/nothing-here")

    assert response.status_code == 404
    assert response.json() == {"code": "not_found", "message": "Not Found"}


def test_wrong_method_uses_the_shared_error_format(client: TestClient) -> None:
    response = client.delete("/health")

    assert response.status_code == 405
    assert response.json() == {"code": "method_not_allowed", "message": "Method Not Allowed"}
    assert response.headers["allow"] == "GET"


def test_only_configured_addresses_may_call_from_a_browser() -> None:
    settings = Settings(allowed_origins=["https://page.example"])
    client = TestClient(create_app(settings))

    listed = client.get("/health", headers={"Origin": "https://page.example"})
    unlisted = client.get("/health", headers={"Origin": "https://other.example"})

    assert listed.headers["access-control-allow-origin"] == "https://page.example"
    # The browser blocks the page when this header is missing.
    assert "access-control-allow-origin" not in unlisted.headers


def test_errors_can_be_read_from_an_allowed_page() -> None:
    settings = Settings(allowed_origins=["https://page.example"])
    client = TestClient(create_app(settings))

    response = client.get("/nothing-here", headers={"Origin": "https://page.example"})

    assert response.status_code == 404
    assert response.headers["access-control-allow-origin"] == "https://page.example"


def test_allowed_addresses_are_read_from_a_comma_separated_variable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ALLOWED_ORIGINS", "https://page.example, http://localhost:8080,")

    assert Settings().allowed_origins == ["https://page.example", "http://localhost:8080"]
