"""Requests go in; responses come out."""

import json
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient

from manufacturing_data_intelligence.api.analyses import find_snapshot
from manufacturing_data_intelligence.api.app import create_app
from manufacturing_data_intelligence.api.settings import Settings
from manufacturing_data_intelligence.core.snapshot import BatchMetadata, PlantSnapshot
from manufacturing_data_intelligence.core.validation import CycleEvent, ProductionStatus

SAVED_RESULTS = Path(__file__).parent.parent / "output" / "results.json"


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(Settings(allowed_origins=[])))


def snapshot_with(*pairs: tuple[str, str]) -> PlantSnapshot:
    """Build an Analysis with one Good Part for each pair of a Machine and a Product."""
    moment = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    snapshot = PlantSnapshot(BatchMetadata("production.csv", moment))
    for machine_id, product_id in pairs:
        snapshot.record_cycle(
            CycleEvent(
                timestamp=moment,
                machine_id=machine_id,
                product_id=product_id,
                cycle_time=10.0,
                production_status=ProductionStatus.COMPLETED,
                defect_count=0,
                temperature=40.0,
            )
        )
    return snapshot


def test_health_reports_that_the_api_is_running_and_its_version() -> None:
    client = TestClient(create_app(Settings(commit="abc123")))

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "commit": "abc123"}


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


def test_connection_string_is_hidden_when_settings_are_shown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_CONNECTION_STRING", "Server=db;PWD=private")

    settings = Settings()

    assert settings.database_connection_string.get_secret_value() == "Server=db;PWD=private"
    assert "private" not in f"{settings} {settings!r}"


def test_metadata_says_where_the_sample_figures_come_from(client: TestClient) -> None:
    response = client.get("/api/v1/metadata/sample")

    assert response.status_code == 200
    metadata = response.json()
    assert metadata["source_file"] == "sample_data.csv"
    assert metadata["schema_version"] == "1.0"
    assert datetime.fromisoformat(metadata["generated_at"]).tzinfo is not None


def test_summary_has_the_expected_sample_metrics(client: TestClient) -> None:
    response = client.get("/api/v1/summary/sample")

    assert response.status_code == 200
    metrics = response.json()["metrics"]
    assert metrics["total_records"] == 2500
    assert metrics["average_cycle_time"] == 60.67
    assert metrics["total_defects"] == 382
    assert metrics["production_count_by_machine"]["MC-008"] == 277
    assert metrics["error_rate_percentage"] == 0.72


def test_parts_have_the_expected_sample_figures(client: TestClient) -> None:
    response = client.get("/api/v1/parts/sample")

    assert response.status_code == 200
    assert response.json() == {"total_parts": 2369, "good_parts": 2136, "defective_parts": 233}


def test_summary_leaves_out_the_breakdowns_and_the_data_quality(client: TestClient) -> None:
    response = client.get("/api/v1/summary/sample")

    assert response.status_code == 200
    summary = response.json()
    assert list(summary) == ["metadata", "metrics", "parts"]
    report = client.get("/api/v1/analyses/sample").json()
    assert summary == {section: report[section] for section in summary}


def test_whole_report_is_exactly_the_saved_results_report(client: TestClient) -> None:
    response = client.get("/api/v1/analyses/sample")

    # The page shows this file while the API is asleep, so the two must not differ in anything.
    # Comparing text also compares the order of the keys and how numbers and dates are written.
    saved = json.loads(SAVED_RESULTS.read_text(encoding="utf-8"))
    assert json.dumps(response.json()) == json.dumps(saved)


@pytest.mark.parametrize(
    "old_address",
    [
        "metadata",
        "metrics/summary",
        "audit",
        "audit/invalid-rows",
        "machines",
        "machines/MC-001",
        "products",
        "products/PRD-001",
    ],
)
def test_replaced_addresses_are_gone(client: TestClient, old_address: str) -> None:
    response = client.get(f"/api/v1/analyses/sample/{old_address}")

    assert response.status_code == 404
    assert response.json() == {"code": "not_found", "message": "Not Found"}


def test_unknown_analysis_is_not_found(client: TestClient) -> None:
    response = client.get("/api/v1/metadata/3f1c0a9b-e27d-4856-a1d2-9c40e85b7f63")

    assert response.status_code == 404
    assert response.json() == {
        "code": "analysis_not_found",
        "message": "There is no Analysis with the ID '3f1c0a9b-e27d-4856-a1d2-9c40e85b7f63'",
    }


def test_machines_are_listed_without_their_products(client: TestClient) -> None:
    response = client.get("/api/v1/machines/sample")

    assert response.status_code == 200
    machines = response.json()
    assert list(machines) == [f"MC-{number:03}" for number in range(1, 9)]
    assert machines["MC-008"] == {
        "total_parts": 300,
        "good_parts": 277,
        "defective_parts": 23,
        "total_defects": 33,
        "average_cycle_time": 69.32,
    }


def test_products_are_listed_without_their_machines(client: TestClient) -> None:
    response = client.get("/api/v1/products/sample")

    assert response.status_code == 200
    products = response.json()
    assert list(products) == [f"PRD-{number:03}" for number in range(1, 6)]
    assert products["PRD-001"] == {
        "total_parts": 472,
        "good_parts": 429,
        "defective_parts": 43,
        "total_defects": 70,
    }


def test_single_machine_can_be_read(client: TestClient) -> None:
    machine = client.get("/api/v1/machines/sample/MC-008").json()

    assert machine["total_parts"] == 300
    assert machine["good_parts"] == 277
    assert machine["defective_parts"] == 23
    assert machine["total_defects"] == 33
    assert machine["average_cycle_time"] == 69.32
    assert machine["products"]["PRD-001"] == {
        "good_parts": 61,
        "defective_parts": 1,
        "share_percentage": 22.02,
    }


def test_single_product_can_be_read(client: TestClient) -> None:
    product = client.get("/api/v1/products/sample/PRD-001").json()

    assert product["total_parts"] == 472
    assert product["good_parts"] == 429
    assert product["defective_parts"] == 43
    assert product["total_defects"] == 70
    assert product["machines"]["MC-008"] == {
        "good_parts": 61,
        "defective_parts": 1,
        "share_percentage": 14.22,
    }


def test_products_of_one_machine_can_be_read(client: TestClient) -> None:
    response = client.get("/api/v1/machines/sample/MC-008/products")

    assert response.status_code == 200
    products = response.json()
    assert list(products) == [f"PRD-{number:03}" for number in range(1, 6)]
    assert products["PRD-001"] == {
        "good_parts": 61,
        "defective_parts": 1,
        "share_percentage": 22.02,
    }


def test_machines_that_made_one_product_can_be_read(client: TestClient) -> None:
    response = client.get("/api/v1/products/sample/PRD-001/machines")

    assert response.status_code == 200
    machines = response.json()
    assert list(machines) == [f"MC-{number:03}" for number in range(1, 9)]
    assert machines["MC-008"] == {
        "good_parts": 61,
        "defective_parts": 1,
        "share_percentage": 14.22,
    }


def test_one_product_on_one_machine_can_be_read(client: TestClient) -> None:
    response = client.get("/api/v1/machines/sample/MC-008/products/PRD-001")

    assert response.status_code == 200
    # The share is of the Machine's Good Parts, as in the Machine's own list of Products.
    assert response.json() == {
        "total_parts": 62,
        "good_parts": 61,
        "defective_parts": 1,
        "total_defects": 1,
        "share_percentage": 22.02,
    }


def test_product_made_by_another_machine_only_is_not_found() -> None:
    app = create_app(Settings(allowed_origins=[]))
    snapshot = snapshot_with(("Press 1", "PRD-001"), ("Press 2", "PRD-002"))
    app.dependency_overrides[find_snapshot] = lambda: snapshot

    response = TestClient(app).get("/api/v1/machines/any/Press 1/products/PRD-002")

    assert response.status_code == 404
    assert response.json() == {
        "code": "product_not_found",
        "message": "Machine 'Press 1' made no Product 'PRD-002'",
    }


@pytest.mark.parametrize(
    ("address", "code", "message"),
    [
        ("machines/sample/MC-999", "machine_not_found", "This Analysis has no Machine 'MC-999'"),
        ("products/sample/PRD-999", "product_not_found", "This Analysis has no Product 'PRD-999'"),
        (
            "machines/sample/MC-999/products",
            "machine_not_found",
            "This Analysis has no Machine 'MC-999'",
        ),
        (
            "machines/sample/MC-999/products/PRD-001",
            "machine_not_found",
            "This Analysis has no Machine 'MC-999'",
        ),
        (
            "machines/sample/MC-001/products/PRD-999",
            "product_not_found",
            "Machine 'MC-001' made no Product 'PRD-999'",
        ),
        (
            "products/sample/PRD-999/machines",
            "product_not_found",
            "This Analysis has no Product 'PRD-999'",
        ),
    ],
)
def test_unknown_machine_or_product_is_not_found(
    client: TestClient, address: str, code: str, message: str
) -> None:
    response = client.get(f"/api/v1/{address}")

    assert response.status_code == 404
    assert response.json() == {"code": code, "message": message}


@pytest.mark.parametrize(
    "awkward_id", ["Line 1", "Línea/Ñ 2", "A//B", "/A", "A/", "50%", "a?b#c", "+1"]
)
def test_ids_with_special_characters_can_be_read(awkward_id: str) -> None:
    app = create_app(Settings(allowed_origins=[]))
    app.dependency_overrides[find_snapshot] = lambda: snapshot_with((awkward_id, awkward_id))
    client = TestClient(app)
    encoded_id = quote(awkward_id, safe="")

    machine = client.get(f"/api/v1/machines/any/{encoded_id}")
    product = client.get(f"/api/v1/products/any/{encoded_id}")
    products_of_machine = client.get(f"/api/v1/machines/any/{encoded_id}/products")
    machines_of_product = client.get(f"/api/v1/products/any/{encoded_id}/machines")
    product_on_machine = client.get(f"/api/v1/machines/any/{encoded_id}/products/{encoded_id}")

    assert machine.status_code == 200
    assert list(machine.json()["products"]) == [awkward_id]
    assert product.status_code == 200
    assert list(product.json()["machines"]) == [awkward_id]
    assert products_of_machine.status_code == 200
    assert list(products_of_machine.json()) == [awkward_id]
    assert machines_of_product.status_code == 200
    assert list(machines_of_product.json()) == [awkward_id]
    assert product_on_machine.status_code == 200
    assert product_on_machine.json()["good_parts"] == 1


def test_id_with_a_slash_can_also_be_written_as_it_is() -> None:
    app = create_app(Settings(allowed_origins=[]))
    app.dependency_overrides[find_snapshot] = lambda: snapshot_with(("Hall 1/Press", "PRD-001"))

    client = TestClient(app)

    machine = client.get("/api/v1/machines/any/Hall 1/Press")
    product = client.get("/api/v1/machines/any/Hall 1/Press/products/PRD-001")

    assert machine.status_code == 200
    assert list(machine.json()["products"]) == ["PRD-001"]
    assert product.status_code == 200
    assert product.json()["good_parts"] == 1


@pytest.mark.parametrize("product_id", ["X/products/Y", "products/Y", "X/products"])
def test_product_on_a_machine_can_have_products_in_its_id(product_id: str) -> None:
    app = create_app(Settings(allowed_origins=[]))
    app.dependency_overrides[find_snapshot] = lambda: snapshot_with(("Hall 1/Press", product_id))
    client = TestClient(app)

    encoded = client.get(
        f"/api/v1/machines/any/Hall%201%2FPress/products/{quote(product_id, safe='')}"
    )
    plain = client.get(f"/api/v1/machines/any/Hall 1/Press/products/{product_id}")

    assert encoded.status_code == 200
    assert encoded.json()["good_parts"] == 1
    assert plain.status_code == 200
    assert plain.json()["good_parts"] == 1


def test_audit_summary_counts_the_records_and_errors(client: TestClient) -> None:
    response = client.get("/api/v1/audit/summary/sample")

    assert response.status_code == 200
    assert response.json() == {
        "valid_records": 2482,
        "invalid_records": 18,
        "errors_by_code": {
            "missing_value": 9,
            "invalid_format": 2,
            "out_of_range": 6,
            "unknown_value": 0,
            "duplicate_record": 1,
        },
        "error_rate_percentage": 0.72,
    }


INVALID_ROWS = "/api/v1/audit/invalid-rows/sample"


def test_invalid_rows_are_listed_with_their_errors(client: TestClient) -> None:
    page = client.get(INVALID_ROWS).json()

    assert page["total_rows"] == 18
    assert len(page["rows"]) == 18
    assert page["rows"][2] == {
        "row_number": 334,
        "errors": [
            {
                "field": "Cycle Time",
                "code": "out_of_range",
                "raw_value": "-5.0",
                "message": "Must be >= 0",
            }
        ],
    }
    assert page["rows"][-1]["errors"][0]["raw_value"].keys() == {"Timestamp", "Machine ID"}


def test_invalid_rows_can_be_paged(client: TestClient) -> None:
    pages = [
        client.get(INVALID_ROWS, params={"limit": 8, "offset": offset}).json()
        for offset in (0, 8, 16, 24)
    ]

    # The total counts every matching row, so a reader knows how many pages there are.
    assert [(page["total_rows"], page["limit"], page["offset"]) for page in pages] == [
        (18, 8, 0),
        (18, 8, 8),
        (18, 8, 16),
        (18, 8, 24),
    ]
    assert [[row["row_number"] for row in page["rows"]] for page in pages] == [
        [72, 156, 334, 385, 421, 667, 906, 981],
        [1128, 1211, 1445, 1721, 1765, 1889, 1981, 2095],
        [2211, 2401],
        [],
    ]


def test_invalid_rows_can_be_filtered_and_paged_together(client: TestClient) -> None:
    page = client.get(f"{INVALID_ROWS}?error_code=out_of_range&limit=2&offset=2").json()

    assert page["total_rows"] == 6
    assert [row["row_number"] for row in page["rows"]] == [1211, 1445]


@pytest.mark.parametrize(
    ("parameters", "wrong_parameter"),
    [
        ({"error_code": "typo"}, "error_code"),
        ({"limit": 0}, "limit"),
        ({"limit": 501}, "limit"),
        ({"limit": "many"}, "limit"),
        ({"offset": -1}, "offset"),
    ],
)
def test_invalid_request_uses_the_shared_error_format(
    client: TestClient, parameters: dict[str, str | int], wrong_parameter: str
) -> None:
    response = client.get(INVALID_ROWS, params=parameters)

    assert response.status_code == 422
    error = response.json()
    assert error.keys() == {"code", "message"}
    assert error["code"] == "invalid_request"
    assert error["message"].startswith(f"{wrong_parameter}: ")


def test_unexpected_error_hides_its_details() -> None:
    def fail() -> PlantSnapshot:
        raise RuntimeError("secret detail")

    app = create_app(Settings(allowed_origins=[]))
    app.dependency_overrides[find_snapshot] = fail
    # Otherwise the test client raises the error instead of showing the response.
    client = TestClient(app, raise_server_exceptions=False)

    response = client.get("/api/v1/audit/summary/sample")

    assert response.status_code == 500
    assert response.json() == {
        "code": "internal_server_error",
        "message": "Something went wrong. Try again later.",
    }


def test_documentation_is_served_with_scalar(client: TestClient) -> None:
    response = client.get("/docs")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "@scalar/api-reference@" in response.text, "the version must be pinned"
    assert "/openapi.json" in response.text


def test_documented_examples_are_what_the_api_really_answers(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]

    for path, operations in paths.items():
        if "get" not in operations:  # The upload has its own test.
            continue
        read = operations["get"]
        # Send the request with the example value of every parameter that has one.
        values = {
            parameter["name"]: parameter["examples"]["sample"]["value"]
            for parameter in read.get("parameters", [])
            if "examples" in parameter
        }
        address = path.format(**values)
        query = {name: value for name, value in values.items() if f"{{{name}}}" not in path}

        response = client.get(address, params=query)

        assert response.status_code == 200, address
        assert response.json() == read["responses"]["200"]["content"]["application/json"]["example"]


def test_documentation_has_a_section_for_each_kind_of_endpoint(client: TestClient) -> None:
    document = client.get("/openapi.json").json()

    sections: dict[str, list[str]] = {section["name"]: [] for section in document["tags"]}
    for path, operations in document["paths"].items():
        for method, operation in operations.items():
            [section] = operation["tags"]
            sections[section].append(f"{method.upper()} {path.removeprefix('/api/v1')}")

    # As lists of pairs, because the page shows the sections and their endpoints in this order.
    assert list(sections.items()) == [
        (
            "Summary",
            [
                "GET /analyses",
                "POST /analyses",
                "GET /analyses/{analysis_id}",
                "GET /summary/{analysis_id}",
                "GET /metadata/{analysis_id}",
                "GET /parts/{analysis_id}",
            ],
        ),
        (
            "Data quality",
            ["GET /audit/summary/{analysis_id}", "GET /audit/invalid-rows/{analysis_id}"],
        ),
        (
            "Machines",
            [
                "GET /machines/{analysis_id}",
                "GET /machines/{analysis_id}/{machine_id}",
                "GET /machines/{analysis_id}/{machine_id}/products",
                "GET /machines/{analysis_id}/{machine_id}/products/{product_id}",
            ],
        ),
        (
            "Products",
            [
                "GET /products/{analysis_id}",
                "GET /products/{analysis_id}/{product_id}",
                "GET /products/{analysis_id}/{product_id}/machines",
            ],
        ),
    ]
    assert all(section["description"] for section in document["tags"])


def test_every_figure_documents_the_shared_error_format(client: TestClient) -> None:
    document = client.get("/openapi.json").json()

    for path, operations in document["paths"].items():
        if "{analysis_id}" not in path:
            continue
        for status in ("404", "422", "503"):
            content = operations["get"]["responses"][status]["content"]["application/json"]
            assert content["schema"] == {"$ref": "#/components/schemas/ErrorResponse"}
            assert content["example"].keys() == {"code", "message"}
    # The framework's own error format would mislead readers.
    assert "HTTPValidationError" not in document["components"]["schemas"]
