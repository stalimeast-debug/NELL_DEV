# Task V3-W1-EVENTS: Multi-Event SQLite Migration, Event Catalog, Completeness, and Staff Isolation

> **Hard Guards (read before planning):**
> - **Responsibility boundary:** You own `backend/app/repositories/event_scope.py`, `backend/app/v3_events/`, `backend/app/routers/v3_events.py`, `backend/tests/test_v3_w1_events.py`, idempotent `event_id` scoping inside `backend/app/repositories/sqlite_repo.py`, `backend/app/m2_organizer/store.py`, `backend/app/m2_live/store.py`, and the `# V3 Events` wiring block in `backend/app/dependencies.py` and `backend/app/main.py`. Do NOT edit `frontend/**`, `backend/app/domain/**`, `backend/app/config.py`, `backend/app/repositories/port.py`, `backend/app/services/**`, `backend/app/v3_accounts/**`, `docs/**`, `backend/requirements.txt`, or `start.py`.
> - **Preserve `StoragePort` verbatim:** All 15 method signatures and resolved type hints in `SQLiteRepository` must match `backend/app/repositories/port.py` 100% identically (`test_sqlite_repository_matches_storage_port_signatures_exactly` must stay green).
> - **Zero new dependencies & Windows file-lock safety:** Pure Python 3.10+ stdlib `sqlite3` and existing `backend/requirements.txt`. `pytest` must never touch `backend/data/event.db`; close all SQLite connections cleanly.

**Repository:** `NELL_DEV` (local monorepo, `origin` on GitHub)
**Baseline:** `main @ b7e10e9` (`v2.0-stable`, PR #2–#6 merged; `70 passed` backend pytest with real CSVs)
**Status:** This contract specifies future work; it does not mean the work is implemented or tested.
**Owner / Branch:** Person 2 (Backend B) | `feat/v3-w1-events`
**Parallel In-Flight Branches:** `feat/v3-w1-accounts` (Person 1 — Backend A) and `feat/v3-w1-frontend` (Person 3 — Frontend)

Read first: `docs/api-contract.md` (`## V3 Platform Endpoints` — Wave 1), `docs/backend-contracts.md` (Sections 2.2, 3.1, 3.2, 4), `docs/requirements.md` (`REQ-V3-01`, `REQ-V3-03`, `REQ-V3-04`), `backend/app/repositories/port.py`, `backend/app/repositories/sqlite_repo.py`, `backend/app/m2_organizer/store.py`, `backend/app/m2_live/store.py`, `backend/app/dependencies.py`, `backend/app/main.py`, `backend/tests/test_be3_sqlite.py`, `backend/tests/test_m02_architecture.py`.

---

## 1. Responsibility Boundary and Invariants

- **Owned paths (you may edit or create):**
  - `backend/app/repositories/sqlite_repo.py` (idempotent `event_id TEXT NOT NULL DEFAULT 'evt_default'` on `shifts`, `volunteers`, `assignments`; query/mutation scoping via `get_active_event_id()`; non-default ID prefixing `f"{event_id}:"`; keep all 15 `StoragePort` method signatures and type hints identical)
  - `backend/app/m2_organizer/store.py` (idempotent `event_id` column + index on `import_previews`, scoping queries/writes and `compute_db_version` by `get_active_event_id()`)
  - `backend/app/m2_live/store.py` (idempotent `event_id` column + index on `event_log` and `notifications`, scoping reads/writes by `get_active_event_id()`)
  - `backend/app/dependencies.py` (additive `# V3 Events` wiring block ONLY)
  - `backend/app/main.py` (additive `# V3 Events` middleware + router registration ONLY)
  - **New files to create:**
    - `backend/app/repositories/event_scope.py`
    - `backend/app/v3_events/__init__.py`
    - `backend/app/v3_events/errors.py`
    - `backend/app/v3_events/schemas.py`
    - `backend/app/v3_events/store.py`
    - `backend/app/v3_events/service.py`
    - `backend/app/v3_events/auth_compat.py`
    - `backend/app/v3_events/middleware.py`
    - `backend/app/routers/v3_events.py`
    - `backend/tests/test_v3_w1_events.py`
- **Untouched / single-owner paths (decision gate required before any edit):**
  - `frontend/**` (owned by `feat/v3-w1-frontend`)
  - `backend/app/domain/**`, `backend/app/config.py`, `backend/app/services/**`, `backend/app/v3_accounts/**`, `backend/app/routers/v3_accounts.py` (owned by `feat/v3-w1-accounts`)
  - `backend/app/repositories/port.py`, `backend/app/repositories/in_memory_repo.py`, `backend/app/repositories/mock_fixtures.py`
  - `backend/app/routers/auth.py`, `backend/app/routers/checkin.py`, `backend/app/routers/dev.py`, `backend/app/routers/imports.py`, `backend/app/routers/schedule.py`, `backend/app/routers/shifts.py`, `backend/app/routers/volunteers.py`, `backend/app/routers/m2_organizer.py`, `backend/app/routers/m2_live.py`
  - `backend/tests/test_m0_contract.py`, `backend/tests/test_m02_architecture.py`, `backend/tests/test_be3_sqlite.py`
  - `docs/**`, `backend/requirements.txt`, `start.py`
- **Code and repo invariants:**
  - All backend tests green from CWD `backend/`: `.venv/bin/python -m pytest -v`.
  - **AST architectural rules:** `backend/app/repositories/event_scope.py` and `backend/app/v3_events/{errors,schemas,store,service,auth_compat}.py` contain zero `fastapi`/`starlette` imports (HTTP middleware stays strictly in `backend/app/v3_events/middleware.py` — or import Starlette only there, never in `services/` or `repositories/`). `backend/app/routers/v3_events.py` contains zero `app.repositories` imports.
  - **No hand-typed metrics:** report verbatim command output only.
  - Commit in small logical steps (one commit per numbered workstream). Use separate git worktrees if running parallel local agents.

## 2. Goal, Grounding, and Settled Decisions

Migrate the SQLite persistence layer to multi-event isolation using a transparent default event (`evt_default`) so all 70 existing M0/M1/M2 tests run unchanged, enforce `event_staff` isolation (`403 EVENT_ACCESS_DENIED`) for curated `organizer` and `coordinator` access, and deliver the 9 V3 Wave 1 event endpoints (catalog/search, detail with computed `missing_fields[]` / `completeness_percent`, CRUD + safe archive, admin publish approval, staff assignment, and volunteer enroll/unenroll).

### Baseline Snapshot

- `main @ b7e10e9` (`v2.0-stable`): `70 passed, 1 warning` across 8 pytest suites; `shifts`, `volunteers`, `assignments`, `import_previews`, `event_log`, and `notifications` have no `event_id` column; `test_be3_sqlite.py` strictly asserts exact 15-method signature equality between `StoragePort` and `SQLiteRepository`.

### Settled Decisions (Do Not Re-Research)

- **Transparent `ContextVar` event scoping:** Do NOT add `event_id` parameters to `StoragePort` methods (that breaks `test_be3_sqlite.py`). Instead, store active event ID in `backend/app/repositories/event_scope.py` (`DEFAULT_EVENT_ID = "evt_default"`), set per HTTP request by middleware reading optional `?event_id=` or `X-Event-Id` header and resetting cleanly in `finally`.
- **Non-default event PK collision avoidance:** Keep `shifts(id PK)` and `volunteers(id PK)` intact without destructive SQLite table rebuilds. On `evt_default`, keep IDs untouched (`T01..T14`, `v_001..`). On any non-default event (`event_id != "evt_default"`), store PKs prefixed with `f"{event_id}:"` (or reuse if already prefixed) and ensure queries scoped to that event never leak rows from another event.
- **Standalone admin compatibility (`auth_compat.py`):** While `feat/v3-w1-accounts` is in flight, resolve admin callers cleanly without editing `domain/models.py`, `config.py`, or `services/security.py`: check `getattr(Role, "ADMIN", None)` when present; otherwise accept `demo-admin-token` (or active `sessions.role == "admin"` row) in `v3_events` dependencies and return `401`/`403` JSON matching the standard error envelope.
- **Default staff seeding:** Seed `evt_default` (`status="published"`, `title="Default Event"`) and default `event_staff` rows mapping demo `"organizer"` (`acc_demo_organizer` / `"organizer"`) and `"coordinator"` (`acc_demo_coordinator` / `"coordinator"`) to `evt_default` so all 70 existing M0/M1/M2 tests pass unmodified while any unassigned event returns `403 EVENT_ACCESS_DENIED`.
- **Zero volunteer PII on event endpoints:** `GET /api/v1/events`, `GET /api/v1/events/{event_id}`, staff lists, and enroll responses never return volunteer `email`, `phone`, `age`, or `is_minor`.

## 3. Ordered Workstreams

Execute in strict order: `0 -> 1 -> 2 -> 3 -> 4`. Commit after each numbered workstream.

### 0. Event Scope, Errors, and `v3_events` Store

- Create `backend/app/repositories/event_scope.py` (pure stdlib `contextvars`): `DEFAULT_EVENT_ID = "evt_default"`, `get_active_event_id() -> str`, `use_event_id(event_id: str)` context manager restoring previous token on exit.
- Create `backend/app/v3_events/__init__.py` and `backend/app/v3_events/errors.py` with `DomainError` subclasses:
  - `EventNotFoundError` (`404`, `EVENT_NOT_FOUND`)
  - `EventAccessDeniedError` (`403`, `EVENT_ACCESS_DENIED`)
  - `AlreadyEnrolledError` (`409`, `ALREADY_ENROLLED`)
  - `HasCheckinsError` (`409`, `HAS_CHECKINS`)
- Create `backend/app/v3_events/store.py` (sharing `SQLiteRepository._conn`, `_lock`, `_transaction()`):
  - Idempotently create `events` table (`id PK`, `slug UNIQUE`, `title`, `description`, `category`, `location_name`, `address`, `lat`, `lng`, `maps_query`, `assembly_point`, `start_date`, `end_date`, `beginner_friendly INTEGER DEFAULT 1`, `status`, `created_by_account_id`, `created_at`, `updated_at`) and indexes on `status`, `category`, `location_name`.
  - Idempotently create `event_staff` table (`event_id`, `account_id`, `staff_role`, `post_key NULL`, `PRIMARY KEY (event_id, account_id, staff_role)`).
  - Seed `evt_default` (`status="published"`) and default `event_staff` rows for `"organizer"` and `"coordinator"` idempotently (`INSERT OR IGNORE`).

### 1. Idempotent `event_id` Scoping Across SQLite Stores + HTTP Middleware

- Update `backend/app/repositories/sqlite_repo.py`:
  - Add idempotent `_ensure_column(..., "event_id", "TEXT NOT NULL DEFAULT 'evt_default'")` + indexes on `shifts`, `volunteers`, and `assignments`.
  - Scope `replace_shifts`, `list_shifts`, `get_shift`, `get_event_days`, `replace_volunteers`, `list_volunteers`, `get_volunteer`, `list_assignments`, `get_assignment`, `upsert_assignment`, `replace_assignments`, `delete_assignment`, and `reset_to_fixtures` by `get_active_event_id()` (resetting only the active event's rows).
  - Confirm `reset_to_fixtures()` still matches `InMemoryRepository` parity on `evt_default` and `test_be3_sqlite.py` passes untouched.
- Update `backend/app/m2_organizer/store.py` and `backend/app/m2_live/store.py`:
  - Idempotently add `event_id TEXT NOT NULL DEFAULT 'evt_default'` + index on `import_previews`, `event_log`, and `notifications`.
  - Filter reads/writes (and `compute_db_version()`) by `get_active_event_id()`.
- Create `backend/app/v3_events/middleware.py`:
  - Inspect optional `?event_id=` query parameter (or `X-Event-Id` header) on `/api/v1/*` requests (excluding `/api/v1/events*` catalog/CRUD and `/api/v1/admin/*`).
  - When provided and not `"evt_default"`, verify the event exists in `events` (else return `404 EVENT_NOT_FOUND` JSON error envelope).
  - If a valid Bearer token resolves to an `organizer` or `coordinator` on a scoped mutating/reading route (excluding public schedule/health), verify membership in `event_staff` for that `event_id` (else return `403 EVENT_ACCESS_DENIED`).
  - Execute downstream request inside `with use_event_id(resolved_event_id):`.

### 2. Event Service, Schemas, and Router (All 9 Wave 1 Endpoints)

- Create `backend/app/v3_events/auth_compat.py` (cleanly detects `Role.ADMIN` if present, else resolves `demo-admin-token` / `sessions.role == "admin"` and matches `account_id` OR `user_id` against `event_staff`).
- Create `backend/app/v3_events/schemas.py` (`EventCreateRequest`, `EventUpdateRequest`, `EventApproveRequest`, `EventStaffPutRequest`).
- Create `backend/app/v3_events/service.py` computing `missing_fields: list[str]` and `completeness_percent: int` deterministically across 8 checks:
  1. `description` (non-empty)
  2. `location` (`location_name` or `address` non-empty)
  3. `dates` (`start_date` and `end_date` set, `start_date <= end_date`)
  4. `assembly_point` (non-empty)
  5. `map_location` (`maps_query` non-empty OR both `lat` and `lng` set)
  6. `assigned_coordinator` (at least 1 `coordinator` row in `event_staff`)
  7. `shifts_defined` (at least 1 non-archived shift in `shifts` for this event)
  8. `all_shifts_covered` (all non-archived shifts meet `min_volunteers`)
- Create `backend/app/routers/v3_events.py` (zero `app.repositories` imports):
  - `GET /api/v1/events` (Public / Authenticated, `200`): query `search?`, `location?`, `day?`, `category?`, `beginner_friendly?`, `status?` (non-staff callers see `"published"` only); returns `{ total, items }` with `completeness_percent`, `missing_fields`, and `is_enrolled` (for authenticated volunteers).
  - `GET /api/v1/events/{event_id}` (Public / Authenticated, `200`): full card + `missing_fields[]`, `completeness_percent`, staff summary (zero volunteer PII), venue map summary. Errors: `404 EVENT_NOT_FOUND`.
  - `POST /api/v1/events` (`admin`, `organizer`, `201`): `organizer`-created events start as `"draft"` (and auto-assign creator in `event_staff` as `"organizer"`); `admin`-created events default to `"draft"` or requested valid status.
  - `PATCH /api/v1/events/{event_id}` (`admin`, assigned `organizer`, `200`): updates metadata and recomputes `missing_fields[]`. Errors: `403 EVENT_ACCESS_DENIED`, `404 EVENT_NOT_FOUND`.
  - `DELETE /api/v1/events/{event_id}` (`admin`, assigned `organizer`, `200`): sets `status="archived"` when any non-`pending` check-in exists for the event, else deletes. Protect `evt_default` safely (archive rather than hard-delete when referenced by existing tests/data).
  - `POST /api/v1/admin/events/{event_id}/approve` (`admin`, `200`): body `{ status: "published" | "draft" | "archived" }`.
  - `PUT /api/v1/events/{event_id}/staff` (`admin`, `200`): body `{ staff: Array<{ account_id, staff_role: "organizer" | "coordinator", post_key?: string | null }> }`. Replaces `event_staff` atomically inside `_transaction()`.
  - `POST /api/v1/events/{event_id}/enroll` (`volunteer`, `201`): enrolls caller into a `"published"` event's `volunteers` roster inside `_transaction()` under `RLock` (`account_id` + `account_link_status` if those columns exist). Errors: `404 EVENT_NOT_FOUND`, `409 ALREADY_ENROLLED`.
  - `DELETE /api/v1/events/{event_id}/enroll` (`volunteer`, `200`): unenrolls caller if zero check-ins exist on that event, else raises `409 HAS_CHECKINS`.
- Wire `# V3 Events` block in `backend/app/dependencies.py` and register middleware + `v3_events.router` in `backend/app/main.py`.

### 3. Tests (`backend/tests/test_v3_w1_events.py`)

- **New file to create:** `backend/tests/test_v3_w1_events.py` covering:
  - `evt_default` exists on fresh DB; omitting `?event_id=` behaves identically to M1/M2.
  - **Multi-event isolation:** creating `evt_2`, assigning organizer, importing `ture.csv`/`voluntari.csv` (or synthetic CSVs) with `?event_id=evt_2` creates zero PK collisions and zero leakage into `evt_default` across `/shifts`, `/volunteers`, `/public/schedule`, `/notifications`, and `/events/log`.
  - **Cross-event RBAC / IDOR:** unassigned `organizer` receives `403 EVENT_ACCESS_DENIED` on `PATCH/DELETE /api/v1/events/evt_2` and on `?event_id=evt_2` operational calls; non-admin receives `403 FORBIDDEN` on `/approve` and `/staff`; unknown `?event_id=missing` returns `404 EVENT_NOT_FOUND`.
  - **Catalog & search:** filtering by `search`, `location`, `day`, `category`, `beginner_friendly`; public callers never see `"draft"` events.
  - **Completeness highlighting:** empty draft reports expected `missing_fields[]` and low `completeness_percent`; filling metadata, assigning coordinator, and adding covered shifts progresses to `100` and `missing_fields == []`.
  - **Enroll / unenroll:** happy path, duplicate enroll `409 ALREADY_ENROLLED`, unenroll blocked `409 HAS_CHECKINS` after check-in, archive-on-delete preserves check-in rows.
  - **Zero PII & AST checks:** event catalog/detail/staff endpoints contain zero volunteer `pii`/`email`/`phone`/`age`; `v3_events/{errors,schemas,store,service,auth_compat}.py` import zero `fastapi`/`starlette`; `routers/v3_events.py` imports zero `app.repositories`.

### Parallel Decoupling

- `feat/v3-w1-accounts` is adding `Role.ADMIN`, `volunteers.account_id`, and `volunteers.account_link_status` in parallel. Check column existence defensively via `PRAGMA table_info(volunteers)` and detect `Role.ADMIN` via `auth_compat.py` so both branches run independently and merge cleanly.
- Do not edit `backend/app/domain/models.py`, `backend/app/config.py`, or `backend/app/services/security.py`.

## 4. Targets and Stop-Gates

- **Non-regression floor:** 100% pass across all 8 existing suites (`70 passed`, including exact `StoragePort` signature test in `test_be3_sqlite.py`) plus new `test_v3_w1_events.py`.
- **Cross-event leak count:** `0` across shifts, volunteers, assignments, previews, event_log, and notifications.
- **Stop-gates (mandatory):**
  - If `test_sqlite_repository_matches_storage_port_signatures_exactly` or any test in `test_m0_contract.py` / `test_m02_architecture.py` / `test_be3_sqlite.py` fails, stop and report the exact failure instead of modifying existing tests or `port.py`.
  - If a conflict emerges with `m2_organizer`/`m2_live` transaction nesting, stop at a decision gate with the exact traceback.
  - If any subtask stalls > 30 minutes, stop and escalate with measured options.

## 5. Verification, Negative Tests, and Evidence

Run from working directory `backend/` (`.venv/bin/python` on Linux/macOS or `.venv/Scripts/python` on Windows):

1. Targeted suite: `.venv/bin/python -m pytest tests/test_v3_w1_events.py -v`
2. Signature & architecture check: `.venv/bin/python -m pytest tests/test_be3_sqlite.py tests/test_m02_architecture.py -v`
3. Full regression suite: `.venv/bin/python -m pytest -v`
4. Repo boundary checks (from repo root):
   - `git diff --check`
   - `git diff --name-only main...HEAD` (confirm zero changes in `frontend/**`, `backend/app/domain/**`, `backend/app/config.py`, `backend/app/repositories/port.py`, `backend/app/services/**`, `docs/**`)
   - Confirm `backend/data/event.db` is untouched / untracked (`git status --short`).

### Verification Evidence (PR Description / Handoff Summary — Script Output Only)

| Check | Result | Count / Metric | Evidence Command (CWD) |
| :--- | :--- | :--- | :--- |
| `test_v3_w1_events.py` | | | `.venv/bin/python -m pytest tests/test_v3_w1_events.py -v` (`backend/`) |
| `test_be3_sqlite.py` + `test_m02_architecture.py` | | | `.venv/bin/python -m pytest tests/test_be3_sqlite.py tests/test_m02_architecture.py -v` (`backend/`) |
| Full backend suite | | | `.venv/bin/python -m pytest -v` (`backend/`) |
| Boundary & whitespace | | | `git diff --check && git diff --name-only main...HEAD` (repo root) |

### Cross-Team Handoff Note

Add a short PR note confirming:
- Exact non-default ID prefixing convention (`f"{event_id}:"`) and `display_code` field (if exposed);
- Exact `missing_fields` string keys returned by `GET /api/v1/events` and `GET /api/v1/events/{event_id}`;
- Confirmation that `evt_default` + default `event_staff` are seeded automatically and `?event_id=` / `X-Event-Id` middleware is active;
- Post-merge cleanup note for `auth_compat.py` once `feat/v3-w1-accounts` merges.

## 6. Don't

- Do NOT modify `backend/app/repositories/port.py` or break any of the 15 `StoragePort` signatures.
- Do NOT edit `frontend/**`, `backend/app/domain/**`, `backend/app/config.py`, `backend/app/services/**`, `backend/app/v3_accounts/**`, `docs/**`, `backend/requirements.txt`, or `start.py`.
- Do NOT allow unassigned `organizer`/`coordinator` users to read or mutate another event's data or PII.
- Do NOT rebuild `shifts`/`volunteers` SQLite tables destructively (use idempotent `ALTER TABLE` + `event_id` prefixing).
- Do NOT weaken or delete assertions in existing test suites.

## 7. Delivery and Honest Handoff

1. **Pre-handoff checks:** `git diff --check` and `git status --short` (repo root), `.venv/bin/python -m pytest -v` (`backend/`).
2. **Honest reporting:** Paste verbatim command outputs into the verification table; list any unexecuted check under `NOT RUN` with the reason.
3. **Git / PR handoff:** Commit workstreams `0 -> 1 -> 2 -> 3 -> 4` to `feat/v3-w1-events`, push to `origin/feat/v3-w1-events`, and open a PR into `main`. **Do not merge your own PR**, even if all checks are green.
