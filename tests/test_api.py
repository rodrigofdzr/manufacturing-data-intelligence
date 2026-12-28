"""Requests go in; responses come out."""

import json
from datetime import datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from manufacturing_data_intelligence.api.app import create_app
from manufacturing_data_intelligence.api.sample import SAMPLE_SNAPSHOT
from manufacturing_data_intelligence.api.settings import Settings
from manufacturing_data_intelligence.core.ingestion import analyze_csv
from manufacturing_data_intelligence.core.report import build_results_report
from manufacturing_data_intelligence.core.snapshot import PlantSnapshot

SAMPLE_FILE = Path(__file__).parent.parent / "data" / "sample_data.csv"


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(Settings(allowed_origins=[])))


@pytest.fixture
def sample() -> PlantSnapshot:
    return SAMPLE_SNAPSHOT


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


def test_metadata_says_where_the_sample_figures_come_from(client: TestClient) -> None:
    response = client.get("/api/v1/analyses/sample/metadata")

    assert response.status_code == 200
    metadata = response.json()
    assert metadata["source_file"] == "sample_data.csv"
    assert metadata["schema_version"] == "1.0"
    assert datetime.fromisoformat(metadata["generated_at"]).tzinfo is not None


def test_summary_has_the_expected_sample_figures(client: TestClient) -> None:
    summary = client.get("/api/v1/analyses/sample/metrics/summary").json()

    assert summary["metrics"]["total_records"] == 2500
    assert summary["metrics"]["average_cycle_time"] == 60.67
    assert summary["metrics"]["total_defects"] == 382
    assert summary["metrics"]["error_rate_percentage"] == 0.72
    assert summary["parts"] == {"total_parts": 2369, "good_parts": 2136, "defective_parts": 233}


def test_summary_is_exactly_the_results_report(client: TestClient, sample: PlantSnapshot) -> None:
    response = client.get("/api/v1/analyses/sample/metrics/summary")

    # Comparing text also compares the order of the keys and how numbers and dates are written.
    assert json.dumps(response.json()) == json.dumps(build_results_report(sample))


def test_built_in_sample_matches_the_sample_file(sample: PlantSnapshot) -> None:
    analyzed = analyze_csv(SAMPLE_FILE, sample.metadata.generated_at)

    assert analyzed == sample, (
        "The built-in sample is out of date. Analyze data/sample_data.csv again "
        "and copy its snapshot.json to api/sample_snapshot.json."
    )


def test_unknown_analysis_is_not_found(client: TestClient) -> None:
    response = client.get("/api/v1/analyses/other/metadata")

    assert response.status_code == 404
    assert response.json() == {
        "code": "analysis_not_found",
        "message": "There is no Analysis with the ID 'other'",
    }
