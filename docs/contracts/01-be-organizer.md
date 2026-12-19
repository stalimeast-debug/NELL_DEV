# Task M2-BE-ORG: Organizer Contour (CRUD, Live Coverage, Claimable Profile, Stats/Export, and CSV Merge Preview)

> **Hard Guards (read before planning):**
> - **Responsibility boundary:** You own branch `feat/m2-be-organizer` inside `backend/app/m2_organizer/` (new package), `backend/app/routers/m2_organizer.py` (new file), `backend/tests/test_m2_organizer.py` (new file), the existing files `backend/app/services/security.py`, `backend/app/services/schedule_view.py`, `backend/app/services/scheduler.py`, `backend/app/repositories/sqlite_repo.py`, plus minimal `# M2 Organizer`-delimited wiring in `backend/app/dependencies.py`, `backend/app/main.py`, and an additive section in `docs/api-contract.md`. Do NOT touch `frontend/**`, `backend/app/domain/**`, `backend/app/m2_live/**`, `backend/app/routers/m2_live.py`, `start.py`, `README.md`, or `backend/requirements.txt`.
> - **Cost / external API guard:** Zero paid external APIs, zero external database servers, zero new pip packages. Use Python 3.10+ stdlib (including `sqlite3`, `csv`, `io`, `hashlib`, `secrets`, `datetime`) and packages already in `backend/requirements.txt`.
> - **Database & Windows file-lock safety:** Automated tests must never read or write `backend/data/event.db`. Always isolate `pytest` via `:memory:` or `tmp_path` and call `repo.close()` / context managers in tests so Windows file handles release cleanly.
> - **PII security invariant:** `pii` (`email`, `all_emails`, `phone`, `age`) and `is_minor` (`age < 18`) are returned exclusively when `role == "organizer"`. Non-organizer endpoints and `schedule.csv` must physically omit `pii` and `is_minor` keys (never `null`).

**Repository:** `NELL_DEV` (local monorepo, `origin` on GitHub)
**Baseline:** `main` at `b8f6e1a` (57 passing backend tests across 6 suites; PR #2 M1 backend integration merged)
**Status:** This contract specifies future work; it does not mean the work is implemented or tested.
**Target Branch:** `feat/m2-be-organizer` (branched from `main` at `b8f6e1a`)
**Parallel In-Flight Branches:** `feat/frontend` (owns `frontend/**`), `feat/m2-be-live` (owns `backend/app/m2_live/**` and `backend/app/routers/m2_live.py`)

Read first: `docs/requirements.md`, `docs/ufd.md`, `docs/api-contract.md`, `docs/backend-contracts.md`, `backend/app/dependencies.py`, `backend/app/main.py`, `backend/app/errors.py`, `backend/app/domain/models.py`, `backend/app/domain/errors.py`, `backend/app/repositories/sqlite_repo.py`, `backend/app/services/security.py`, `backend/app/services/schedule_view.py`, `backend/app/services/scheduler.py`, `backend/tests/test_m02_architecture.py`.

---

## 1. Responsibility Boundary and Invariants

- **New files to create (owned):**
  - `backend/app/m2_organizer/__init__.py`
  - `backend/app/m2_organizer/errors.py` (subclasses of `DomainError` from `app.domain.errors`, so `backend/app/errors.py` handles them with zero edits to `backend/app/domain/`)
  - `backend/app/m2_organizer/schemas.py` (Pydantic v2 request/response models for organizer M2 endpoints)
  - `backend/app/m2_organizer/store.py` (SQLite queries for `import_previews`, `archived`/`source`/`availability_source` columns, manual merge, and event reset using the shared `SQLiteRepository` connection and lock)
  - `backend/app/m2_organizer/service.py` (CRUD, manual merge, conflict checks, `Action Required`, `Claimable Profile`, event reset)
  - `backend/app/m2_organizer/import_merge.py` (two-step `replace`/`merge` CSV `Preview -> Resolve -> Apply`)
  - `backend/app/m2_organizer/export_stats.py` (stats aggregation and CSV export generation)
  - `backend/app/routers/m2_organizer.py` (thin FastAPI router; zero imports from `app.repositories`)
  - `backend/tests/test_m2_organizer.py` (unit, concurrency, PII security, and HTTP integration tests)
- **Existing files owned exclusively by this branch:**
  - `backend/app/repositories/sqlite_repo.py`
  - `backend/app/services/security.py`
  - `backend/app/services/schedule_view.py`
  - `backend/app/services/scheduler.py`
- **Minimal additive wiring files (keep diff strictly scoped and marked with `# M2 Organizer` comments to prevent merge conflicts with `feat/m2-be-live`):**
  - `backend/app/dependencies.py` (instantiate and expose organizer M2 service getter)
  - `backend/app/main.py` (`app.include_router(m2_organizer.router, prefix=API_PREFIX)`)
  - `docs/api-contract.md` (append a single `## M2 Organizer Endpoints` section at the bottom; do not alter existing M0/M1 sections)
- **Untouched / single-owner paths (decision gate required before any edit):**
  - `frontend/**` (owned by `feat/frontend`)
  - `backend/app/m2_live/**` and `backend/app/routers/m2_live.py` (owned by `feat/m2-be-live`)
  - `backend/app/domain/**`, `backend/app/errors.py`, `backend/app/repositories/port.py`, `backend/app/repositories/in_memory_repo.py`, `backend/app/services/ports.py`, `backend/app/services/import_service.py`, `backend/app/services/checkin.py`
  - `backend/app/routers/auth.py`, `backend/app/routers/checkin.py`, `backend/app/routers/dev.py`, `backend/app/routers/imports.py`, `backend/app/routers/schedule.py`, `backend/app/routers/shifts.py`, `backend/app/routers/volunteers.py`
  - `backend/tests/test_m0_contract.py`, `backend/tests/test_m02_architecture.py`
  - `start.py`, `README.md`, `backend/requirements.txt`, `docs/requirements.md`, `docs/ufd.md`, `docs/backend-contracts.md`
- **Code and repo invariants:**
  - Enforce AST boundaries from `backend/tests/test_m02_architecture.py`: `backend/app/routers/m2_organizer.py` must never import `app.repositories.*`; modules in `backend/app/m2_organizer/` (`service.py`, `store.py`, `import_merge.py`, `export_stats.py`, `errors.py`) and `backend/app/services/*` must never import `fastapi` or `starlette`.
  - Keep all 15 frozen M0/M1 endpoints and all 57 existing pytest assertions passing without modification.
  - **No hand-typed metrics:** every test count, timing, and check result in the handoff report must come verbatim from command output.
  - **Frozen stack:** Python 3.10+, FastAPI, Uvicorn, Pydantic v2, stdlib `sqlite3`. No ORM, no migrations framework, no external DB container. If running multiple agents locally, use separate git worktrees.
  - Commit in small logical steps (one commit per numbered workstream).

## 2. Goal, Grounding, and Settled Decisions

Implement the complete Organizer M2 backend contour (`REQ-M2-01` through `REQ-M2-05`, `REQ-M2-13`, `REQ-M2-14`, `REQ-M2-15` from `docs/requirements.md`) additively on top of the frozen M1 backend so organizers can edit shifts/volunteers manually without re-importing CSVs, resolve `unknown` availability rows, safely merge updated CSVs via `Preview -> Resolve -> Apply`, see true live staffing (`active_count`) when volunteers are marked `absent`, keep check-ins intact during `auto-assign`, let real imported volunteers authenticate via Claimable Profile, inspect stats, and export CSV reports.

### Baseline Snapshot

- **Current verified baseline (`main` @ `b8f6e1a`):** `57 passed` across 6 backend suites (`test_m0_contract.py`, `test_m02_architecture.py`, `test_be1_parser.py`, `test_be2_scheduler.py`, `test_be3_sqlite.py`, `test_m1_backend_e2e.py`).
- **Known M1 gaps addressed here:**
  1. `GET /api/v1/shifts` and `GET /api/v1/public/schedule` report `coverage_status: "covered"` even when assigned volunteers are marked `absent`.
  2. `POST /api/v1/shifts/auto-assign` with `reset_existing: true` clears assignments that already have non-`pending` check-ins.
  3. `SecurityService.login("volunteer", "volunteer123")` hardcodes `volunteer_id = "v_001"` from `backend/app/config.py`, which can return `404 VOLUNTEER_NOT_FOUND` after importing a real `voluntari.csv`.
  4. No CRUD, manual merge, confirmed event reset, stats, `timesheet.csv` export, or two-step `merge` CSV preview exists yet.

### Settled Decisions (Do Not Re-Research)

- **Single active event in SQLite:** Do not add `event_id` or calendar dates beyond `DayCode` (`mon..sun`) and `HH:MM`.
- **No `event_log` or `notifications` tables in this branch:** Those tables belong exclusively to `feat/m2-be-live`. Do not create, alter, or query them here.
- **No `POST /api/v1/checkin/qr`:** Offline QR check-in is already handled client-side on `feat/frontend` using the existing check-in endpoint.
- **No changes to `backend/app/routers/auth.py`:** Expose `POST /api/v1/auth/volunteer-login` and `GET /api/v1/auth/demo-volunteers` in `backend/app/routers/m2_organizer.py` while updating `SecurityService.login` for safe demo fallback when `v_001` is absent.
- **No changes to `backend/app/domain/errors.py`:** Subclass `DomainError` in `backend/app/m2_organizer/errors.py` (new file); FastAPI's global `DomainError` handler in `backend/app/errors.py` automatically serializes them in the standard `{ "error": { "code", "message", "details" } }` envelope.
- **Uniform volunteer login error:** `POST /api/v1/auth/volunteer-login` always returns `401 INVALID_CREDENTIALS` with the same message whether the contact exists or not, preventing email/phone enumeration.

## 3. Ordered Workstreams

Execute in strict order: `0 -> 1 -> 2 -> 3 -> 4 -> 5`. Commit after each numbered workstream.

### Parallel Decoupling

- Publish these exact additive SQLite column names inside `SQLiteRepository._init_schema()` using idempotent `PRAGMA table_info(...)` + `ALTER TABLE`:
  - `shifts.archived INTEGER NOT NULL DEFAULT 0`
  - `shifts.source TEXT NOT NULL DEFAULT 'csv'`
  - `volunteers.archived INTEGER NOT NULL DEFAULT 0`
  - `volunteers.source TEXT NOT NULL DEFAULT 'csv'`
  - `volunteers.availability_source TEXT NOT NULL DEFAULT 'csv'`
- Reuse existing `SQLiteRepository._conn`, `_lock`, and `_transaction()` in `backend/app/m2_organizer/store.py` so every write shares one WAL connection and `RLock`.
- Do not touch `event_log` or `notifications` tables (owned by `feat/m2-be-live`).

### 0. Idempotent Schema Extensions and Store Bootstrap

- **Behavior:** Extend `SQLiteRepository._init_schema()` in `backend/app/repositories/sqlite_repo.py` with the 5 idempotent columns listed under Parallel Decoupling. Ensure default reads ignore `archived = 1` rows while keeping historical `worked_hours` traceable when explicitly queried.
- **New table in `backend/app/m2_organizer/store.py` (new file to create):** Create `import_previews` (`preview_id TEXT PRIMARY KEY`, `kind TEXT NOT NULL`, `db_version TEXT NOT NULL`, `payload_json TEXT NOT NULL`, `created_at TEXT NOT NULL`, `expires_at TEXT NOT NULL`).
- **Existing tests gate:** Verify all 57 M1 tests pass immediately after Workstream 0 before adding routes.

### 1. Shift and Volunteer CRUD, Manual Merge, and Confirmed Event Reset (`REQ-M2-01`, `REQ-M2-02`, `REQ-M2-03`)

- **Endpoints in `backend/app/routers/m2_organizer.py` (new file to create), all `organizer`-only:**
  - `POST /api/v1/shifts` (`201`): create a shift (`id`, `day`, `start_time`, `end_time`, `post_key`, `post_name`, `min_volunteers`, `max_volunteers`). Validate `start_time < end_time`, `0 <= min_volunteers <= max_volunteers`, unique `id` (`409 SHIFT_EXISTS`), set `source='manual'`.
  - `PATCH /api/v1/shifts/{shift_id}` (`200`): edit shift fields. Re-evaluate every assigned volunteer inside `SQLiteRepository._transaction()`:
    - If any assignment has `checkin_status != 'pending'` and `day`/`start_time`/`end_time`/`duration_hours` changed: reject with `409 HAS_CHECKINS` unless `recalculate_hours=true` is explicitly passed (when true, recompute `worked_hours` using existing check-in rules).
    - If any assigned volunteer loses availability coverage or gains a shift overlap (or `max_volunteers < assigned_count`): reject with `409 SHIFT_UPDATE_CONFLICT` including `details.conflicting_volunteer_ids` unless `force_unassign_conflicting=true` is explicitly passed (when true, unassign conflicting pending rows atomically).
  - `DELETE /api/v1/shifts/{shift_id}` (`200`): query param `archive_if_checked_in: bool = false`. If any assignment has `checkin_status != 'pending'`, return `409 HAS_CHECKINS` when false, or set `archived = 1` when true (never silently cascade-delete checked-in hours). Otherwise delete shift and pending assignments atomically.
  - `POST /api/v1/volunteers` (`201`): create volunteer (`full_name`, `preferred_post`, `notes`, `availability_slots`, optional `pii`: `email`, `phone`, `age`). Deduplicate check on normalized email/phone (`409 DUPLICATE_CONTACT` with `details.existing_volunteer_id` unless `allow_duplicate=true`). Set `source='manual'`, `availability_source='manual'` when slots supplied.
  - `PATCH /api/v1/volunteers/{volunteer_id}` (`200`): update volunteer metadata, `notes`, `pii`, and/or `availability_slots`. When `availability_slots` changes, check every active assigned shift: reject with `409 ACTIVE_SHIFT_CONFLICT` (with `details.shift_ids`) if any assigned shift is uncovered unless `force_unassign_conflicting=true`. Updating slots sets `availability_status='valid'` and `availability_source='manual'`.
  - `DELETE /api/v1/volunteers/{volunteer_id}` (`200`): query param `archive_if_checked_in: bool = false`. Same `409 HAS_CHECKINS` vs `archived = 1` protection rule.
  - `POST /api/v1/volunteers/merge` (`200`): `{ primary_id, secondary_id }`. Atomically merge `notes`, `all_emails`, missing contact fields, and non-conflicting assignments from `secondary_id` into `primary_id` (reject with `409 MERGE_OVERLAP_CONFLICT` if assignments overlap on the same day without resolution), then delete or archive `secondary_id`.
  - `POST /api/v1/event/reset` (`200`): `{ confirm: bool }`. Requires `confirm == true` (else `422 CONFIRMATION_REQUIRED`). Resets shifts, volunteers, assignments, and `import_previews` to empty or fixtures (controlled by optional `mode: "empty" | "fixtures"`, default `"empty"`) while preserving active auth sessions.
- **Minor safety flag:** Include `is_minor: bool` (`age is not None and age < 18`) in serialized volunteer payloads exclusively when `role == Role.ORGANIZER` (inside `SecurityService.serialize_volunteer`). Physically omit `is_minor` for `coordinator`, `volunteer`, and `public`.

### 2. Live Coverage, Check-in Freeze on Auto-Assign, and Action Required (`REQ-M2-14`, `REQ-M2-15`)

- **Live coverage in `backend/app/services/schedule_view.py`:** Add additive fields to every shift object returned by `GET /api/v1/shifts` and `GET /api/v1/public/schedule`:
  - `absent_count: int`
  - `active_count: int` (`assigned_count - absent_count`)
  - `is_understaffed_live: bool` (`active_count < min_volunteers`)
  - Keep existing `coverage_status`, `is_uncovered`, and `coverage_percent` formulas unchanged for full M1 backward compatibility.
- **Check-in freeze in `backend/app/services/scheduler.py`:** When `auto_assign(reset_existing=True)` runs, preserve every assignment where `checkin_status != CheckinStatus.PENDING` and count them toward shift capacity (`max_volunteers`) and volunteer overlap checks. Remove only `pending` assignments during reset.
- **Action Required flow:** Reuse existing `GET /api/v1/volunteers?availability_status=unknown|empty|out_of_event` plus `PATCH /api/v1/volunteers/{volunteer_id}` from Workstream 1 so organizers can set slots and promote records directly to `availability_status='valid'` and `availability_source='manual'`.

### 3. Claimable Profile Authentication (`REQ-M2-05`)

- **Fallback safety in `backend/app/services/security.py`:** Inside `SecurityService.login`, if `username == "volunteer"` and `volunteer_id` (`"v_001"`) does not exist in the repository (for example after importing a real CSV), resolve the first non-archived volunteer ordered by `id` instead of issuing a dangling `v_001` session. Keep behavior identical when `v_001` exists so `test_m0_contract.py` stays green.
- **New routes in `backend/app/routers/m2_organizer.py`:**
  - `POST /api/v1/auth/volunteer-login` (Public, `{ identifier: string }` where `identifier` matches normalized `email`, `all_emails`, or `phone` in `volunteers`): returns `{ token, user }` with `Role.VOLUNTEER` and the matched `volunteer_id`. Always returns `401 INVALID_CREDENTIALS` with the identical message `"Invalid credentials. Please check your contact details and try again."` when not matched or ambiguous (`> 1` distinct profiles sharing the same phone).
  - `GET /api/v1/auth/demo-volunteers` (Public): returns `{ items: [{ id, full_name }] }` capped at `25` non-archived volunteers with zero PII fields (`email`, `phone`, `age`, `is_minor` physically omitted).

### 4. Organizer Statistics Dashboard and CSV Exports (`REQ-M2-04`)

- **New routes in `backend/app/routers/m2_organizer.py`:**
  - `GET /api/v1/stats/overview` (`organizer` only): returns `total_shifts`, `covered_shifts`, `uncovered_shifts`, `understaffed_live_shifts`, `total_volunteers`, `action_required_volunteers` (`unknown`/`empty`/`out_of_event`), `unassigned_volunteers`, `overloaded_volunteers` (assigned to `>= 3` shifts), `attendance_breakdown` (`pending`/`present`/`late`/`absent`), `total_planned_hours`, `total_worked_hours`, and `coverage_by_post`.
  - `GET /api/v1/export/timesheet.csv` (`organizer` only): `text/csv; charset=utf-8` with UTF-8 BOM, `Content-Disposition: attachment; filename="timesheet.csv"`, columns `volunteer_id,full_name,email,phone,age,shift_id,day,start_time,end_time,post_name,checkin_status,late_minutes,worked_hours`. Neutralize CSV formula injection by prefixing any cell starting with `=`, `@`, `\t`, `\r`, or `+`/`-` followed by a non-digit character with a single quote (`'`), keeping numeric phone numbers like `+37369123456` readable without enabling spreadsheet formula execution.
  - `GET /api/v1/export/schedule.csv` (Public / any role): `text/csv; charset=utf-8` with UTF-8 BOM, `Content-Disposition: attachment; filename="schedule.csv"`, columns `shift_id,day,day_label,start_time,end_time,post_name,assigned_count,min_volunteers,max_volunteers,active_count,coverage_status,volunteers`. Strictly zero PII (`email`, `phone`, `age`, `is_minor` omitted).

### 5. Two-Step `replace` / `merge` CSV Import (`Preview -> Resolve -> Apply`, `REQ-M2-13`)

- **New routes in `backend/app/routers/m2_organizer.py` (`organizer` only):**
  - `POST /api/v1/import/shifts/preview` (multipart `file`, form field `mode: "replace" | "merge"` default `"merge"`): parses via `CsvParser.parse_shifts`, computes conflicts (matching `shift_id` with changed time/post/capacity) and additions, computes current DB state checksum (`db_version`), stores preview in `import_previews` with `30`-minute TTL, returns `{ preview_id, mode, expires_at, summary, additions, conflicts, warnings }`. Never mutates `shifts` or `assignments`.
  - `POST /api/v1/import/shifts/apply` (JSON `{ preview_id, resolutions?: Record<string, "skip" | "overwrite"> }`): inside ONE `SQLiteRepository._transaction()` under `RLock`, verifies `preview_id` exists and is unexpired (`404` / `410`), recomputes `db_version` and rejects with `409 STALE_PREVIEW` (plus refreshed summary) if the database changed during review. Applies resolutions atomically, deletes the consumed `preview_id`, and returns `{ shifts_count, applied, skipped, warnings }`.
  - `POST /api/v1/import/volunteers/preview` (multipart `file`, form field `mode: "replace" | "merge"` default `"merge"`): parses via `CsvParser.parse_volunteers`, detects duplicate groups (marking merged rows so organizer can un-merge false family-phone matches) and conflicts against existing DB volunteers (`email`/`phone` match with differing fields or `availability_source='manual'`), stores preview (`30`-minute TTL), returns `{ preview_id, mode, expires_at, summary, additions, conflicts, merged_groups, warnings }`. Never mutates DB.
  - `POST /api/v1/import/volunteers/apply` (JSON `{ preview_id, resolutions?: Record<string, "skip" | "overwrite" | "merge_fields" | "create_new">, split_group_ids?: string[] }`): inside ONE `SQLiteRepository._transaction()` under `RLock`, verifies `preview_id` and `db_version` (else `409 STALE_PREVIEW`). In `merge` mode, preserves existing `volunteer_id`, assignments, check-ins, and rows where `availability_source == 'manual'` unless the organizer explicitly selects `"overwrite"`. Deletes consumed `preview_id`.
- **Bounds:** Max preview TTL `30` minutes; expired previews purged opportunistically on insert; max `200` conflicts returned per preview payload (if exceeded, truncate detail list with `conflicts_truncated: true` and exact total count).

### API / Consumer Sync

- Append all new endpoints, request/response fields, and error codes (`HAS_CHECKINS`, `SHIFT_UPDATE_CONFLICT`, `ACTIVE_SHIFT_CONFLICT`, `MERGE_OVERLAP_CONFLICT`, `DUPLICATE_CONTACT`, `SHIFT_EXISTS`, `CONFIRMATION_REQUIRED`, `STALE_PREVIEW`) under `## M2 Organizer Endpoints` at the bottom of `docs/api-contract.md` in the same PR.

## 4. Targets and Stop-Gates

- **Non-regression floor:** All `57` existing M1 backend tests pass without modifying `test_m0_contract.py` or `test_m02_architecture.py`.
- **PII leak count:** `0` occurrences of `pii`, `email`, `phone`, `age`, or `is_minor` in `coordinator`, `volunteer`, `demo-volunteers`, and `schedule.csv` responses.
- **Performance target:** `POST /api/v1/import/volunteers/preview` and `GET /api/v1/stats/overview` each complete in `< 1.0 s` on the real 14-shift / 120-volunteer dataset.
- **Stop-gates (mandatory):**
  - If any M1 contract assertion in `test_m0_contract.py` or `test_m02_architecture.py` fails due to a behavioral change (for example `archived` filtering or `auto-assign` freeze), stop and report the exact failing assertion before modifying tests.
  - If adding `m2_organizer` requires altering `backend/app/domain/**`, `backend/app/repositories/port.py`, or `backend/app/routers/auth.py`, stop at a decision gate with the minimal proposed diff.
  - If any subtask stalls for more than 30 minutes, stop and present measured options.

## 5. Verification, Negative Tests, and Evidence

Run all test commands from working directory `backend/` (`.venv/bin/python -m pytest -v` on Linux/macOS, `.venv\Scripts\python -m pytest -v` on Windows):

1. **New test suite `backend/tests/test_m2_organizer.py` (new file to create):**
   - **CRUD happy & negative paths:** create/edit/delete shift and volunteer; `409 SHIFT_EXISTS`, `409 DUPLICATE_CONTACT`, `422` for `min > max` or `start >= end`; `PATCH /shifts/{id}` returns `409 SHIFT_UPDATE_CONFLICT` with `conflicting_volunteer_ids`, and `force_unassign_conflicting=true` cleans pending rows; `PATCH`/`DELETE` on checked-in shift or volunteer returns `409 HAS_CHECKINS`, and `archive_if_checked_in=true` sets `archived=1` without destroying `total_worked_hours`; manual merge transfers assignments and rejects overlapping assignments (`409 MERGE_OVERLAP_CONFLICT`); `POST /event/reset` rejects `confirm=false` (`422`) and preserves active auth tokens when `confirm=true`.
   - **Live coverage & freeze:** marking 3 of 6 assigned volunteers `absent` sets `absent_count=3`, `active_count=3`, `is_understaffed_live=true` while preserving M1 `coverage_status="covered"`; `auto-assign (reset_existing=true)` preserves non-`pending` check-ins and respects their slots for `max_volunteers` and overlap.
   - **Claimable Profile & PII:** `volunteer-login` returns `200` for unique email/phone, returns identical `401 INVALID_CREDENTIALS` for unknown email and ambiguous shared phone; `demo-volunteers` contains zero PII keys; `is_minor` is present for `organizer` only and physically absent for `coordinator`/`volunteer`/`public`; `schedule.csv` contains zero `@`, `+373`, or `age` values; `timesheet.csv` returns `403` for `coordinator` and `volunteer`.
   - **CSV Preview -> Resolve -> Apply:** `preview` does not mutate DB; `merge` preserves `availability_source='manual'` rows, existing `volunteer_id`, assignments, and check-ins; `skip`, `overwrite`, `merge_fields`, `create_new`, and `split_group_ids` each produce exact expected rows; mutating DB between `preview` and `apply` triggers `409 STALE_PREVIEW` without partial writes; malformed CSV returns `400 INVALID_CSV`.
   - **Role enforcement (IDOR/RBAC):** `coordinator` and `volunteer` receive `403 FORBIDDEN` on every organizer-only endpoint (`shifts` CRUD, `volunteers` CRUD/merge, `event/reset`, `stats/overview`, `export/timesheet.csv`, `import/*/preview`, `import/*/apply`).
2. **Full regression suite:** all 6 existing suites + `test_m2_organizer.py` green, including AST checks in `test_m02_architecture.py`.

### Verification Evidence (PR Description / Handoff Summary — Script Output Only)

| Suite / Check | Result | Count / Metric | Evidence Command (CWD) |
| :--- | :--- | :--- | :--- |
| Existing 6 M1 suites | Pass/Fail | verbatim pytest summary | `.venv/bin/python -m pytest tests/test_m0_contract.py tests/test_m02_architecture.py tests/test_be1_parser.py tests/test_be2_scheduler.py tests/test_be3_sqlite.py tests/test_m1_backend_e2e.py -v` (`backend/`) |
| `test_m2_organizer.py` | Pass/Fail | verbatim pytest summary | `.venv/bin/python -m pytest tests/test_m2_organizer.py -v` (`backend/`) |
| Boundary check | Pass/Fail | empty output expected | `git diff --name-only main...HEAD -- frontend/ backend/app/domain/ backend/app/m2_live/` (repo root) |
| `git diff --check` | Pass/Fail | empty output expected | `git diff --check` (repo root) |

### Cross-Team Handoff Note (for `feat/m2-be-live` and `feat/m2-fe-upgrade`)

Include a concise copy-pasteable note in the PR description listing: exact names of the 5 added SQLite columns (`archived`, `source`, `availability_source`), exact JSON field names for `active_count`/`is_understaffed_live`/`is_minor`, and all new endpoint paths with their error codes.

## 6. Don't

- Do NOT modify `frontend/**`, `backend/app/domain/**`, `backend/app/m2_live/**`, `backend/app/routers/m2_live.py`, `backend/app/routers/auth.py`, `backend/tests/test_m0_contract.py`, `backend/tests/test_m02_architecture.py`, `start.py`, `README.md`, or `backend/requirements.txt`.
- Do NOT create or touch `event_log` or `notifications` tables (owned by `feat/m2-be-live`).
- Do NOT add `POST /api/v1/checkin/qr` (already implemented client-side on `feat/frontend`).
- Do NOT silently overwrite `availability_source='manual'` records or delete non-`pending` check-in history.
- Do NOT weaken assertions in existing test suites or leak `pii`/`is_minor` outside `organizer` responses.
- Do NOT commit `backend/data/*.db*`, `qa_verification/`, or external CSV files.

## 7. Delivery and Honest Handoff

1. **Pre-handoff checks:**
   - From repo root: `git diff --check` and `git status --short` (confirm `backend/data/event.db` is absent/untracked-ignored).
   - From `backend/`: `.venv/bin/python -m pytest -v` (or `.venv\Scripts\python -m pytest -v` on Windows).
2. **Honest reporting:** Paste verbatim command outputs into the verification table. List every unexecuted check explicitly under `NOT RUN` with the exact reason.
3. **Git / PR handoff:** Commit logical workstreams (`0 -> 1 -> 2 -> 3 -> 4 -> 5`) to `feat/m2-be-organizer`, push to `origin/feat/m2-be-organizer`, and open a PR into `main` with the verification table and Cross-Team Handoff Note. **Do not merge your own PR**, even if all checks are green.
