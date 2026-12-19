# Task M2-BE-LIVE: Live Contour (Quick Swap, Event Log, Volunteer Self-Service, Walk-in, and Notifications)

> **Hard Guards (read before planning):**
> - **Responsibility boundary:** You own branch `feat/m2-be-live` inside `backend/app/m2_live/` (new package), `backend/app/routers/m2_live.py` (new file), `backend/tests/test_m2_live.py` (new file), plus minimal `# M2 Live`-delimited wiring in `backend/app/dependencies.py`, `backend/app/main.py`, and an additive section in `docs/api-contract.md`. Do NOT touch `frontend/**`, `backend/app/m2_organizer/**`, `backend/app/routers/m2_organizer.py`, `backend/app/repositories/sqlite_repo.py`, `backend/app/services/**`, `backend/app/domain/**`, `start.py`, `README.md`, or `backend/requirements.txt`.
> - **Cost / external API guard:** Zero paid external APIs, zero external email/SMS/Telegram gateways, zero external database servers, zero new pip packages. All notifications and audit records stay 100% offline in SQLite via Python 3.10+ stdlib `sqlite3`.
> - **Database & Windows file-lock safety:** Automated tests must never read or write `backend/data/event.db`. Always isolate `pytest` via `:memory:` or `tmp_path` and call `repo.close()` / context managers in tests so Windows file handles release cleanly.
> - **PII security invariant:** `GET /api/v1/shifts/{shift_id}/swap-candidates`, `POST /api/v1/shifts/{shift_id}/swap`, `GET /api/v1/notifications`, and `GET /api/v1/events/log` must physically omit `pii`, `email`, `phone`, `age`, and `is_minor` for every role (including `organizer` on `swap-candidates` and `notifications`). Never store email addresses, phone numbers, or ages inside `notifications.message` or `event_log` text payloads.

**Repository:** `NELL_DEV` (local monorepo, `origin` on GitHub)
**Baseline:** `main` at `b8f6e1a` (57 passing backend tests across 6 suites; PR #2 M1 backend integration merged)
**Status:** This contract specifies future work; it does not mean the work is implemented or tested.
**Target Branch:** `feat/m2-be-live` (branched from `main` at `b8f6e1a`)
**Parallel In-Flight Branches:** `feat/frontend` (owns `frontend/**`), `feat/m2-be-organizer` (owns `backend/app/m2_organizer/**`, `backend/app/routers/m2_organizer.py`, `backend/app/repositories/sqlite_repo.py`, `backend/app/services/{security,schedule_view,scheduler}.py`)

Read first: `docs/requirements.md`, `docs/ufd.md`, `docs/api-contract.md`, `docs/backend-contracts.md`, `backend/app/dependencies.py`, `backend/app/main.py`, `backend/app/errors.py`, `backend/app/domain/models.py`, `backend/app/domain/errors.py`, `backend/app/repositories/sqlite_repo.py`, `backend/app/services/scheduler.py`, `backend/app/services/parser/availability.py`, `backend/app/services/parser/normalizers.py`, `backend/tests/test_m02_architecture.py`.

---

## 1. Responsibility Boundary and Invariants

- **New files to create (owned):**
  - `backend/app/m2_live/__init__.py`
  - `backend/app/m2_live/errors.py` (subclasses of `DomainError` from `app.domain.errors`, so `backend/app/errors.py` serializes them with zero edits to `backend/app/domain/`)
  - `backend/app/m2_live/schemas.py` (Pydantic v2 request/response models for M2 live endpoints)
  - `backend/app/m2_live/store.py` (SQLite DDL & queries for `event_log` and `notifications`, plus atomic transaction operations reusing the injected `SQLiteRepository` `_conn`/`_lock`/`_transaction()`)
  - `backend/app/m2_live/service.py` (Quick Swap, open shifts, TOCTOU-safe signup/drop, availability updates, walk-in apply/withdraw, notification & event log queries)
  - `backend/app/routers/m2_live.py` (thin FastAPI router; zero imports from `app.repositories`)
  - `backend/tests/test_m2_live.py` (unit, TOCTOU concurrency, rollback, PII security, and HTTP integration tests)
- **Minimal additive wiring files (keep diff strictly scoped and marked with `# M2 Live` comments to prevent merge conflicts with `feat/m2-be-organizer`):**
  - `backend/app/dependencies.py` (instantiate and expose live M2 service getter)
  - `backend/app/main.py` (`app.include_router(m2_live.router, prefix=API_PREFIX)`)
  - `docs/api-contract.md` (append a single `## M2 Live Endpoints` section at the bottom; do not alter existing M0/M1 sections)
- **Untouched / single-owner paths (decision gate required before any edit):**
  - `frontend/**` (owned by `feat/frontend`)
  - `backend/app/m2_organizer/**`, `backend/app/routers/m2_organizer.py` (owned by `feat/m2-be-organizer`)
  - `backend/app/repositories/sqlite_repo.py`, `backend/app/repositories/port.py`, `backend/app/repositories/in_memory_repo.py`
  - `backend/app/services/**`, `backend/app/domain/**`, `backend/app/errors.py`
  - `backend/app/routers/auth.py`, `backend/app/routers/checkin.py`, `backend/app/routers/dev.py`, `backend/app/routers/imports.py`, `backend/app/routers/schedule.py`, `backend/app/routers/shifts.py`, `backend/app/routers/volunteers.py`
  - `backend/tests/test_m0_contract.py`, `backend/tests/test_m02_architecture.py`
  - `start.py`, `README.md`, `backend/requirements.txt`, `docs/requirements.md`, `docs/ufd.md`, `docs/backend-contracts.md`
- **Code and repo invariants:**
  - Enforce AST boundaries from `backend/tests/test_m02_architecture.py`: `backend/app/routers/m2_live.py` must never import `app.repositories.*`; modules in `backend/app/m2_live/` must never import `fastapi` or `starlette`.
  - All 15 frozen M0/M1 endpoints and all 57 existing pytest assertions remain green without modification.
  - **No hand-typed metrics:** every test count, race outcome, and check result in the handoff report must come verbatim from command output.
  - **Frozen stack:** Python 3.10+, FastAPI, Uvicorn, Pydantic v2, stdlib `sqlite3`. If running multiple agents locally, use separate git worktrees.
  - Commit in small logical steps (one commit per numbered workstream).

## 2. Goal, Grounding, and Settled Decisions

Implement the real-time operational contour (`REQ-M2-06` through `REQ-M2-10` and `REQ-M2-12` from `docs/requirements.md`) in an isolated `backend/app/m2_live/` package with zero edits to existing services or `sqlite_repo.py`. Coordinators and organizers gain atomic 1-click Quick Swap without PII leakage, volunteers gain self-signup, self-release, availability editing, and walk-in registration with contact deduplication, and SQLite records `event_log` plus offline in-app notifications.

### Baseline Snapshot

- **Current verified baseline (`main` @ `b8f6e1a`):** `57 passed` across 6 backend suites.
- **Known M1 gaps addressed here:**
  1. `GET /api/v1/shifts/{id}/candidates` is `organizer`-only and includes `pii`, so coordinators cannot pick swap replacements safely.
  2. No atomic server-side swap endpoint exists — client-side `DELETE + POST` risks leaving a shift empty on failure and loses `absent` history.
  3. Volunteers are strictly read-only (`GET /volunteer/my-schedule` only).
  4. No `event_log` or offline in-app notification feed exists.

### Settled Decisions (Do Not Re-Research)

- **Do NOT build `POST /api/v1/checkin/qr`:** Offline QR check-in (`volcheck:v1:<volunteer_id>` -> existing `PUT .../checkin`) is already handled client-side on `feat/frontend`.
- **Keep original `GET /api/v1/shifts/{id}/candidates` untouched:** Add a separate `GET /api/v1/shifts/{shift_id}/swap-candidates` route for both `organizer` and `coordinator` that strictly omits `pii`.
- **No external notification channels:** All alerts live in the local SQLite `notifications` table.
- **Reuse existing parser utilities:** Reuse `app.services.parser.normalizers` (email/phone normalization) and `app.services.parser.availability` (parsing `availability_raw`) instead of writing a second normalizer or parser.
- **Defensive compatibility with `feat/m2-be-organizer`:** Because both branches run in parallel without touching `sqlite_repo.py` from here, detect optional columns (`archived`, `source`, `availability_source`) via `PRAGMA table_info(...)` once at store initialization so `feat/m2-be-live` behaves identically both before and after `feat/m2-be-organizer` merges.

## 3. Ordered Workstreams

Execute in strict order: `0 -> 1 -> 2 -> 3 -> 4`. Commit after each numbered workstream.

### Parallel Decoupling

- Exclusively own SQLite tables `event_log` and `notifications` inside `backend/app/m2_live/store.py` (`CREATE TABLE IF NOT EXISTS`).
- Inject the singleton `SQLiteRepository` into `M2LiveStore` via `backend/app/dependencies.py` and run every atomic read-check-write inside `repo._transaction()` (shared WAL connection and `RLock`).
- Do not edit `backend/app/repositories/sqlite_repo.py` or create `import_previews`.

### 0. Store Schema and Atomic Transaction Helper

- **New files to create:** `backend/app/m2_live/__init__.py`, `backend/app/m2_live/errors.py`, `backend/app/m2_live/store.py`, `backend/app/m2_live/schemas.py`.
- **Tables created idempotently in `m2_live/store.py`:**
  - `event_log`: `id INTEGER PRIMARY KEY AUTOINCREMENT`, `event_type TEXT NOT NULL`, `shift_id TEXT`, `actor_role TEXT`, `actor_id TEXT`, `subject_volunteer_id TEXT`, `related_volunteer_id TEXT`, `summary TEXT NOT NULL`, `metadata_json TEXT NOT NULL DEFAULT '{}'`, `created_at TEXT NOT NULL`. Index on `(created_at DESC)` and `(shift_id)`.
  - `notifications`: `id INTEGER PRIMARY KEY AUTOINCREMENT`, `recipient_role TEXT NOT NULL`, `recipient_volunteer_id TEXT`, `event_log_id INTEGER REFERENCES event_log(id) ON DELETE SET NULL`, `title TEXT NOT NULL`, `message TEXT NOT NULL`, `is_read INTEGER NOT NULL DEFAULT 0`, `created_at TEXT NOT NULL`. Index on `(recipient_role, recipient_volunteer_id, is_read, created_at DESC)`.
- **PII sanitizer check:** `summary`, `title`, `message`, and `metadata_json` contain only IDs, full names, shift IDs, post names, times, and reasons (no email, phone, or age).

### 1. Quick Swap and PII-Free Swap Candidates (`REQ-M2-06`)

- **Endpoints in `backend/app/routers/m2_live.py` (new file to create):**
  - `GET /api/v1/shifts/{shift_id}/swap-candidates` (`organizer`, `coordinator`): return `{ shift_id, items }` of non-archived volunteers who are not already assigned to `shift_id`, cover `shift_id` via at least one `availability_slot`, and have no overlapping shift assignment on the same day. Sort by `(not matches_preferred_post, current_shifts_count, id)`. Fields per item: `id`, `full_name`, `preferred_post`, `matches_preferred_post`, `current_shifts_count`. Physically omit `pii`, `email`, `phone`, `age`, and `is_minor` for both roles.
  - `POST /api/v1/shifts/{shift_id}/swap` (`organizer`, `coordinator`, body `{ out_volunteer_id, in_volunteer_id, reason? }`): execute inside one `repo._transaction()` under `RLock`:
    1. Validate shift exists (`404 SHIFT_NOT_FOUND`), `out_volunteer_id` is assigned (`404 ASSIGNMENT_NOT_FOUND`), `in_volunteer_id` exists and is not archived (`404 VOLUNTEER_NOT_FOUND`).
    2. Validate `in_volunteer_id` is not already assigned (`409 ALREADY_ASSIGNED`), covers the shift (`422 NOT_AVAILABLE`), and has no overlapping assignment (`409 SHIFT_OVERLAP`).
    3. Record the outgoing volunteer's prior `checkin_status` (for example `absent`) and reason in `event_log` (`event_type = "quick_swap"`), delete `out_volunteer_id` assignment, insert `in_volunteer_id` assignment (`checkin_status = 'pending'`, `late_minutes = 0`, `worked_hours = 0.0`), and enqueue PII-free notifications for `organizer`, `out_volunteer_id`, and `in_volunteer_id`.
    4. Any failure rolls back the entire transaction so the outgoing volunteer stays assigned.
    5. Return `{ shift_id, removed_volunteer_id, assigned_volunteer_id, assigned_volunteer_name, shift_coverage, event_log_id }`.

### 2. Volunteer Self-Signup and Self-Release (`REQ-M2-07`, `REQ-M2-08`)

- **Endpoints in `backend/app/routers/m2_live.py` (`volunteer` role, using authenticated `user.volunteer_id`):**
  - `GET /api/v1/volunteer/open-shifts`: return shifts where `assigned_count < max_volunteers`, volunteer is not already assigned, at least one `availability_slot` covers the shift, and no assigned shift overlaps it. Sort uncovered shifts first, then `(day, start_time, id)`. Include coverage fields (`assigned_count`, `min_volunteers`, `max_volunteers`, `is_uncovered`, `coverage_status`, `coverage_percent`).
  - `POST /api/v1/volunteer/shifts/{shift_id}/signup` (`201`): inside one `repo._transaction()` under `RLock`, re-check shift exists (`404`), not already assigned (`409 ALREADY_ASSIGNED`), `assigned_count < max_volunteers` (`409 SHIFT_FULL`), availability covers shift (`422 NOT_AVAILABLE`), and no overlapping shift (`409 SHIFT_OVERLAP`). Insert `pending` assignment, write `event_log` (`"volunteer_signup"`), and create organizer notification (no PII).
  - `POST /api/v1/volunteer/shifts/{shift_id}/drop` (`200`, body `{ reason?: string }`): inside one `repo._transaction()` under `RLock`, validate assignment exists (`404 ASSIGNMENT_NOT_FOUND`). If `checkin_status != 'pending'`, reject with `409 CHECKIN_LOCKED` (cannot release an already checked-in shift). Delete assignment, recompute coverage, write `event_log` (`"volunteer_drop"`), and create organizer notification (highlighting whether the shift became `uncovered`).

### 3. Availability Self-Update and Walk-in Registration / Withdrawal (`REQ-M2-09`, `REQ-M2-10`)

- **Endpoints in `backend/app/routers/m2_live.py`:**
  - `PUT /api/v1/volunteer/me/availability` (`volunteer`, body `{ availability_slots: [{ day, start_time, end_time }] }`): validate each slot (`start_time < end_time`, valid `DayCode`, max `28` slots). Inside one `repo._transaction()` under `RLock`, check every currently assigned non-archived shift for `user.volunteer_id`: if any shift is not covered by the new slots, reject with `409 ACTIVE_SHIFT_CONFLICT` including `details.conflicting_shift_ids`. Otherwise replace `availability_slots` atomically, update `availability_status='valid'` (or `'empty'` when list is empty and no shifts assigned), set `availability_source='manual'` when that column exists, and record `event_log` (`"availability_updated"`).
  - `POST /api/v1/volunteers/apply` (Public, body `{ full_name, email?, phone?, age?, preferred_post?, availability_slots?, availability_raw?, notes? }`):
    - Normalize `email` and `phone` via `app.services.parser.normalizers`; if `availability_slots` is omitted and `availability_raw` is provided, parse via `app.services.parser.availability` against current event days (fallback `sat`, `sun`).
    - Reject blank `full_name` (`422 VALIDATION_ERROR`).
    - Inside one `repo._transaction()` under `RLock`, search existing non-archived volunteers for an exact normalized `email` or `phone` match (**Claimable Profile**). If matched (`1` profile), attach/enrich missing contact fields and notes without duplicating the row (`claimed_existing = true`); if `> 1` profiles match, reject with `409 AMBIGUOUS_CONTACT` (without disclosing emails/phones); otherwise create a new volunteer row with unique `id` (setting `source='walk_in'` when column exists, `claimed_existing = false`).
    - Issue a fresh session token (`Role.VOLUNTEER`, bound to `volunteer_id`) via `sessions` table, record `event_log` (`"walk_in_applied"` or `"profile_claimed"`), and create organizer notification containing only `full_name` and `volunteer_id` (zero email/phone/age).
    - Return `201 { token, user, volunteer_id, claimed_existing }`.
  - `DELETE /api/v1/volunteer/me/application` (`volunteer`): inside one `repo._transaction()` under `RLock`, reject with `409 HAS_CHECKINS` if any assignment for `user.volunteer_id` has `checkin_status != 'pending'`. Otherwise delete pending assignments, delete (or archive if `archived` column exists) the volunteer record, delete active sessions for that volunteer, record `event_log` (`"application_withdrawn"`), and notify organizer (no PII).

### 4. Offline In-App Notifications and Event Log API (`REQ-M2-12`)

- **Endpoints in `backend/app/routers/m2_live.py`:**
  - `GET /api/v1/notifications` (`organizer`, `coordinator`, `volunteer`; query `unread_only: bool = false`, `limit: int = 50` capped at `100`): return `{ unread_count, items }` scoped strictly to the actor:
    - `organizer`: `recipient_role == 'organizer'`
    - `coordinator`: `recipient_role == 'coordinator'`
    - `volunteer`: `recipient_role == 'volunteer' AND recipient_volunteer_id == user.volunteer_id`
  - `POST /api/v1/notifications/{notification_id}/read` (`organizer`, `coordinator`, `volunteer`): mark read only if the notification belongs to the actor's scope; foreign or unknown ID returns `404 NOT_FOUND` (no existence leak).
  - `POST /api/v1/notifications/read-all` (`organizer`, `coordinator`, `volunteer`): mark all unread notifications inside the actor's scope as read; return `{ updated_count }`.
  - `GET /api/v1/events/log` (`organizer` only; query `event_type?`, `shift_id?`, `limit: int = 100` capped at `200`): return chronological `event_log` entries (newest first), strictly without raw PII values.

### API / Consumer Sync

- Append all new endpoints, request/response shapes, and error codes (`CHECKIN_LOCKED`, `ACTIVE_SHIFT_CONFLICT`, `HAS_CHECKINS`, `AMBIGUOUS_CONTACT`) under `## M2 Live Endpoints` at the bottom of `docs/api-contract.md` in the same PR.

## 4. Targets and Stop-Gates

- **Non-regression floor:** All `57` existing M1 backend tests pass without modifying `test_m0_contract.py` or `test_m02_architecture.py`.
- **Concurrency invariant:** Under 8 concurrent threads competing for 1 remaining slot (`max_volunteers`), exactly `1` signup succeeds (`201`) and all `7` losing threads receive `409 SHIFT_FULL` with zero `sqlite3.OperationalError: database is locked` exceptions.
- **PII leak count:** `0` occurrences of `pii`, `@`, `+373`, `"age"`, or `"is_minor"` in `swap-candidates`, `swap`, `notifications`, and `events/log` responses.
- **Stop-gates (mandatory):**
  - If an edit seems required in `backend/app/repositories/sqlite_repo.py`, `backend/app/domain/**`, or `backend/app/services/**`, stop at a decision gate instead of creating a conflict with `feat/m2-be-organizer`.
  - If any subtask stalls for more than 30 minutes, stop and present measured options.

## 5. Verification, Negative Tests, and Evidence

Run all test commands from working directory `backend/` (`.venv/bin/python -m pytest -v` on Linux/macOS, `.venv\Scripts\python -m pytest -v` on Windows):

1. **New test suite `backend/tests/test_m2_live.py` (new file to create):**
   - **Quick Swap & rollback:** `swap-candidates` accessible to `coordinator` and `organizer` and physically omits `pii`/`email`/`phone`/`age`/`is_minor` for both; successful `swap` removes outgoing volunteer, assigns incoming volunteer, logs outgoing `absent` status in `event_log`, and creates notifications; failed `swap` (`409 SHIFT_OVERLAP` or `422 NOT_AVAILABLE`) rolls back completely leaving outgoing volunteer assigned.
   - **TOCTOU race test (file-backed SQLite in `tmp_path`):** create a shift with `1` open seat and `8` eligible volunteers; submit 8 parallel `signup` calls via `concurrent.futures.ThreadPoolExecutor(max_workers=8)`; verify exactly `1` HTTP `201`, `7` HTTP `409 SHIFT_FULL`, `assigned_count == max_volunteers`, and zero SQLite lock errors.
   - **Drop & availability guards:** `drop` succeeds on `pending` assignment, returns `409 CHECKIN_LOCKED` on `present`/`late`/`absent`; `PUT /volunteer/me/availability` returns `409 ACTIVE_SHIFT_CONFLICT` with `conflicting_shift_ids` when removing a slot covering an active shift and succeeds when adding windows or preserving covered shifts.
   - **Walk-in & withdrawal:** `POST /api/v1/volunteers/apply` creates a new volunteer and returns a working session token; re-applying with an existing normalized email or phone claims that profile (`claimed_existing=true`) instead of creating a duplicate; `DELETE /volunteer/me/application` returns `409 HAS_CHECKINS` after check-in and succeeds with session invalidation before check-in.
   - **Notifications & isolation (IDOR):** volunteer A cannot mark volunteer B's notification read (`404`); `coordinator` gets `403` on `GET /api/v1/events/log`; notification text and `event_log` summary contain zero email/phone/age strings.
   - **Defensive column check:** confirm the suite passes both on baseline M1 schema (without `archived`/`source`/`availability_source`) and when those columns exist (matching `feat/m2-be-organizer`).
2. **Full regression suite:** all 6 existing suites + `test_m2_live.py` green, including AST checks in `test_m02_architecture.py`.

### Verification Evidence (PR Description / Handoff Summary — Script Output Only)

| Suite / Check | Result | Count / Metric | Evidence Command (CWD) |
| :--- | :--- | :--- | :--- |
| Existing 6 M1 suites | Pass/Fail | verbatim pytest summary | `.venv/bin/python -m pytest tests/test_m0_contract.py tests/test_m02_architecture.py tests/test_be1_parser.py tests/test_be2_scheduler.py tests/test_be3_sqlite.py tests/test_m1_backend_e2e.py -v` (`backend/`) |
| `test_m2_live.py` | Pass/Fail | verbatim pytest summary | `.venv/bin/python -m pytest tests/test_m2_live.py -v` (`backend/`) |
| TOCTOU 8-thread race | Pass/Fail | `1 x 201, 7 x 409` expected | included in `test_m2_live.py` (`backend/`) |
| Boundary check | Pass/Fail | empty output expected | `git diff --name-only main...HEAD -- frontend/ backend/app/repositories/ backend/app/services/ backend/app/m2_organizer/` (repo root) |
| `git diff --check` | Pass/Fail | empty output expected | `git diff --check` (repo root) |

### Cross-Team Handoff Note (for `feat/m2-be-organizer` and `feat/m2-fe-upgrade`)

Include a concise copy-pasteable note in the PR description listing: `event_log` and `notifications` table schemas, all new endpoint paths with role access and error codes, and confirmation that `swap-candidates` and `notifications` never return PII.

## 6. Don't

- Do NOT modify `frontend/**`, `backend/app/m2_organizer/**`, `backend/app/routers/m2_organizer.py`, `backend/app/repositories/sqlite_repo.py`, `backend/app/services/**`, `backend/app/domain/**`, `backend/tests/test_m0_contract.py`, `backend/tests/test_m02_architecture.py`, `start.py`, `README.md`, or `backend/requirements.txt`.
- Do NOT implement `POST /api/v1/checkin/qr` (QR check-in already runs client-side on `feat/frontend`).
- Do NOT modify `GET /api/v1/shifts/{id}/candidates` (use the dedicated `swap-candidates` endpoint instead).
- Do NOT write email addresses, phone numbers, or ages into `event_log`, `notifications`, or `swap-candidates`.
- Do NOT add external notification services or new pip dependencies.
- Do NOT commit `backend/data/*.db*`, `qa_verification/`, or external CSV files.

## 7. Delivery and Honest Handoff

1. **Pre-handoff checks:**
   - From repo root: `git diff --check` and `git status --short` (confirm `backend/data/event.db` is absent/untracked-ignored).
   - From `backend/`: `.venv/bin/python -m pytest -v` (or `.venv\Scripts\python -m pytest -v` on Windows).
2. **Honest reporting:** Paste verbatim command outputs into the verification table. List every unexecuted check explicitly under `NOT RUN` with the exact reason.
3. **Git / PR handoff:** Commit logical workstreams (`0 -> 1 -> 2 -> 3 -> 4`) to `feat/m2-be-live`, push to `origin/feat/m2-be-live`, and open a PR into `main` with the verification table and Cross-Team Handoff Note. **Do not merge your own PR**, even if all checks are green.
