"""Pytest conformance runner for OpenAPI snapshot, seam checks, and contract vectors."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Iterator

import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
VECTORS_PATH = REPO_ROOT / "contracts" / "contract_vectors.json"
OPENAPI_SNAPSHOT_PATH = REPO_ROOT / "contracts" / "openapi.snapshot.json"
DOCS_API_CONTRACT_PATH = REPO_ROOT / "docs" / "api-contract.md"

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import check_contracts  # noqa: E402
from app.domain.models import CheckinStatus  # noqa: E402
from app.main import app  # noqa: E402
from app.repositories.in_memory_repo import InMemoryRepository  # noqa: E402
from app.repositories.sqlite_repo import SQLiteRepository  # noqa: E402
from app.services.checkin import CheckinService  # noqa: E402

_ROLE_TOKENS: dict[str, str | None] = {
    "public": None,
    "volunteer": "demo-volunteer-token",
    "coordinator": "demo-coordinator-token",
    "organizer": "demo-organizer-token",
    "admin": "demo-admin-token",
}

_VECTORS: dict[str, Any] = json.loads(VECTORS_PATH.read_text(encoding="utf-8"))


def _auth_headers(role: str) -> dict[str, str]:
    token = _ROLE_TOKENS[role]
    if token is None:
        return {}
    return {"Authorization": f"Bearer {token}"}


def _send_vector_request(client: TestClient, vector: dict[str, Any]) -> Any:
    kwargs: dict[str, Any] = {"headers": _auth_headers(vector["role"])}
    if "params" in vector:
        kwargs["params"] = vector["params"]
    if "json" in vector:
        kwargs["json"] = vector["json"]
    if "file" in vector:
        file_spec = vector["file"]
        kwargs["files"] = {
            file_spec["field"]: (
                file_spec["filename"],
                file_spec["content"].encode("utf-8"),
                file_spec["content_type"],
            )
        }
    return client.request(vector["method"], vector["path"], **kwargs)


@pytest.fixture(scope="module")
def contract_client() -> Iterator[TestClient]:
    client = TestClient(app)
    reset_res = client.post("/api/v1/dev/reset")
    assert reset_res.status_code == 200
    yield client
    client.post("/api/v1/dev/reset")


# ---------------------------------------------------------------------------
# 5 Static / Seam Gates (reusing scripts/check_contracts.py directly)
# ---------------------------------------------------------------------------


def test_gate_openapi_snapshot() -> None:
    assert check_contracts.check_openapi_snapshot() == []


def test_gate_frontend_backend_seam() -> None:
    assert check_contracts.check_frontend_backend_seam() == []


def test_gate_docs_api_routes() -> None:
    assert check_contracts.check_docs_api_routes() == []


def test_gate_backend_ast_boundaries() -> None:
    assert check_contracts.check_backend_ast_boundaries() == []


def test_gate_protocol_signatures() -> None:
    assert check_contracts.check_protocol_signatures() == []


# ---------------------------------------------------------------------------
# 6 Executable Vector Sections (contracts/contract_vectors.json)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "vector",
    _VECTORS["http_rbac_matrix"],
    ids=[v["id"] for v in _VECTORS["http_rbac_matrix"]],
)
def test_http_rbac_matrix_vector(
    contract_client: TestClient,
    vector: dict[str, Any],
) -> None:
    res = _send_vector_request(contract_client, vector)
    assert res.status_code == vector["expected_status"], res.text
    if "expected_error_code" in vector:
        assert res.json()["error"]["code"] == vector["expected_error_code"]
    if vector["path"] == "/api/v1/shifts/auto-assign" and res.status_code == 200:
        contract_client.post("/api/v1/dev/reset")


@pytest.mark.parametrize(
    "vector",
    _VECTORS["http_pii_invariants"],
    ids=[v["id"] for v in _VECTORS["http_pii_invariants"]],
)
def test_http_pii_invariant_vector(
    contract_client: TestClient,
    vector: dict[str, Any],
) -> None:
    res = _send_vector_request(contract_client, vector)
    assert res.status_code == vector["expected_status"], res.text
    raw_text = res.text
    body = res.json()

    if "expected_total" in vector:
        assert body["total"] == vector["expected_total"]
    if "min_items" in vector:
        assert len(body["items"]) >= vector["min_items"]
    for forbidden in vector.get("forbidden_substrings", []):
        assert forbidden not in raw_text, f"Found forbidden substring {forbidden!r}"
    if "required_pii_keys" in vector:
        assert body["items"]
        for item in body["items"]:
            assert "pii" in item and isinstance(item["pii"], dict)
            for key in vector["required_pii_keys"]:
                assert key in item["pii"]


@pytest.mark.parametrize(
    "vector",
    _VECTORS["http_error_envelopes"],
    ids=[v["id"] for v in _VECTORS["http_error_envelopes"]],
)
def test_http_error_envelope_vector(
    contract_client: TestClient,
    vector: dict[str, Any],
) -> None:
    res = _send_vector_request(contract_client, vector)
    assert res.status_code == vector["expected_status"], res.text
    payload = res.json()
    assert set(payload.keys()) == {"error"}
    err = payload["error"]
    assert set(err.keys()) >= {"code", "message", "details"}
    assert err["code"] == vector["expected_error_code"]
    assert isinstance(err["message"], str) and err["message"].strip()
    assert isinstance(err["details"], dict)


@pytest.mark.parametrize(
    "vector",
    _VECTORS["http_response_shapes"],
    ids=[v["id"] for v in _VECTORS["http_response_shapes"]],
)
def test_http_response_shape_vector(
    contract_client: TestClient,
    vector: dict[str, Any],
) -> None:
    res = _send_vector_request(contract_client, vector)
    assert res.status_code == 200, res.text
    body = res.json()
    assert isinstance(body, dict)
    for key in vector["required_keys"]:
        assert key in body, f"Missing required key {key!r} in {list(body.keys())}"


@pytest.mark.parametrize(
    "vector",
    _VECTORS["module_checkin_hours"],
    ids=[v["id"] for v in _VECTORS["module_checkin_hours"]],
)
def test_module_checkin_hours_vector(vector: dict[str, Any]) -> None:
    svc = CheckinService(InMemoryRepository())
    result = svc.calculate_hours(
        vector["duration_hours"],
        CheckinStatus(vector["status"]),
        vector["late_minutes"],
    )
    assert list(result) == vector["expected"]


@pytest.mark.parametrize(
    "vector",
    _VECTORS["module_repo_parity"],
    ids=[v["id"] for v in _VECTORS["module_repo_parity"]],
)
def test_module_repo_parity_vector(vector: dict[str, Any]) -> None:
    mem_repo = InMemoryRepository()
    mem_ids = [
        v.id
        for v in mem_repo.list_volunteers(
            search=vector["search"],
            include_pii_in_search=vector["include_pii_in_search"],
        )
    ]
    with SQLiteRepository(":memory:", seed_fixtures_if_empty=True) as sqlite_repo:
        sqlite_ids = [
            v.id
            for v in sqlite_repo.list_volunteers(
                search=vector["search"],
                include_pii_in_search=vector["include_pii_in_search"],
            )
        ]

    assert mem_ids == vector["expected_ids"]
    assert sqlite_ids == vector["expected_ids"]
    assert mem_ids == sqlite_ids


# ---------------------------------------------------------------------------
# Negative Drift-Detection Tests (isolated in tmp_path; zero repo mutation)
# ---------------------------------------------------------------------------


def test_negative_openapi_drift_detected(tmp_path: Path) -> None:
    snapshot_data = json.loads(OPENAPI_SNAPSHOT_PATH.read_text(encoding="utf-8"))
    deleted_path = "/api/v1/public/schedule"
    assert deleted_path in snapshot_data["paths"]
    del snapshot_data["paths"][deleted_path]

    tmp_snapshot = tmp_path / "openapi.snapshot.json"
    tmp_snapshot.write_text(
        json.dumps(snapshot_data, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    issues = check_contracts.check_openapi_snapshot(tmp_snapshot)
    assert issues
    assert any(deleted_path in msg for msg in issues)


def test_negative_frontend_seam_drift_detected(tmp_path: Path) -> None:
    tmp_endpoints = tmp_path / "endpoints.ts"
    tmp_endpoints.write_text(
        'import { apiRequest } from "./client";\n'
        "export function callGhost() {\n"
        '  return apiRequest<unknown>("/does-not-exist");\n'
        "}\n",
        encoding="utf-8",
    )

    issues = check_contracts.check_frontend_backend_seam(tmp_endpoints)
    assert issues
    assert any("/api/v1/does-not-exist" in msg for msg in issues)


def test_negative_docs_route_drift_detected(tmp_path: Path) -> None:
    tmp_docs = tmp_path / "api-contract.md"
    original = DOCS_API_CONTRACT_PATH.read_text(encoding="utf-8")
    tmp_docs.write_text(
        original + "\n- `GET /api/v1/ghost-route` (`200`): synthetic drift test.\n",
        encoding="utf-8",
    )

    issues = check_contracts.check_docs_api_routes(tmp_docs)
    assert issues
    assert any("/api/v1/ghost-route" in msg for msg in issues)
