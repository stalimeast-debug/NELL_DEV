# Task V3-W3-SWAP-PUZZLE: Peer-to-Peer Shift Swap Board and Daily Route Puzzle (LinkedIn Zip-Style)

> **Hard Guards (read before planning):**
> - **Responsibility boundary:** You own `backend/app/v3_community/`, `backend/app/routers/v3_community.py`, `backend/tests/test_v3_w3_swap_puzzle.py`, and the `# V3 W3 Community` additive wiring block in `backend/app/dependencies.py` and `backend/app/main.py`. Do NOT edit `frontend/**`, `backend/app/v3_maps_profiles/**`, `backend/app/routers/v3_maps_profiles.py`, `backend/app/domain/**`, `backend/app/repositories/**`, `backend/app/services/**`, `backend/app/m2_organizer/**`, `backend/app/m2_live/**`, `backend/app/v3_accounts/**`, `backend/app/v3_events/**`, `backend/app/v3_governance/**`, `backend/app/v3_trainings/**`, any existing router, any existing test file, `backend/requirements.txt`, `docs/**`, or `start.py`.
> - **Zero paid external APIs or new packages:** Everything runs 100% offline using Python 3.10+ stdlib (`sqlite3`, `random`, `hashlib`, `datetime`, `json`) and existing `backend/requirements.txt`.
> - **Atomicity & zero PII barriers:** `POST /api/v1/volunteer/swap-requests/{request_id}/accept` MUST execute inside a single SQLite transaction under `RLock` (`BEGIN IMMEDIATE` + `SAVEPOINT`), checking `status == "open"` (`409 SWAP_REQUEST_CLOSED`) before delegating the assignment swap to `M2LiveService.swap_volunteer`. All swap board responses, notifications, and puzzle responses MUST contain **zero volunteer `pii`, `email`, `phone`, `age`, or `is_minor`**.
> - **Database & Windows file-lock safety:** Automated tests (`pytest`) must never read or write `backend/data/event.db`. Always close `SQLiteRepository` connections cleanly in tests.

**Repository:** `NELL_DEV` (local monorepo, `origin` on GitHub)
**Baseline:** `main @ ccff2f3` (V3 Waves 1–2 merged + demo dossier fix; `99 passed, 1 warning` backend pytest; frontend `tsc --noEmit` & `npm run build` green)
**Status:** This contract specifies future work; it does not mean the work is implemented or tested.
**Owner / Branch:** Person 2 (Backend B) | `feat/v3-w3-swap-puzzle`
**Parallel In-Flight Branches:** `feat/v3-w3-maps-profiles` (Person 1 — Backend A) and `feat/v3-w3-frontend` (Person 3 — Frontend)

Read first: `docs/api-contract.md` (`## V3 Platform Endpoints` — Wave 3 Swap Board & Daily Puzzle + Conventions), `docs/backend-contracts.md` (Sections 2.1, 2.2 `SwapBoardPort`, 2.3, 3.4, 4), `docs/requirements.md` (`REQ-V3-11`, `REQ-V3-12`), `docs/ufd.md` (`UC-27`, `UC-28`), `backend/app/m2_live/service.py` (`swap_volunteer`), `backend/app/m2_live/store.py`, `backend/app/m2_live/errors.py`, `backend/app/v3_events/middleware.py`, `backend/app/dependencies.py`, `backend/app/main.py`, `backend/tests/test_m2_live.py`, `backend/tests/test_m02_architecture.py`.

---

## 1. Responsibility Boundary and Invariants

- **Owned paths (you may edit or create):**
  - `backend/app/dependencies.py` (additive `# V3 W3 Community` wiring block ONLY: `_v3_community_store`, `_v3_community_service`, `get_v3_community_service()`)
  - `backend/app/main.py` (additive `# V3 W3 Community` router registration ONLY)
  - **New files to create:**
    - `backend/app/v3_community/__init__.py`
    - `backend/app/v3_community/errors.py`
    - `backend/app/v3_community/schemas.py`
    - `backend/app/v3_community/store.py`
    - `backend/app/v3_community/service.py`
    - `backend/app/routers/v3_community.py`
    - `backend/tests/test_v3_w3_swap_puzzle.py`
- **Untouched / single-owner paths (decision gate required before any edit):**
  - `frontend/**` (owned by `feat/v3-w3-frontend`)
  - `backend/app/v3_maps_profiles/**`, `backend/app/routers/v3_maps_profiles.py` (owned by `feat/v3-w3-maps-profiles`)
  - `backend/app/domain/**`, `backend/app/repositories/**`, `backend/app/services/**` (`StoragePort` 15 signatures stay unchanged)
  - `backend/app/m2_organizer/**`, `backend/app/m2_live/**`, `backend/app/v3_accounts/**`, `backend/app/v3_events/**`, `backend/app/v3_governance/**`, `backend/app/v3_trainings/**`
  - All existing routers (`auth.py`, `checkin.py`, `dev.py`, `imports.py`, `m2_live.py`, `m2_organizer.py`, `schedule.py`, `shifts.py`, `v3_accounts.py`, `v3_events.py`, `v3_governance.py`, `v3_trainings.py`, `volunteers.py`)
  - All existing test files, `backend/requirements.txt`, `docs/**`, `start.py`
- **Code and repo invariants:**
  - All backend tests remain green from CWD `backend/`: `.venv/bin/python -m pytest -v`.
  - **AST architectural rules:** `backend/app/domain/` stays pure stdlib; `backend/app/v3_community/` contains zero `fastapi`/`starlette` imports; `backend/app/routers/v3_community.py` contains zero `app.repositories` imports.
  - **Reuse existing error classes (Rule 4 of `docs/backend-contracts.md`):** define ONLY `SwapRequestNotFoundError`, `SwapRequestExistsError`, and `SwapRequestClosedError` in `v3_community/errors.py`; reuse `DomainError`, `ForbiddenError`, `ValidationDomainError`, `ShiftNotFoundError`, `AssignmentNotFoundError`, `VolunteerNotFoundError`, `AlreadyAssignedError`, `ShiftOverlapError`, and `NotAvailableError` from `app.domain.errors`, and `CheckinLockedError` from `app.m2_live.errors`.
  - **Optional string nullability (Rule 6 of `docs/backend-contracts.md`):** `SwapRequestCreate.reason` accepts `Optional[str] = None` (and empty body on `POST /volunteer/shifts/{shift_id}/swap-request`).
  - **No hand-typed metrics:** every test count and command outcome in the PR summary comes verbatim from command output.
  - **Frozen stack:** Python 3.10+, FastAPI, Pydantic v2, stdlib `sqlite3`. Use separate git worktrees if running parallel local agents.
  - Commit in small logical steps (one commit per numbered workstream).

## 2. Goal, Grounding, and Settled Decisions

Implement V3 Wave 3 Peer-to-Peer Shift Swap Board (`REQ-V3-11`) — layered directly atop the existing atomic `M2LiveService.swap_volunteer` transaction — and the deterministic daily `5x5` route puzzle (`REQ-V3-12`, LinkedIn Zip-style) with idempotent completion tracking.

### Baseline Snapshot

- `main @ ccff2f3`: `99 passed, 1 warning` across all 12 backend pytest suites; `backend/app/v3_events/middleware.py` already exempts `/api/v1/community/` globally and scopes `/api/v1/volunteer/*` routes to active `event_id`.
- `M2LiveService.swap_volunteer(shift_id=..., out_volunteer_id=..., in_volunteer_id=..., reason=..., actor=...)` already runs inside `with self._store.transaction():` (nested `SAVEPOINT`-safe under `SQLiteRepository._transaction()`), checks `AlreadyAssignedError`, `NotAvailableError`, and `ShiftOverlapError`, writes `event_log`, and emits notifications to `organizer`, `out_volunteer_id`, and `in_volunteer_id`.

### Settled Decisions (Do Not Re-Research)

- **Reuse `M2LiveService.swap_volunteer` inside one transaction:** Do NOT duplicate overlap/availability/coverage logic inside `v3_community`. Call `self._live_service.swap_volunteer(...)` inside `with self._store.transaction(), use_event_id(req["event_id"]):` so `SAVEPOINT` rolls back both the swap and status transition together on any conflict.
- **Race safety via `BEGIN IMMEDIATE` + partial unique index:** Enforce at most one `"open"` swap request per `(event_id, shift_id, out_volunteer_id)` via a SQLite partial unique index `WHERE status = 'open'`, and verify `status == "open"` inside the transaction on both `accept` and `cancel`.
- **Deterministic solvable `5x5` daily puzzle:** Construct a guaranteed Hamiltonian path over all 25 cells of the `5x5` grid seeded by SHA-256 of `puzzle_date`, then select `6` ordered waypoints (always starting at path index `0` and ending at path index `24`). Never emit unsolvable random waypoint placements.
- **Exact `shift_coverage` shape on accept:** Return the exact `coverage_to_dict` structure (`assigned_count`, `coverage_status`, `is_uncovered`, `coverage_percent`) produced by `M2LiveService.swap_volunteer`, matching `docs/api-contract.md`.

## 3. Ordered Workstreams

Execute in strict order: `0 -> 1 -> 2 -> 3`. Commit after each numbered workstream.

### 0. Errors, Schemas & Tables (`swap_requests`, `puzzle_completions`)

- Create `backend/app/v3_community/__init__.py` and `backend/app/v3_community/errors.py`:
  - `SwapRequestNotFoundError(DomainError)` -> `code = "SWAP_REQUEST_NOT_FOUND"`, `http_status = 404`
  - `SwapRequestExistsError(DomainError)` -> `code = "SWAP_REQUEST_EXISTS"`, `http_status = 409`
  - `SwapRequestClosedError(DomainError)` -> `code = "SWAP_REQUEST_CLOSED"`, `http_status = 409`
- Create `backend/app/v3_community/schemas.py` (Pydantic v2, zero `fastapi`/`starlette` imports):
  - `SwapRequestCreate`: `reason: Optional[str] = None`
  - `PuzzleCompleteRequest`: `puzzle_date: str`, `moves_count: int`, `duration_sec: int`
- Create `backend/app/v3_community/store.py` (sharing `SQLiteRepository._conn`, `_lock`, `_transaction()`, zero `fastapi`/`starlette` imports):
  - Idempotently create `swap_requests`:
    - `id INTEGER PRIMARY KEY AUTOINCREMENT`
    - `event_id TEXT NOT NULL`
    - `shift_id TEXT NOT NULL`
    - `out_volunteer_id TEXT NOT NULL`
    - `reason TEXT`
    - `status TEXT NOT NULL DEFAULT 'open'`
    - `accepted_by_volunteer_id TEXT`
    - `event_log_id INTEGER`
    - `created_at TEXT NOT NULL`
    - `resolved_at TEXT`
    - Index `idx_swap_requests_event_status ON swap_requests(event_id, status, created_at DESC)`
    - Partial unique index `idx_swap_requests_open_unique ON swap_requests(event_id, shift_id, out_volunteer_id) WHERE status = 'open'`
  - Idempotently create `puzzle_completions`:
    - `account_id TEXT NOT NULL`
    - `puzzle_date TEXT NOT NULL`
    - `moves_count INTEGER NOT NULL`
    - `duration_sec INTEGER NOT NULL`
    - `completed_at TEXT NOT NULL`
    - `PRIMARY KEY (account_id, puzzle_date)`
  - Implement helper `resolve_caller_volunteer_in_event(event_id, *, volunteer_id, account_ids)` returning the matching volunteer row ID in `event_id` (checking `volunteers.account_id` first, then `volunteer_id` scoped to `event_id`).

### 1. Peer-to-Peer Shift Swap Board Service and Endpoints

- Implement in `backend/app/v3_community/service.py` and expose via `backend/app/routers/v3_community.py` (zero `app.repositories` imports):
  - `GET /api/v1/volunteer/swap-requests` (`volunteer`, `200`, optional `?event_id=` defaulting to `get_active_event_id()`): list all `status == "open"` requests in `event_id` joined with `shifts` (`day`, `start_time`, `end_time`, `post_name`) and outgoing volunteer `full_name` (strictly zero PII). Compute `is_mine = (out_volunteer_id == caller_vol_id_in_event)`. Return `{ total, items: [{ id, event_id, shift_id, shift_day, start_time, end_time, post_name, out_volunteer_id, out_volunteer_name, reason, status: "open", is_mine, created_at }] }`.
  - `POST /api/v1/volunteer/shifts/{shift_id}/swap-request` (`volunteer`, `201`): optional body `{ reason?: string | null }` (allow omitted body via `Body(default=None)`). Inside `_transaction()` under `RLock`:
    1. Resolve caller's volunteer row in active `event_id` (`404 VOLUNTEER_NOT_FOUND`).
    2. Resolve `shift` in active `event_id` (`404 SHIFT_NOT_FOUND`).
    3. Verify caller has an assignment on that shift (`404 ASSIGNMENT_NOT_FOUND`).
    4. Require `assignment.checkin_status == "pending"` (else `409 CHECKIN_LOCKED`).
    5. Verify no existing `"open"` request for `(event_id, shift_id, out_volunteer_id)` (else `409 SWAP_REQUEST_EXISTS`).
    6. Strip `reason` (`None` when blank; max `300` chars else `422 VALIDATION_ERROR`), insert `swap_requests` row, and emit PII-free `category="swap"` notifications with `shift_id` to both `organizer` and `coordinator` via `M2LiveStore.insert_notification`.
    7. Return `{ id, event_id, shift_id, out_volunteer_id, reason, status: "open", created_at }`.
  - `DELETE /api/v1/volunteer/swap-requests/{request_id}` (`volunteer`, `200`): inside `_transaction()`:
    1. Load request (`404 SWAP_REQUEST_NOT_FOUND`).
    2. Verify caller owns `out_volunteer_id` in `request.event_id` (else `403 FORBIDDEN`).
    3. Require `status == "open"` (else `409 SWAP_REQUEST_CLOSED`).
    4. Update `status = "cancelled"`, `resolved_at = utc_now`.
    5. Return `{ id, status: "cancelled", resolved_at }`.
  - `POST /api/v1/volunteer/swap-requests/{request_id}/accept` (`volunteer`, `200`): inside ONE `with self._store.transaction():` under `RLock`:
    1. Load request (`404 SWAP_REQUEST_NOT_FOUND`).
    2. Require `status == "open"` (else `409 SWAP_REQUEST_CLOSED`).
    3. Resolve caller's volunteer row in `request.event_id` (`404 VOLUNTEER_NOT_FOUND`).
    4. If `req["out_volunteer_id"] == caller_vol_id`, raise `AlreadyAssignedError` (`409 ALREADY_ASSIGNED`).
    5. Execute `M2LiveService.swap_volunteer(...)` inside `with use_event_id(request.event_id):` passing `actor=UserContext(id=caller.user_id, display_name=caller.display_name, role=Role.VOLUNTEER, volunteer_id=caller_vol_id, account_id=caller.account_id)`.
    6. Emit one PII-free `category="swap"` notification to `coordinator` for `request.event_id` (`M2LiveService.swap_volunteer` already notifies `organizer`, `out_volunteer_id`, and `in_volunteer_id`).
    7. Update `swap_requests` to `status = "accepted"`, `accepted_by_volunteer_id = caller_vol_id`, `event_log_id = swap_res["event_log_id"]`, `resolved_at = utc_now`.
    8. Return `{ request_id, status: "accepted", shift_id, removed_volunteer_id, assigned_volunteer_id, assigned_volunteer_name, shift_coverage, event_log_id }`.

### 2. Deterministic Daily Route Puzzle Service and Endpoints

- Implement deterministic `5x5` Hamiltonian path generator in `backend/app/v3_community/service.py` (stdlib `hashlib` + `random.Random(seed)`):
  - Seed integer from `sha256(puzzle_date.encode("utf-8")).digest()`.
  - Start from a base snake path visiting all 25 cells `(0..4, 0..4)` and deterministically apply random symmetry transforms (horizontal flip, vertical flip, transpose, 90-degree rotations) so every generated path is strictly orthogonal, simple, and covers all 25 cells.
  - Pick 6 ordered indices `[0, 5, 10, 14, 19, 24]` with labels `("Registration", "Info Desk", "Stage", "Water Point", "First Aid", "Logistics")` to form `waypoints: [{ order: 1..6, row, col, label }]`.
- Expose via `backend/app/routers/v3_community.py`:
  - `GET /api/v1/community/daily-puzzle` (`volunteer`, `200`): use today's UTC date `datetime.now(timezone.utc).date().isoformat()`. Look up caller's `puzzle_completions` row keyed by `(caller.account_id or caller.user_id, puzzle_date)`. Return `{ puzzle_date, size: 5, waypoints, completed, best_moves, best_duration_sec }`.
  - `POST /api/v1/community/daily-puzzle/complete` (`volunteer`, `200`): validate `puzzle_date` parses with `date.fromisoformat`, `moves_count >= 1`, `duration_sec >= 0` (else `422 VALIDATION_ERROR`). Idempotently upsert `puzzle_completions` keeping `MIN(moves_count)` and `MIN(duration_sec)` on repeat submissions. Return `{ puzzle_date, completed: true, moves_count, duration_sec, completed_at }` (returning the persisted best `moves_count` and `duration_sec`).
- Wire `# V3 W3 Community` block in `backend/app/dependencies.py` and include `v3_community.router` in `backend/app/main.py`.

### 3. Tests (`backend/tests/test_v3_w3_swap_puzzle.py`)

- **New file to create:** `backend/tests/test_v3_w3_swap_puzzle.py` (isolated `tmp_path` SQLite DB, closing repo cleanly) covering:
  - **Swap Board happy path:** volunteer A opens request (`201`, supports empty body and `reason: null`), `GET /volunteer/swap-requests` shows `is_mine=True` for A and `is_mine=False` for B with zero PII (`@`, `+373` absent), volunteer B accepts (`200`, returns exact `shift_coverage` keys + `event_log_id`), assignment transfers atomically from A to B, and `organizer`, `coordinator`, A, and B all receive PII-free notifications.
  - **Swap Board negative paths:** duplicate open request -> `409 SWAP_REQUEST_EXISTS`; checked-in shift -> `409 CHECKIN_LOCKED`; foreign cancel -> `403 FORBIDDEN`; cancel already accepted/cancelled -> `409 SWAP_REQUEST_CLOSED`; self-accept -> `409 ALREADY_ASSIGNED`; unavailable volunteer B -> `422 NOT_AVAILABLE`; overlapping shift -> `409 SHIFT_OVERLAP`; missing ID -> `404 SWAP_REQUEST_NOT_FOUND`.
  - **Concurrent accept race:** two threads (`ThreadPoolExecutor(max_workers=2)`) calling `accept` on the same open request simultaneously -> strictly 1 succeeds (`200`) and 1 fails (`409 SWAP_REQUEST_CLOSED`), leaving exactly 1 assignment on the shift and `status == "accepted"`.
  - **Daily puzzle:** repeat `GET /community/daily-puzzle` returns identical `size == 5` and 6 unique waypoints in `0..4` with `order == [1..6]`; `POST /complete` records `completed: true`, repeat submission with worse moves keeps best (`MIN`) `moves_count` and `duration_sec`; invalid date or `moves_count <= 0` returns `422 VALIDATION_ERROR`; `organizer`, `coordinator`, and `admin` get `403 FORBIDDEN`.
  - **AST purity test:** zero `fastapi`/`starlette` imports in `backend/app/v3_community/`; zero `app.repositories` imports in `backend/app/routers/v3_community.py`.

### Parallel Decoupling

- `feat/v3-w3-maps-profiles` owns `backend/app/v3_maps_profiles/` and `backend/app/routers/v3_maps_profiles.py` (zero shared tables or services).
- Only `backend/app/dependencies.py` and `backend/app/main.py` are shared additive merge seams (`# V3 W3 Maps & Profiles` vs `# V3 W3 Community`).
- `feat/v3-w3-frontend` calls exact routes and response shapes from `docs/api-contract.md` (`## V3 Platform Endpoints` — Wave 3).

## 4. Targets and Stop-Gates

- **Non-regression floor:** 100% pass across all 12 existing suites (`99 passed`, including `test_m2_live.py` unmodified) plus new `test_v3_w3_swap_puzzle.py`.
- **Race & PII leak count:** `0` double-accepts under concurrent threads; `0` PII occurrences on swap board, notifications, or puzzle endpoints.
- **Stop-gates (mandatory):**
  - If delegating to `M2LiveService.swap_volunteer` reveals any bug inside `m2_live`, stop and report the exact failing assertion instead of silently duplicating swap logic or editing `m2_live` outside scope.
  - If a required schema field contradicts `docs/api-contract.md` or `docs/backend-contracts.md`, stop and escalate with the exact mismatch.
  - If any subtask stalls > 30 minutes, stop and escalate with measured options.

## 5. Verification, Negative Tests, and Evidence

Run backend tests from working directory `backend/` (using `.venv/bin/python` on Linux/macOS or `.venv/Scripts/python` on Windows):

1. Targeted suite: `.venv/bin/python -m pytest tests/test_v3_w3_swap_puzzle.py tests/test_m2_live.py -v`
2. Full regression suite: `.venv/bin/python -m pytest -v`
3. Boundary checks (from repo root):
   - `git diff --check`
   - `git diff --name-only main...HEAD` (confirm only `backend/app/v3_community/**`, `backend/app/routers/v3_community.py`, `backend/tests/test_v3_w3_swap_puzzle.py`, `backend/app/dependencies.py`, and `backend/app/main.py` changed)
   - Confirm `backend/data/event.db` is untouched / untracked (`git status --short`).

### Verification Evidence (PR Description / Handoff Summary — Script Output Only)

| Check | Result | Count / Metric | Evidence Command (CWD) |
| :--- | :--- | :--- | :--- |
| `test_v3_w3_swap_puzzle.py` + `test_m2_live.py` | | | `.venv/bin/python -m pytest tests/test_v3_w3_swap_puzzle.py tests/test_m2_live.py -v` (`backend/`) |
| Full backend suite | | | `.venv/bin/python -m pytest -v` (`backend/`) |
| Boundary & whitespace | | | `git diff --check && git diff --name-only main...HEAD` (repo root) |

### Cross-Team Handoff Note

Add a short PR note confirming:
- Exact Swap Board accept response shape (including `shift_coverage` matching `coverage_to_dict`);
- Exact daily puzzle `size: 5`, `waypoints` structure, and `MIN` best-score upsert behavior.

## 6. Don't

- Do NOT edit `frontend/**`, `backend/app/v3_maps_profiles/**`, `backend/app/routers/v3_maps_profiles.py`, `backend/app/domain/**`, `backend/app/repositories/**`, `backend/app/services/**`, `backend/app/m2_organizer/**`, `backend/app/m2_live/**`, `backend/app/v3_accounts/**`, `backend/app/v3_events/**`, `backend/app/v3_governance/**`, `backend/app/v3_trainings/**`, `docs/**`, `backend/requirements.txt`, or `start.py`.
- Do NOT duplicate `M2LiveService.swap_volunteer` logic outside the existing transaction.
- Do NOT expose volunteer PII in swap requests, notifications, or puzzle responses.
- Do NOT emit random unsolvable puzzles.
- Do NOT weaken or delete assertions in existing test suites.

## 7. Delivery and Honest Handoff

1. **Pre-handoff checks:** `git diff --check` and `git status --short` (repo root), `.venv/bin/python -m pytest -v` (`backend/`).
2. **Honest reporting:** Paste verbatim command outputs into the verification table; list any unexecuted check under `NOT RUN` with the reason.
3. **Git / PR handoff:** Commit workstreams `0 -> 1 -> 2 -> 3` to `feat/v3-w3-swap-puzzle`, push to `origin/feat/v3-w3-swap-puzzle`, and open a PR into `main`. **Do not merge your own PR**, even if all checks are green.
