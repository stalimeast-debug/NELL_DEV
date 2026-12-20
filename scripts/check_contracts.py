#!/usr/bin/env python3
"""Machine-readable contract & seam verifier for NELL_DEV.

Runs 5 fast static/seam gates against an isolated in-memory SQLite instance
(never touches backend/data/event.db):
  1. OpenAPI snapshot parity (`contracts/openapi.snapshot.json`)
  2. Frontend -> Backend seam (`frontend/src/shared/api/endpoints.ts` vs OpenAPI)
  3. Docs <-> OpenAPI route parity (`docs/api-contract.md` vs OpenAPI)
  4. Backend AST & DomainError hierarchy boundaries
  5. Protocol-to-implementation signature conformance

Usage (from repo root):
  backend/.venv/bin/python scripts/check_contracts.py
  backend/.venv/bin/python scripts/check_contracts.py --update-snapshot
"""

from __future__ import annotations

import argparse
import ast
import importlib
import importlib.util
import inspect
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Callable, Optional, Sequence

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
APP_DIR = BACKEND_DIR / "app"
OPENAPI_SNAPSHOT_PATH = REPO_ROOT / "contracts" / "openapi.snapshot.json"
FE_ENDPOINTS_PATH = REPO_ROOT / "frontend" / "src" / "shared" / "api" / "endpoints.ts"
DOCS_API_CONTRACT_PATH = REPO_ROOT / "docs" / "api-contract.md"

HTTP_METHODS: tuple[str, ...] = ("GET", "POST", "PUT", "PATCH", "DELETE")
_WEB_IMPORT_ALLOWLIST: dict[str, set[str]] = {
    "v3_events/middleware.py": {"starlette.types"},
}

# Guarantee zero access to backend/data/event.db and deterministic demo mode before app imports.
os.environ.setdefault("VOLUNTEER_DB_PATH", ":memory:")
os.environ.setdefault("APP_MODE", "demo")
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.domain.errors import DomainError  # noqa: E402
from app.main import app  # noqa: E402
from app.repositories.in_memory_repo import InMemoryRepository  # noqa: E402
from app.repositories.port import StoragePort  # noqa: E402
from app.repositories.sqlite_repo import SQLiteRepository  # noqa: E402
from app.services.checkin import CheckinService  # noqa: E402
from app.services.import_service import ImportService  # noqa: E402
from app.services.parser.csv_parser import CsvParser  # noqa: E402
from app.services.ports import (  # noqa: E402
    CheckinServicePort,
    CsvParserPort,
    ImportServicePort,
    ScheduleViewServicePort,
    SchedulerServicePort,
    SecurityServicePort,
)
from app.services.schedule_view import ScheduleViewService  # noqa: E402
from app.services.scheduler import SchedulerService  # noqa: E402
from app.services.security import SecurityService  # noqa: E402

_DOC_ROUTE_RE = re.compile(
    r"\b(GET|POST|PUT|PATCH|DELETE)\s+(/api/v1/[A-Za-z0-9_{}/.:-]+)"
)
_FE_CALL_RE = re.compile(r"\b(apiRequest(?:Blob)?)\b")
_METHOD_OPT_RE = re.compile(
    r"""\bmethod\s*:\s*['"](GET|POST|PUT|PATCH|DELETE)['"]""",
    re.IGNORECASE,
)


def _normalize_route_path(raw_path: str) -> str:
    path = raw_path.strip().split("?", 1)[0]
    path = path.rstrip(".,;:)`")
    path = re.sub(r"\{[^}]+\}", "{}", path)
    path = re.sub(r":[A-Za-z_][A-Za-z0-9_]*", "{}", path)
    return path


def get_live_openapi() -> dict[str, Any]:
    """Return canonical sorted-key JSON representation of live app.openapi()."""
    return json.loads(json.dumps(app.openapi(), sort_keys=True))


def get_live_operations(
    openapi_schema: Optional[dict[str, Any]] = None,
) -> set[tuple[str, str]]:
    """Extract normalized (METHOD, /api/v1/...) operations from an OpenAPI schema."""
    schema = openapi_schema if openapi_schema is not None else get_live_openapi()
    ops: set[tuple[str, str]] = set()
    for path, path_item in schema.get("paths", {}).items():
        if not isinstance(path_item, dict):
            continue
        norm_path = _normalize_route_path(str(path))
        for method in path_item.keys():
            upper = str(method).upper()
            if upper in HTTP_METHODS:
                ops.add((upper, norm_path))
    return ops


def _extract_raw_operations(schema: dict[str, Any]) -> set[tuple[str, str]]:
    ops: set[tuple[str, str]] = set()
    for path, path_item in schema.get("paths", {}).items():
        if not isinstance(path_item, dict):
            continue
        for method in path_item.keys():
            upper = str(method).upper()
            if upper in HTTP_METHODS:
                ops.add((upper, str(path)))
    return ops


def write_openapi_snapshot(path: Path = OPENAPI_SNAPSHOT_PATH) -> Path:
    """Write canonical OpenAPI JSON snapshot with sorted keys and trailing newline."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(get_live_openapi(), indent=2, sort_keys=True) + "\n"
    path.write_text(payload, encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# Gate 1: OpenAPI Snapshot Parity
# ---------------------------------------------------------------------------


def check_openapi_snapshot(path: Path = OPENAPI_SNAPSHOT_PATH) -> list[str]:
    if not path.exists():
        return [
            f"OpenAPI snapshot not found at {path}. "
            "Run: backend/.venv/bin/python scripts/check_contracts.py --update-snapshot"
        ]

    try:
        expected = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return [f"OpenAPI snapshot at {path} is not valid JSON: {exc}"]

    live = get_live_openapi()
    if live == expected:
        return []

    issues: list[str] = []
    live_ops = _extract_raw_operations(live)
    expected_ops = _extract_raw_operations(expected)

    for method, route in sorted(live_ops - expected_ops):
        issues.append(f"Added operation not in snapshot: {method} {route}")
    for method, route in sorted(expected_ops - live_ops):
        issues.append(f"Removed operation still in snapshot: {method} {route}")

    live_paths = live.get("paths", {})
    expected_paths = expected.get("paths", {})
    for route in sorted(set(live_paths) & set(expected_paths)):
        if live_paths[route] != expected_paths[route]:
            issues.append(f"Drifted OpenAPI path definition: {route}")

    live_schemas = live.get("components", {}).get("schemas", {})
    expected_schemas = expected.get("components", {}).get("schemas", {})
    for name in sorted(set(live_schemas) - set(expected_schemas)):
        issues.append(f"Added component schema not in snapshot: {name}")
    for name in sorted(set(expected_schemas) - set(live_schemas)):
        issues.append(f"Removed component schema still in snapshot: {name}")
    for name in sorted(set(live_schemas) & set(expected_schemas)):
        if live_schemas[name] != expected_schemas[name]:
            issues.append(f"Drifted component schema: {name}")

    for key in sorted((set(live) | set(expected)) - {"paths", "components"}):
        if live.get(key) != expected.get(key):
            issues.append(f"Drifted top-level OpenAPI key: {key}")

    if not issues:
        issues.append("Live OpenAPI schema differs from snapshot (components/top-level drift).")
    return issues


# ---------------------------------------------------------------------------
# Gate 2: Frontend -> Backend Seam
# ---------------------------------------------------------------------------


def _skip_ws(src: str, idx: int) -> int:
    n = len(src)
    while idx < n and src[idx].isspace():
        idx += 1
    return idx


def _skip_balanced(src: str, idx: int, open_ch: str, close_ch: str) -> Optional[int]:
    """Given src[idx] == open_ch, return index right after matching close_ch."""
    n = len(src)
    if idx >= n or src[idx] != open_ch:
        return None
    depth = 0
    quote: Optional[str] = None
    i = idx
    while i < n:
        ch = src[i]
        if quote is not None:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == quote:
                quote = None
            elif quote == "`" and ch == "$" and i + 1 < n and src[i + 1] == "{":
                end_expr = _skip_balanced(src, i + 1, "{", "}")
                if end_expr is None:
                    return None
                i = end_expr
                continue
            i += 1
            continue

        if ch in ("'", '"', "`"):
            quote = ch
        elif ch == open_ch:
            depth += 1
        elif ch == close_ch:
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return None


def _parse_first_ts_string_literal(arg_text: str) -> Optional[tuple[str, str]]:
    """Parse leading JS/TS string or template literal, returning (normalized_path, rest)."""
    idx = _skip_ws(arg_text, 0)
    if idx >= len(arg_text):
        return None
    quote = arg_text[idx]
    if quote not in ("'", '"', "`"):
        return None

    out: list[str] = []
    i = idx + 1
    n = len(arg_text)
    while i < n:
        ch = arg_text[i]
        if ch == "\\" and i + 1 < n:
            out.append(arg_text[i + 1])
            i += 2
            continue
        if quote == "`" and ch == "$" and i + 1 < n and arg_text[i + 1] == "{":
            end_expr = _skip_balanced(arg_text, i + 1, "{", "}")
            if end_expr is None:
                return None
            out.append("{}")
            i = end_expr
            continue
        if ch == quote:
            return "".join(out), arg_text[i + 1 :]
        out.append(ch)
        i += 1
    return None


def parse_frontend_endpoint_calls(endpoints_path: Path = FE_ENDPOINTS_PATH) -> list[tuple[str, str]]:
    """Extract all (METHOD, /api/v1/...) calls from endpoints.ts."""
    src = endpoints_path.read_text(encoding="utf-8")
    calls: list[tuple[str, str]] = []

    for match in _FE_CALL_RE.finditer(src):
        fn_name = match.group(1)
        # Skip import statements like `import { apiRequest, apiRequestBlob } from "./client";`
        line_start = src.rfind("\n", 0, match.start()) + 1
        line_prefix = src[line_start : match.start()].lstrip()
        if line_prefix.startswith("import ") or line_prefix.startswith("export function "):
            continue

        cursor = _skip_ws(src, match.end())
        if cursor < len(src) and src[cursor] == "<":
            after_generic = _skip_balanced(src, cursor, "<", ">")
            if after_generic is None:
                continue
            cursor = _skip_ws(src, after_generic)

        if cursor >= len(src) or src[cursor] != "(":
            continue

        after_call = _skip_balanced(src, cursor, "(", ")")
        if after_call is None:
            continue

        args_body = src[cursor + 1 : after_call - 1]
        parsed = _parse_first_ts_string_literal(args_body)
        if parsed is None:
            continue
        raw_path, rest = parsed

        if raw_path.startswith("/api/v1/"):
            full_path = raw_path
        elif raw_path.startswith("/"):
            full_path = f"/api/v1{raw_path}"
        else:
            full_path = f"/api/v1/{raw_path}"
        norm_path = _normalize_route_path(full_path)

        if fn_name == "apiRequestBlob":
            method = "GET"
        else:
            method_match = _METHOD_OPT_RE.search(rest)
            method = method_match.group(1).upper() if method_match else "GET"

        calls.append((method, norm_path))

    return calls


def check_frontend_backend_seam(endpoints_path: Path = FE_ENDPOINTS_PATH) -> list[str]:
    if not endpoints_path.exists():
        return [f"Frontend endpoints file not found at {endpoints_path}."]

    calls = parse_frontend_endpoint_calls(endpoints_path)
    if not calls:
        return [
            f"Parsed 0 apiRequest/apiRequestBlob calls from {endpoints_path}; "
            "refusing silent pass."
        ]

    live_ops = get_live_operations()
    issues: list[str] = []
    seen_missing: set[tuple[str, str]] = set()
    for method, norm_path in calls:
        if (method, norm_path) not in live_ops and (method, norm_path) not in seen_missing:
            seen_missing.add((method, norm_path))
            issues.append(
                f"Frontend calls endpoint missing from live OpenAPI: {method} {norm_path}"
            )
    return issues


# ---------------------------------------------------------------------------
# Gate 3: Docs <-> OpenAPI Route Parity
# ---------------------------------------------------------------------------


def parse_docs_api_routes(docs_path: Path = DOCS_API_CONTRACT_PATH) -> set[tuple[str, str]]:
    text = docs_path.read_text(encoding="utf-8")
    routes: set[tuple[str, str]] = set()
    for match in _DOC_ROUTE_RE.finditer(text):
        method = match.group(1).upper()
        norm_path = _normalize_route_path(match.group(2))
        routes.add((method, norm_path))
    return routes


def check_docs_api_routes(docs_path: Path = DOCS_API_CONTRACT_PATH) -> list[str]:
    if not docs_path.exists():
        return [f"API contract docs not found at {docs_path}."]

    doc_ops = parse_docs_api_routes(docs_path)
    live_ops = get_live_operations()
    issues: list[str] = []

    for method, norm_path in sorted(doc_ops - live_ops):
        issues.append(
            f"Documented route missing from live OpenAPI: {method} {norm_path}"
        )
    for method, norm_path in sorted(live_ops - doc_ops):
        issues.append(
            f"Live OpenAPI route undocumented in {docs_path.name}: {method} {norm_path}"
        )
    return issues


# ---------------------------------------------------------------------------
# Gate 4: Backend AST & DomainError Boundaries
# ---------------------------------------------------------------------------


def _iter_imports(py_file: Path) -> list[str]:
    tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                found.append(node.module)
    return found


def check_backend_ast_boundaries(app_dir: Path = APP_DIR) -> list[str]:
    if not app_dir.exists():
        return [f"Backend app directory not found at {app_dir}."]

    issues: list[str] = []
    py_files = sorted(app_dir.rglob("*.py"))
    if not py_files:
        return [f"No Python files found under {app_dir}."]

    for py_file in py_files:
        rel = py_file.relative_to(app_dir).as_posix()
        parts = rel.split("/")
        top = parts[0] if len(parts) > 1 else ""
        imports = _iter_imports(py_file)

        if top == "domain":
            for mod in imports:
                root = mod.split(".", 1)[0]
                if root in {"fastapi", "starlette", "pydantic", "sqlite3"}:
                    issues.append(f"{rel}: domain layer imports forbidden module '{mod}'")
                elif mod.startswith("app.") and not mod.startswith("app.domain"):
                    issues.append(f"{rel}: domain layer imports non-domain module '{mod}'")

        elif top == "routers":
            for mod in imports:
                root = mod.split(".", 1)[0]
                if mod == "app.repositories" or mod.startswith("app.repositories."):
                    issues.append(f"{rel}: router imports repository module '{mod}'")
                elif root == "sqlite3":
                    issues.append(f"{rel}: router imports forbidden module '{mod}'")

        elif top in {"services", "repositories"} or top.startswith(("m2_", "v3_")):
            allowed = _WEB_IMPORT_ALLOWLIST.get(rel, set())
            for mod in imports:
                root = mod.split(".", 1)[0]
                if root in {"fastapi", "starlette"} and mod not in allowed:
                    issues.append(
                        f"{rel}: non-HTTP layer imports web framework module '{mod}'"
                    )

    # Verify every custom exception class in backend/app/*/errors.py (excluding domain) subclasses DomainError.
    for errors_file in sorted(app_dir.glob("*/errors.py")):
        pkg_name = errors_file.parent.name
        if pkg_name == "domain":
            continue
        mod_name = f"app.{pkg_name}.errors"
        if app_dir.resolve() == APP_DIR.resolve():
            module = importlib.import_module(mod_name)
        else:
            spec = importlib.util.spec_from_file_location(mod_name, errors_file)
            if spec is None or spec.loader is None:
                issues.append(f"Could not load error module {errors_file}")
                continue
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)

        for cls_name, cls in inspect.getmembers(module, inspect.isclass):
            if cls.__module__ != module.__name__:
                continue
            if issubclass(cls, BaseException) and not issubclass(cls, DomainError):
                issues.append(
                    f"{pkg_name}/errors.py: exception class '{cls_name}' "
                    "does not subclass app.domain.errors.DomainError"
                )

    return issues


# ---------------------------------------------------------------------------
# Gate 5: Protocol-to-Implementation Signature Conformance
# ---------------------------------------------------------------------------


_PROTOCOL_PAIRS: tuple[tuple[type[Any], type[Any]], ...] = (
    (StoragePort, InMemoryRepository),
    (StoragePort, SQLiteRepository),
    (CsvParserPort, CsvParser),
    (ImportServicePort, ImportService),
    (SchedulerServicePort, SchedulerService),
    (CheckinServicePort, CheckinService),
    (ScheduleViewServicePort, ScheduleViewService),
    (SecurityServicePort, SecurityService),
)


def check_protocol_signatures() -> list[str]:
    issues: list[str] = []
    for proto, impl in _PROTOCOL_PAIRS:
        for method_name, proto_member in proto.__dict__.items():
            if method_name.startswith("_") or not callable(proto_member):
                continue
            impl_member = getattr(impl, method_name, None)
            if impl_member is None or not callable(impl_member):
                issues.append(
                    f"{impl.__name__}.{method_name} missing (required by {proto.__name__})"
                )
                continue

            proto_sig = inspect.signature(proto_member)
            impl_sig = inspect.signature(impl_member)
            proto_params = [
                (p.name, p.kind, p.default)
                for p in list(proto_sig.parameters.values())[1:]
            ]
            impl_params = [
                (p.name, p.kind, p.default)
                for p in list(impl_sig.parameters.values())[1:]
            ]
            if proto_params != impl_params:
                issues.append(
                    f"Signature mismatch for {proto.__name__}.{method_name} vs "
                    f"{impl.__name__}.{method_name}: expected {proto_params}, got {impl_params}"
                )
    return issues


# ---------------------------------------------------------------------------
# CLI Entry Point
# ---------------------------------------------------------------------------


def run_all_checks() -> list[tuple[str, list[str]]]:
    gates: list[tuple[str, Callable[[], list[str]]]] = [
        ("openapi_snapshot", check_openapi_snapshot),
        ("frontend_backend_seam", check_frontend_backend_seam),
        ("docs_api_routes", check_docs_api_routes),
        ("backend_ast_boundaries", check_backend_ast_boundaries),
        ("protocol_signatures", check_protocol_signatures),
    ]
    return [(name, fn()) for name, fn in gates]


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run NELL_DEV machine-readable contract & seam checks."
    )
    parser.add_argument(
        "--update-snapshot",
        action="store_true",
        help="Regenerate contracts/openapi.snapshot.json from live FastAPI app.openapi().",
    )
    args = parser.parse_args(argv)

    if args.update_snapshot:
        written = write_openapi_snapshot()
        ops_count = len(get_live_operations())
        print(f"Updated {written} ({ops_count} operations).")
        return 0

    results = run_all_checks()
    passed = 0
    for name, issues in results:
        if not issues:
            passed += 1
            print(f"[PASS] {name}")
        else:
            print(f"[FAIL] {name} ({len(issues)} issue(s))")
            for issue in issues:
                print(f"  - {issue}")

    total = len(results)
    print(f"Summary: {passed}/{total} PASS")
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
