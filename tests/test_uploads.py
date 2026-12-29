"""Uploading a file and looking up its figures, over HTTP."""

import asyncio
import re
from collections.abc import AsyncIterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from threading import Event
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from httpx2 import ASGITransport, AsyncClient, Response

from csv_header import HEADER
from manufacturing_data_intelligence.api.app import create_app
from manufacturing_data_intelligence.api.schemas import CreatedAnalysis
from manufacturing_data_intelligence.api.settings import Settings
from manufacturing_data_intelligence.api.storage import (
    InMemorySnapshotStore,
    StorageUnavailableError,
)
from manufacturing_data_intelligence.core.snapshot import BatchMetadata, PlantSnapshot

SAMPLE_FILE = Path(__file__).parent.parent / "data" / "sample_data.csv"
API = "/api/v1"
ANALYSES = f"{API}/analyses"

SMALL_FILE = f"""{HEADER}
2026-01-01 08:00:00,Press 1,PRD-001,10.0,Completed,0,40
2026-01-01 08:01:00,Press 1,PRD-001,20.5,Rejected,2,40
2026-01-01 08:02:00,Press 1,PRD-001,,Completed,0,40
""".encode()


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(Settings(allowed_origins=[])))


def test_upload_returns_an_id_and_the_plant_snapshot(client: TestClient) -> None:
    response = client.post(ANALYSES, files={"file": ("production.csv", SMALL_FILE)})

    assert response.status_code == 201
    created = response.json()
    assert created.keys() == {"analysis_id", "snapshot", "report"}
    snapshot = created["snapshot"]
    assert snapshot["metadata"]["source_file"] == "production.csv"
    assert snapshot["ingestion_audit"]["valid_records"] == 2
    assert snapshot["machines"]["Press 1"]["cycle_time_sum"] == 30.5
    assert [row["row_number"] for row in snapshot["invalid_rows"]] == [3]


def test_new_id_is_a_random_uuid_with_dashes(client: TestClient) -> None:
    created = client.post(ANALYSES, files={"file": ("production.csv", SMALL_FILE)}).json()

    # The 4 means that it is random. A version 7 would show when the Analysis was created.
    random_uuid = "[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}"
    assert re.fullmatch(random_uuid, created["analysis_id"])


def test_analyses_can_be_listed_by_id(client: TestClient) -> None:
    created = client.post(ANALYSES, files={"file": ("production.csv", SMALL_FILE)}).json()

    listed = client.get(ANALYSES)

    assert listed.status_code == 200
    # The sample is always there, and comes first.
    assert list(listed.json()) == ["sample", created["analysis_id"]]
    assert listed.json()[created["analysis_id"]] == created["report"]["metadata"]


def test_every_figure_can_be_looked_up_with_the_new_id(client: TestClient) -> None:
    created = client.post(ANALYSES, files={"file": ("sample_data.csv", SAMPLE_FILE.read_bytes())})
    analysis_id = created.json()["analysis_id"]

    metadata = client.get(f"{API}/metadata/{analysis_id}").json()
    assert metadata == created.json()["snapshot"]["metadata"]
    # The same file as the built-in sample, so everything but the time must match it.
    for address in (
        "parts/{id}",
        "audit/summary/{id}",
        "audit/invalid-rows/{id}",
        "machines/{id}",
        "machines/{id}/MC-008",
        "machines/{id}/MC-008/products",
        "machines/{id}/MC-008/products/PRD-001",
        "products/{id}",
        "products/{id}/PRD-001",
        "products/{id}/PRD-001/machines",
    ):
        uploaded = client.get(f"{API}/{address.format(id=analysis_id)}")
        assert uploaded.status_code == 200
        assert uploaded.json() == client.get(f"{API}/{address.format(id='sample')}").json()
    summary = client.get(f"{API}/summary/{analysis_id}").json()
    assert summary["metadata"] == metadata
    assert summary["parts"] == {"total_parts": 2369, "good_parts": 2136, "defective_parts": 233}
    # The address in the header must work too, not only look right.
    assert created.headers["location"] == f"{ANALYSES}/{analysis_id}"
    report = client.get(created.headers["location"]).json()
    assert report == created.json()["report"]
    assert report["metadata"] == metadata
    assert report["metrics"]["total_records"] == 2500
    assert report["metrics"]["average_cycle_time"] == 60.67


def test_documented_upload_example_is_what_the_api_really_answers(client: TestClient) -> None:
    upload = client.get("/openapi.json").json()["paths"][ANALYSES]["post"]
    documented = upload["responses"]["201"]["content"]["application/json"]["example"]

    created = client.post(ANALYSES, files={"file": ("sample_data.csv", SAMPLE_FILE.read_bytes())})

    answer = created.json()
    # The endpoint builds its own response, so FastAPI doesn't check it against the documentation.
    CreatedAnalysis.model_validate(answer)
    # Only the ID and the time can differ between two uploads of the same file.
    assert len(answer["analysis_id"]) == len(documented["analysis_id"])
    documented["analysis_id"] = answer["analysis_id"]
    generated_at = answer["snapshot"]["metadata"]["generated_at"]
    documented["snapshot"]["metadata"]["generated_at"] = generated_at
    documented["report"]["metadata"]["generated_at"] = generated_at
    # FastAPI leaves null values out of the documentation. The Duplicate Record has the only one.
    [duplicate] = documented["snapshot"]["invalid_rows"][-1]["errors"]
    assert "field" not in duplicate
    duplicate["field"] = None
    assert answer == documented


def test_upload_documents_its_errors_in_the_shared_format(client: TestClient) -> None:
    responses = client.get("/openapi.json").json()["paths"][ANALYSES]["post"]["responses"]

    assert responses.keys() == {"201", "413", "415", "422", "503"}
    for status in ("413", "415", "422", "503"):
        content = responses[status]["content"]["application/json"]
        assert content["schema"] == {"$ref": "#/components/schemas/ErrorResponse"}
        assert content["example"].keys() == {"code", "message"}


@pytest.mark.parametrize(
    ("file_name", "content", "status", "code", "message"),
    [
        (
            "production.xlsx",
            SMALL_FILE,
            415,
            "unsupported_file_type",
            "Unsupported file type. Use a .csv or .json file.",
        ),
        ("production.csv", b"", 422, "unusable_file", "The file is empty."),
        (
            "production.json",
            b"{}",
            422,
            "unusable_file",
            "The file must be a JSON array of record objects.",
        ),
    ],
)
def test_file_that_cannot_be_analyzed_is_explained(
    client: TestClient, file_name: str, content: bytes, status: int, code: str, message: str
) -> None:
    response = client.post(ANALYSES, files={"file": (file_name, content)})

    assert response.status_code == status
    assert response.json() == {"code": code, "message": message}


# Written by hand, because the test client won't send a file without a name.
NAMELESS_FILE = (
    b'--limit\r\nContent-Disposition: form-data; name="file"; filename=""\r\n'
    b"Content-Type: application/octet-stream\r\n\r\n\r\n--limit--\r\n"
)
NAMELESS_FILE_WITH_CONTENT = NAMELESS_FILE.replace(b"\r\n\r\n", b"\r\n\r\nsome text", 1)
TEXT_FIELD = NAMELESS_FILE_WITH_CONTENT.replace(b'; filename=""', b"")
OTHER_FIELD = NAMELESS_FILE.replace(b'name="file"', b'name="upload"')


@pytest.mark.parametrize(
    ("body", "content_type"),
    [
        # What a browser sends when nobody chose a file.
        (NAMELESS_FILE, "multipart/form-data; boundary=limit"),
        (NAMELESS_FILE_WITH_CONTENT, "multipart/form-data; boundary=limit"),
        (TEXT_FIELD, "multipart/form-data; boundary=limit"),
        (OTHER_FIELD, "multipart/form-data; boundary=limit"),
        (SMALL_FILE, "text/csv"),
        (b"", "application/octet-stream"),
    ],
)
def test_upload_without_a_file_says_what_to_send(
    client: TestClient, body: bytes, content_type: str
) -> None:
    response = client.post(ANALYSES, content=body, headers={"Content-Type": content_type})

    assert response.status_code == 422
    assert response.json() == {
        "code": "invalid_request",
        "message": "Send a CSV or JSON file, with its name, in a form field named 'file'.",
    }


def test_broken_form_uses_the_shared_error_format(client: TestClient) -> None:
    response = client.post(
        ANALYSES, content=SMALL_FILE, headers={"Content-Type": "multipart/form-data"}
    )

    assert response.status_code == 400
    assert response.json().keys() == {"code", "message"}
    assert response.json()["code"] == "bad_request"


@pytest.mark.parametrize(
    ("sent_name", "kept_name"),
    [
        ("../../etc/production.csv", "production.csv"),
        ("/production.csv", "production.csv"),
        ("C:\\Users\\Ana\\production.csv", "production.csv"),
        (" producción 1.csv ", "producción 1.csv"),
        # The invisible character makes some programs show this name as `productionvsc.csv`.
        ("production\u202ecsv.csv", "productioncsv.csv"),
        # The end is kept, because it says what type of file it is.
        ("x" * 300 + ".csv", "x" * 251 + ".csv"),
    ],
)
def test_file_name_is_only_a_label(client: TestClient, sent_name: str, kept_name: str) -> None:
    response = client.post(ANALYSES, files={"file": (sent_name, SMALL_FILE)})

    assert response.status_code == 201
    created = response.json()
    assert created["snapshot"]["metadata"]["source_file"] == kept_name
    saved = client.get(f"{API}/metadata/{created['analysis_id']}").json()
    assert saved["source_file"] == kept_name


def test_folder_without_a_file_name_counts_as_no_file(client: TestClient) -> None:
    response = client.post(ANALYSES, files={"file": ("folder.csv/", SMALL_FILE)})

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_request"


# The limit written out here, so that changing it in the code by accident fails a test.
TEN_MEGABYTES = 10 * 1024 * 1024
TOO_LARGE = {"code": "content_too_large", "message": "The file is larger than 10 MB."}


def json_file_of(size: int) -> bytes:
    return b"[]".ljust(size)


def test_file_of_exactly_ten_megabytes_is_accepted(client: TestClient) -> None:
    response = client.post(ANALYSES, files={"file": ("a.json", json_file_of(TEN_MEGABYTES))})

    assert response.status_code == 201


def test_file_one_byte_over_the_limit_is_refused(client: TestClient) -> None:
    response = client.post(ANALYSES, files={"file": ("a.json", json_file_of(TEN_MEGABYTES + 1))})

    assert response.status_code == 413
    assert response.json() == TOO_LARGE


@pytest.mark.parametrize(
    ("headers", "most_megabytes_read"),
    [
        # The size is known from the start, so nothing has to be read.
        ({"Content-Length": str(50 * 1024 * 1024)}, 0),
        # Sent in pieces without a size. The API stops soon after the limit.
        ({}, 11),
    ],
)
def test_large_upload_is_refused_without_reading_all_of_it(
    headers: dict[str, str], most_megabytes_read: int
) -> None:
    app = create_app(Settings(allowed_origins=["https://page.example"]))
    megabytes_read = 0

    async def body() -> AsyncIterator[bytes]:
        nonlocal megabytes_read
        yield b'--limit\r\nContent-Disposition: form-data; name="file"; filename="a.csv"\r\n\r\n'
        for _ in range(50):
            megabytes_read += 1
            yield b"x" * 1024 * 1024

    async def upload() -> Response:
        # `TestClient` collects the whole body before sending it. This client sends it in pieces.
        async with AsyncClient(transport=ASGITransport(app), base_url="http://test") as client:
            return await client.post(
                ANALYSES,
                content=body(),
                headers={
                    "Content-Type": "multipart/form-data; boundary=limit",
                    "Origin": "https://page.example",
                    **headers,
                },
            )

    response = asyncio.run(upload())

    assert response.status_code == 413
    assert response.json() == TOO_LARGE
    # Without this header, the page couldn't show the reason.
    assert response.headers["access-control-allow-origin"] == "https://page.example"
    assert megabytes_read <= most_megabytes_read


def test_page_may_upload_and_read_the_new_address() -> None:
    client = TestClient(create_app(Settings(allowed_origins=["https://page.example"])))
    page = {"Origin": "https://page.example"}

    # Browsers ask first when the page does something unusual, such as showing upload progress.
    question = client.options(ANALYSES, headers={**page, "Access-Control-Request-Method": "POST"})
    created = client.post(ANALYSES, files={"file": ("a.csv", SMALL_FILE)}, headers=page)

    assert question.status_code == 200
    assert "POST" in question.headers["access-control-allow-methods"]
    assert created.headers["access-control-allow-origin"] == "https://page.example"
    # Browsers hide this header from the page unless the API names it.
    assert created.headers["access-control-expose-headers"] == "Location"


class BrokenStore:
    """Fails on every use, like a database that can't be reached."""

    def save(self, analysis_id: UUID, snapshot: PlantSnapshot, created_at: datetime) -> None:
        raise StorageUnavailableError

    def find(self, analysis_id: UUID) -> PlantSnapshot | None:
        raise StorageUnavailableError

    def list_all(self) -> dict[UUID, BatchMetadata]:
        raise StorageUnavailableError

    def delete_created_before(self, moment: datetime) -> None:
        raise StorageUnavailableError


@pytest.mark.parametrize(
    "address", ["analyses/sample", "metadata/sample", "audit/invalid-rows/sample"]
)
def test_sample_never_needs_storage(address: str) -> None:
    client = TestClient(create_app(Settings(allowed_origins=[]), BrokenStore()))

    assert client.get(f"{API}/{address}").status_code == 200


STORAGE_UNAVAILABLE = {
    "code": "storage_unavailable",
    "message": "Analyses can't be saved or looked up right now. Try again later. "
    "The sample Analysis still works.",
}


def test_upload_says_when_storage_is_unavailable() -> None:
    client = TestClient(create_app(Settings(allowed_origins=[]), BrokenStore()))

    response = client.post(ANALYSES, files={"file": ("a.csv", SMALL_FILE)})

    assert response.status_code == 503
    assert response.json() == STORAGE_UNAVAILABLE
    assert response.headers["retry-after"] == "60"
    assert "location" not in response.headers


def test_lookup_says_when_storage_is_unavailable() -> None:
    client = TestClient(create_app(Settings(allowed_origins=[]), BrokenStore()))

    response = client.get(f"{API}/metadata/3f1c0a9be27d4856a1d29c40e85b7f63")

    assert response.status_code == 503
    assert response.json() == STORAGE_UNAVAILABLE
    assert response.headers["retry-after"] == "60"


@pytest.mark.parametrize(
    "malformed_id",
    [
        "other",
        "SAMPLE",
        "123",
        "3f1c0a9b-e27d-4856-a1d2-9c40e85b7f6",
        "3f1c0a9b-e27d-4856-a1d2-9c40e85b7f6g",
    ],
)
def test_malformed_id_is_refused_without_asking_the_database(malformed_id: str) -> None:
    # This store answers 503 when it is asked for anything.
    client = TestClient(create_app(Settings(allowed_origins=[]), BrokenStore()))

    response = client.get(f"{API}/metadata/{malformed_id}")

    assert response.status_code == 422
    assert response.json() == {
        "code": "invalid_request",
        "message": "analysis_id: Must be a UUID or 'sample'",
    }


@pytest.mark.parametrize(
    "saved_id",
    [
        "3f1c0a9b-e27d-4856-a1d2-9c40e85b7f63",
        # IDs were once 32 random digits, so the digit that stands for the version can be anything.
        "0b5e8d21-94c7-e3fa-06d8-51a2b7c9e4f0",
    ],
)
def test_id_can_be_written_in_any_common_way(saved_id: str) -> None:
    store = InMemorySnapshotStore()
    moment = datetime(2026, 1, 1, tzinfo=UTC)
    store.save(UUID(saved_id), PlantSnapshot(BatchMetadata("a.csv", moment)), created_at=moment)
    client = TestClient(create_app(Settings(allowed_origins=[]), store))
    without_dashes = saved_id.replace("-", "")

    for written in (saved_id, saved_id.upper(), without_dashes, without_dashes.upper()):
        response = client.get(f"{API}/metadata/{written}")
        assert response.status_code == 200, written
        assert response.json()["source_file"] == "a.csv"


def test_list_says_when_storage_is_unavailable() -> None:
    client = TestClient(create_app(Settings(allowed_origins=[]), BrokenStore()))

    response = client.get(ANALYSES)

    assert response.status_code == 503
    assert response.json()["code"] == "storage_unavailable"


class SlowStore(InMemorySnapshotStore):
    """Holds uploads until the test lets them continue, and counts how many it is holding."""

    def __init__(self) -> None:
        super().__init__()
        self.reached = Event()
        self.may_continue = Event()
        self.waiting = 0
        self.most_waiting = 0

    def save(self, analysis_id: UUID, snapshot: PlantSnapshot, created_at: datetime) -> None:
        self.waiting += 1
        self.most_waiting = max(self.most_waiting, self.waiting)
        self.reached.set()
        assert self.may_continue.wait(timeout=5)
        super().save(analysis_id, snapshot, created_at)
        self.waiting -= 1


def test_uploads_are_analyzed_one_at_a_time_without_holding_up_other_requests() -> None:
    store = SlowStore()
    # `with` makes all requests share one event loop, as they do on a real server.
    client = TestClient(create_app(Settings(allowed_origins=[]), store))
    # More uploads than the 40 worker threads that FastAPI has for all requests together.
    with client, ThreadPoolExecutor(max_workers=50) as threads:
        uploads = [
            threads.submit(client.post, ANALYSES, files={"file": ("a.csv", SMALL_FILE)})
            for _ in range(50)
        ]
        assert store.reached.wait(timeout=5)

        health = client.get("/health")
        # Unlike `/health`, this one needs a worker thread.
        sample = client.get(f"{API}/metadata/sample")
        uploads_were_waiting = not any(upload.done() for upload in uploads)
        store.may_continue.set()

        assert (health.status_code, sample.status_code) == (200, 200)
        assert uploads_were_waiting
        assert [upload.result().status_code for upload in uploads] == [201] * 50
    assert store.most_waiting == 1


class SlowLookups(InMemorySnapshotStore):
    """Holds every lookup until the test lets it continue, like a database that is waking up."""

    def __init__(self) -> None:
        super().__init__()
        self.reached = Event()
        self.may_continue = Event()

    def find(self, analysis_id: UUID) -> PlantSnapshot | None:
        self.reached.set()
        assert self.may_continue.wait(timeout=10)
        return super().find(analysis_id)


def test_waiting_lookups_do_not_hold_up_the_sample_or_the_documentation() -> None:
    store = SlowLookups()
    client = TestClient(create_app(Settings(allowed_origins=[]), store))
    # More lookups than the 40 worker threads that FastAPI has for all requests together.
    with client, ThreadPoolExecutor(max_workers=60) as threads:
        lookups = [threads.submit(client.get, f"{API}/metadata/{uuid4()}") for _ in range(50)]
        assert store.reached.wait(timeout=5)
        others = [
            threads.submit(client.get, address)
            for address in ("/health", "/docs", f"{API}/metadata/sample")
        ]
        try:
            assert [other.result(timeout=5).status_code for other in others] == [200] * 3
            assert not any(lookup.done() for lookup in lookups)
        finally:
            store.may_continue.set()
        assert [lookup.result().status_code for lookup in lookups] == [404] * 50


@pytest.mark.parametrize(
    ("limits", "code", "message"),
    [
        (
            {"max_field_errors": 2},
            "too_many_errors",
            "The file has more than 2 errors, so it was not analyzed. "
            "Check that its columns and values have the right format.",
        ),
        (
            {"max_pairs": 2},
            "too_many_pairs",
            "The file has more than 2 different pairs of Machine and Product, so it was not "
            "analyzed. Check that the Machine ID and Product ID columns hold the right values.",
        ),
    ],
)
def test_file_over_a_limit_is_refused_and_not_saved(
    limits: dict[str, Any], code: str, message: str
) -> None:
    client = TestClient(create_app(Settings(allowed_origins=[], **limits), BrokenStore()))
    rows = [
        "2026-01-01 08:00:00,Press 1,PRD-001,10.0,Completed,0,40",
        "2026-01-01 08:01:00,Press 2,PRD-001,10.0,Completed,0,40",
        "2026-01-01 08:02:00,Press 2,PRD-002,10.0,Completed,0,40",
        "2026-01-01 08:03:00,Press 2,PRD-001,,Completed,,",
    ]

    response = client.post(ANALYSES, files={"file": ("a.csv", "\n".join([HEADER, *rows]).encode())})

    assert response.status_code == 422
    assert response.json() == {"code": code, "message": message}


def test_default_limits_of_an_upload() -> None:
    # Written out here, so that changing one by accident fails a test.
    assert Settings().max_field_errors == 20_000
    assert Settings().max_pairs == 10_000
