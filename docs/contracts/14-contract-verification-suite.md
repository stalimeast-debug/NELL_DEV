# Task 14: Machine-Readable Contract Verification Suite (OpenAPI Snapshot, Seam Checks, and Conformance Vectors)

> **Hard Guards (read before planning):**
> - **Responsibility boundary:** Strictly external verification tooling — you may create ONLY `contracts/openapi.snapshot.json`, `contracts/contract_vectors.json`, `scripts/check_contracts.py`, and `backend/tests/test_contracts_conformance.py`. Do NOT edit ANY file under `backend/app/**`, `frontend/**`, `docs/**`, `start.py`, `backend/requirements.txt`, `frontend/package.json`, or any existing file under `backend/tests/`.
> - **Zero new packages or external services:** Use Python 3.10+ stdlib (`argparse`, `ast`, `importlib`, `inspect`, `json`, `os`, `re`, `sys`, `pathlib`) plus already-installed `pytest`, `fastapi`, and `httpx`/`TestClient`. Do NOT install `mypy`, `pyright`, `schemathesis`, or `openapi-typescript`.
> - **Database & process safety:** `scripts/check_contracts.py` MUST set `VOLUNTEER_DB_PATH=":memory:"` and `APP_MODE="demo"` before importing `app.main` so it never reads or writes `backend/data/event.db`. Never kill user processes on ports `8000` or `5173`.
> - **Zero mutation of real files in negative tests:** Drift-detection tests must operate on `tmp_path` copies, never altering real `contracts/`, `docs/`, or `frontend/` files.

**Repository:** `NELL_DEV` (local monorepo, `origin` on GitHub)
**Baseline:** `main @ f91e8d3` (`113 passed, 1 warning` backend pytest; `85` live OpenAPI operations; `84` frontend `apiRequest`/`apiRequestBlob` calls)
**Status:** This contract specifies future work; it does not mean the work is implemented or tested.
**Owner / Branch:** QA / Architecture Owner | `feat/contract-verification`
**Parallel In-Flight Branch:** `feat/app-mode-seed` (Task 13 — zero file overlap)

Read first: `docs/api-contract.md`, `docs/backend-contracts.md`, `frontend/src/shared/api/endpoints.ts`, `backend/app/main.py`, `backend/app/repositories/port.py`, `backend/app/repositories/in_memory_repo.py`, `backend/app/repositories/sqlite_repo.py`, `backend/app/services/ports.py`, `backend/app/domain/errors.py`, `backend/tests/test_m02_architecture.py`, `backend/tests/conftest.py`.

---

## 1. Responsibility Boundary and Invariants

- **Owned paths (ALL new files to create — zero edits to existing files):**
  - **New files to create:**
    - `contracts/openapi.snapshot.json`
    - `contracts/contract_vectors.json`
    - `scripts/check_contracts.py`
    - `backend/tests/test_contracts_conformance.py`
- **Untouched / single-owner paths (decision gate required before any edit):**
  - ALL of `backend/app/**` (including `backend/app/domain/**`, `backend/app/routers/**`, `backend/app/repositories/**`, `backend/app/services/**`, `m2_*/**`, `v3_*/**`)
  - ALL of `frontend/**`
  - ALL of `docs/**` (keeping `docs/backend-contracts.md` and `docs/api-contract.md` untouched guarantees literal zero merge overlap with Task 13; document CLI usage in `scripts/check_contracts.py` docstring and PR description)
  - `start.py`, `backend/scripts/**`, `backend/requirements.txt`, `frontend/package.json`
  - ALL existing test files under `backend/tests/` (`test_m0_contract.py`, `test_m02_architecture.py`, `conftest.py`, and all M1/M2/V3 suites)
- **Code and repo invariants:**
  - `scripts/check_contracts.py` MUST be importable cleanly by `backend/tests/test_contracts_conformance.py` (no duplicated seam-parsing logic).
  - Running `backend/.venv/bin/python scripts/check_contracts.py` MUST NOT touch `backend/data/event.db` and MUST complete in `< 5.0 s`.
  - **No hand-typed metrics:** Every operation count, test count, and timing in the PR description must come verbatim from command output.
  - **Frozen stack:** Python 3.10+ stdlib + existing `backend/requirements.txt`. Use separate git worktrees if running parallel agents locally.
  - Commit in small logical steps (one commit per numbered workstream).

## 2. Goal, Grounding, and Settled Decisions

Replace slow manual contract auditing across `docs/api-contract.md`, `backend/`, and `frontend/src/shared/api/endpoints.ts` with a fast, deterministic, machine-readable verification suite: a canonical OpenAPI snapshot, 5 automated static/seam checks (`scripts/check_contracts.py`), and data-driven behavioral conformance vectors (`contracts/contract_vectors.json` executed via `backend/tests/test_contracts_conformance.py`).

### Baseline Facts (Verified on `main @ f91e8d3`)

- Live FastAPI `app.openapi()` exposes **`85`** HTTP operations (`GET`/`POST`/`PUT`/`PATCH`/`DELETE`).
- `frontend/src/shared/api/endpoints.ts` contains **`84`** `apiRequest`/`apiRequestBlob` calls matching OpenAPI 100%; the **`1`** backend-only operation is `GET /api/v1/export/schedule.csv`.
- `docs/api-contract.md` documents all **`85`** live operations (`0` missing, `0` undocumented on `f91e8d3`).
- `backend/app/v3_events/middleware.py` is the **only** non-HTTP backend module importing from `starlette` (`starlette.types`).
- All custom exception classes in `backend/app/m2_*/errors.py` and `backend/app/v3_*/errors.py` subclass `app.domain.errors.DomainError`.
- All 8 Protocol-to-implementation pairs (`StoragePort` -> `InMemoryRepository`, `SQLiteRepository`; `backend/app/services/ports.py` -> `SecurityService`, `ImportService`, `SchedulerService`, `CheckinService`, `ScheduleViewService`, `CsvParser`) have **`0`** signature mismatches.
- Exact live response/error facts to preserve in vectors: `GET /api/v1/shifts` returns top-level keys `["items", "summary"]` (NOT `"total"`), `GET /api/v1/public/schedule` returns `["summary", "shifts"]`, and `GET /api/v1/shifts/NO_SUCH_SHIFT/candidates` returns `404` with error code `"SHIFT_NOT_FOUND"`.

### Settled Decisions (Do Not Re-Research)

- **No manual Markdown checklists alongside `docs/`:** Maintaining a third hand-edited checklist layer creates a 3-way drift problem (`docs` <-> `checklist` <-> `code`). Use executable JSON vectors and live OpenAPI snapshots as the Single Source of Truth instead.
- **No Markdown table parsers:** Only parse simple explicit `METHOD /api/v1/...` route references in `docs/api-contract.md`; enforce full payload/schema contracts directly against `app.openapi()` via `contracts/openapi.snapshot.json`.
- **Zero-dependency phase:** Do not introduce `mypy`, `pyright`, `schemathesis`, or `openapi-typescript` in this task. Those remain optional follow-up enhancements outside this contract.

## 3. Ordered Workstreams

Execute in strict order: `0 -> 1 -> 2 -> 3`. Commit after each numbered workstream.

### 0. Fast CLI Contract & Seam Verifier (`scripts/check_contracts.py`) and OpenAPI Snapshot

- **New files to create:**
  - `scripts/check_contracts.py`
  - `contracts/openapi.snapshot.json` (generated by running `--update-snapshot`, never hand-edited)
- Set `os.environ.setdefault("VOLUNTEER_DB_PATH", ":memory:")` and `os.environ.setdefault("APP_MODE", "demo")` before importing `app.main`.
- Expose 5 pure check functions returning `list[str]` (empty list = PASS) plus `write_openapi_snapshot()` and CLI flag `--update-snapshot`:
  1. `check_openapi_snapshot(path=OPENAPI_SNAPSHOT_PATH)`: deep-compares canonical `app.openapi()` to `contracts/openapi.snapshot.json`; reports exact added/removed operations, added/removed schemas, and drifted paths/schemas.
  2. `check_frontend_backend_seam(endpoints_path=FE_ENDPOINTS_PATH)`: parses every `apiRequest`/`apiRequestBlob` call in `frontend/src/shared/api/endpoints.ts` (supporting `'`, `"`, `` ` `` quotes, `${...}` path interpolation normalized to `{}`, and `method: "..."` options defaulting to `GET`); verifies 100% match a live `(METHOD, normalized_path)` in OpenAPI. Fails if 0 calls are parsed.
  3. `check_docs_api_routes(docs_path=DOCS_API_CONTRACT_PATH)`: extracts `\b(GET|POST|PUT|PATCH|DELETE)\s+(/api/v1/[A-Za-z0-9_{}/.:-]+)`, strips `?.*` query strings and trailing punctuation, normalizes `{param}` and `:param` to `{}`, and verifies bidirectional parity with live OpenAPI (both missing-from-OpenAPI and undocumented-in-docs fail).
  4. `check_backend_ast_boundaries(app_dir=APP_DIR)`: AST-checks every `.py` under `backend/app/`:
     - `domain/**`: zero `fastapi`/`starlette`/`pydantic`/`sqlite3` imports and zero non-`app.domain` internal imports.
     - `routers/**`: zero `app.repositories.*` or `sqlite3` imports.
     - `services/**`, `repositories/**`, `m2_*/**`, `v3_*/**`: zero `fastapi`/`starlette` imports, with explicit allowlist `{"v3_events/middleware.py": {"starlette.types"}}`.
     - Every custom exception class defined in `backend/app/*/errors.py` (excluding `domain`) subclasses `app.domain.errors.DomainError`.
  5. `check_protocol_signatures()`: verifies via `inspect.signature` exact parameter names, parameter kinds, and default values for `StoragePort` (`InMemoryRepository`, `SQLiteRepository`) and all 6 protocols in `backend/app/services/ports.py` (`SecurityService`, `ImportService`, `SchedulerService`, `CheckinService`, `ScheduleViewService`, `CsvParser`).
- CLI prints `[PASS]`/`[FAIL]` per gate with concrete issue lines and exits `0` iff all 5 pass (else `1`).
- Generate `contracts/openapi.snapshot.json` via `backend/.venv/bin/python scripts/check_contracts.py --update-snapshot` (`sort_keys=True`, `indent=2`, trailing newline).

### 1. Executable Behavioral Contract Vectors (`contracts/contract_vectors.json`)

- **New file to create:** `contracts/contract_vectors.json`
- Include `schema_version: 1`, `description`, and 6 executable vector sections:
  1. `http_rbac_matrix`: covers `public`, `volunteer`, `coordinator`, `organizer`, and `admin` across `/api/v1/public/schedule`, `/api/v1/volunteers`, `/api/v1/shifts/auto-assign`, `/api/v1/admin/accounts`, `/api/v1/admin/complaints`, and `/api/v1/volunteer/my-schedule` (`expected_status` + optional `expected_error_code`).
  2. `http_pii_invariants`: verifies `"pii"` key and substrings `"+373"`, `"@gmail.com"` are absent under `public`, `coordinator`, and `volunteer` (including `?search=+373` returning `total == 0`), and present (`email`, `phone`) under `organizer`.
  3. `http_error_envelopes`: verifies `{ "error": { "code", "message", "details" } }` for `401 INVALID_CREDENTIALS` (wrong password), `404 SHIFT_NOT_FOUND` (`GET /api/v1/shifts/NO_SUCH_SHIFT/candidates`), `422 VALIDATION_ERROR` (`late_minutes: -5`), and `400 INVALID_CSV` (empty CSV upload).
  4. `http_response_shapes`: required top-level keys for key FE<->BE payloads (`/api/v1/public/schedule` -> `["summary", "shifts"]`, `/api/v1/shifts` -> `["items", "summary"]`, `/api/v1/volunteers` -> `["items", "total"]`, `/api/v1/events` -> `["items", "total"]`, `/api/v1/notifications` -> `["items", "unread_count"]`, `/api/v1/trainings` -> `["items", "total"]`, `/api/v1/charter` -> `["title", "content_md", "version"]`, `/api/v1/community/daily-puzzle` -> `["puzzle_date", "size", "waypoints", "completed"]`, `/api/v1/volunteer/swap-requests` -> `["items", "total"]`).
  5. `module_checkin_hours`: input/output vectors for `CheckinService.calculate_hours` (`present`, `late` with `15`/`None`/`30`/`500`, `absent`, `pending`).
  6. `module_repo_parity`: identical `list_volunteers(search=..., include_pii_in_search=...)` vectors executed on both `InMemoryRepository` and `SQLiteRepository(":memory:", seed_fixtures_if_empty=True)` (`+373` false -> `[]`, `sarbu`/`Sârbu` -> `["v_011"]`, `%` -> `[]`, `gheorghe.railean@gmail` true -> `["v_001"]`).

### 2. Pytest Conformance Runner & Negative Drift Tests (`backend/tests/test_contracts_conformance.py`)

- **New file to create:** `backend/tests/test_contracts_conformance.py`
- Import `check_contracts` from `scripts/` and execute:
  - 5 tests calling `check_openapi_snapshot()`, `check_frontend_backend_seam()`, `check_docs_api_routes()`, `check_backend_ast_boundaries()`, and `check_protocol_signatures()`.
  - Parametrized tests executing every entry in all 6 sections of `contracts/contract_vectors.json` against `TestClient(app)` (after `POST /api/v1/dev/reset` in a module fixture) and isolated services/repositories (closing `SQLiteRepository` via context manager).
  - **Negative drift-detection tests (using `tmp_path`, zero edits to real repo files):**
    - Copy `contracts/openapi.snapshot.json` into `tmp_path`, delete one path, assert `check_openapi_snapshot(tmp_copy)` returns non-empty error list naming the added operation.
    - Write a synthetic `frontend/src/shared/api/endpoints.ts` copy calling `apiRequest("/does-not-exist")` into `tmp_path`, assert `check_frontend_backend_seam(tmp_file)` reports the missing endpoint.
    - Write a synthetic `api-contract.md` referencing `GET /api/v1/ghost-route` into `tmp_path`, assert `check_docs_api_routes(tmp_file)` reports the missing route.

### 3. Parallel Merge Compatibility Note (Task 13 Interaction)

- Do NOT include `GET /api/v1/system/mode` vectors yet because `main @ f91e8d3` does not have that endpoint.
- If Task 13 (`feat/app-mode-seed`) merges into `main` before this branch, rebase onto `main`, run `backend/.venv/bin/python scripts/check_contracts.py --update-snapshot` (`85` -> `86` operations), verify `check_docs_api_routes()` passes, and add a `system_mode` vector only after verifying it live.

## 4. Targets and Stop-Gates

- **Quantitative targets & non-regression floor:**
  - `backend/.venv/bin/python scripts/check_contracts.py`: exit `0`, `5/5 PASS`, runtime `< 5.0 s`.
  - `113` existing backend tests + all new tests in `backend/tests/test_contracts_conformance.py` pass (`0 failed`).
  - `0` edited tracked files (`git diff --name-only` is empty; only the 4 new files exist).
- **Stop-gates (mandatory):**
  - If `check_openapi_snapshot`, `check_frontend_backend_seam`, `check_docs_api_routes`, `check_backend_ast_boundaries`, or `check_protocol_signatures` detects a real pre-existing bug on `main`, **stop and report the exact finding** instead of modifying `backend/app/**`, `frontend/**`, or `docs/**`, and without weakening the check.
  - If any subtask stalls for > 30 minutes, stop and escalate with measured options.

## 5. Verification, Negative Tests, and Evidence

Run from repo root / `backend/` sequentially:

1. Contract CLI (CWD repo root): `time backend/.venv/bin/python scripts/check_contracts.py`
2. Backend full suite (CWD `backend/`): `.venv/bin/python -m pytest -v`
3. Zero-edit boundary check (CWD repo root): `git diff --name-only && git status -sb`

### Verification Evidence (PR Description Only — Script Output Only)

| Check | Result | Metric / Count / Time | Evidence Command (CWD) |
| :--- | :--- | :--- | :--- |
| Contract CLI (`5` gates) | | | `time backend/.venv/bin/python scripts/check_contracts.py` (repo root) |
| Conformance suite | | | `.venv/bin/python -m pytest tests/test_contracts_conformance.py -v` (`backend/`) |
| Full backend pytest | | | `.venv/bin/python -m pytest -v` (`backend/`) |
| Tracked file diff check | | | `git diff --name-only` (repo root) |

### Cross-Team Handoff Note (for all future backend/frontend PRs)

Include a 4-line note in the PR description explaining:
- Every PR adding/changing an HTTP endpoint must update `docs/api-contract.md` and regenerate `contracts/openapi.snapshot.json` via `backend/.venv/bin/python scripts/check_contracts.py --update-snapshot`.
- Run `backend/.venv/bin/python scripts/check_contracts.py` before opening a PR to catch FE/BE/docs/AST/Protocol drift in `< 5 s`.
- Behavioral invariants live in `contracts/contract_vectors.json` and run automatically inside `pytest`.

## 6. Don't

- Do NOT edit ANY file under `backend/app/**`, `frontend/**`, `docs/**`, `start.py`, or existing `backend/tests/*.py`.
- Do NOT add packages to `backend/requirements.txt` or `frontend/package.json`.
- Do NOT weaken or skip any check to silence a drift finding; report real drift as a stop-gate.
- Do NOT touch or commit `.agents/`, `qa_verification/`, or `backend/data/*.db*`.

## 7. Delivery and Honest Handoff

1. **Pre-handoff checks:** Run all 3 commands in Section 5 and confirm `git diff --name-only` is empty and only the 4 planned new files are staged.
2. **Honest reporting:** Paste actual command outputs verbatim and list any unexecuted checks under `NOT RUN` with the reason.
3. **Git / PR handoff:** Commit logical steps (one commit per workstream `0..2`) on branch `feat/contract-verification`, push, and open a PR into `main` with the evidence table and cross-team handoff note. **Do not merge your own PR**, even if all checks are green.
