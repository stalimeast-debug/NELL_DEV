# Task 13: Runtime Mode Separation (`APP_MODE=demo|clean`) and Offline SQLite Seed CLI

> **Hard Guards (read before planning):**
> - **Responsibility boundary:** You own runtime mode wiring (`backend/app/config.py`, `backend/app/dependencies.py`, `backend/app/main.py`, `backend/app/services/security.py`, `backend/app/v3_accounts/store.py`, `backend/app/v3_events/store.py`, `backend/app/routers/dev.py`, `backend/app/routers/m2_organizer.py` lines 141–145 only, new `backend/app/routers/system.py`, `start.py`), the offline seed CLI (new `backend/scripts/seed_demo.py`), frontend mode clarity (`frontend/src/shared/types/api.ts`, `frontend/src/shared/api/endpoints.ts`, `frontend/src/features/auth/LoginPage.tsx`, `frontend/src/shared/ui/AppShell.tsx`), API/architecture docs (`docs/api-contract.md`, `docs/backend-contracts.md`), and new `backend/tests/test_app_mode_and_seed.py`. Do NOT touch `contracts/**`, `scripts/**`, `backend/tests/test_contracts_conformance.py`, `backend/app/domain/**`, `backend/app/repositories/**`, `backend/app/services/ports.py`, `frontend/src/index.css`, `backend/requirements.txt`, `frontend/package.json`, or any existing test file.
> - **Zero paid external APIs, zero external DB servers, and zero Google Drive downloads:** Everything must run 100% offline using Python 3.10+ stdlib (`os`, `sqlite3`, `argparse`, `json`) and existing `backend/requirements.txt`. Do not add dependencies to `backend/requirements.txt` or `frontend/package.json`.
> - **Zero SQLite schema changes:** All 19 existing SQLite tables and their columns must remain unchanged. Do not add migrations or alter table DDL.
> - **Database & Windows file-lock safety:** Automated tests (`pytest`) must never read or write `backend/data/event.db`. Always close `SQLiteRepository` connections (`with SQLiteRepository(...) as repo:` or `repo.close()`) in `backend/scripts/seed_demo.py` and tests to prevent `PermissionError` on Windows.
> - **Zero PII leaks:** Do not expose emails, phones, ages, or `BOOTSTRAP_ADMIN_PASSWORD` in any public endpoint, log message, or CLI summary output.

**Repository:** `NELL_DEV` (local monorepo, `origin` on GitHub)
**Baseline:** `main @ f91e8d3` (`113 passed, 1 warning` backend pytest; frontend `2406` modules built green; `19` SQLite tables; `85` OpenAPI operations)
**Status:** This contract specifies future work; it does not mean the work is implemented or tested.
**Owner / Branch:** Backend/Full-Stack Owner | `feat/app-mode-seed`
**Parallel In-Flight Branch:** `feat/contract-verification` (Task 14 — zero file overlap)

Read first: `backend/app/config.py`, `backend/app/dependencies.py`, `backend/app/main.py`, `backend/app/services/security.py`, `backend/app/v3_accounts/store.py`, `backend/app/v3_events/store.py`, `backend/app/routers/dev.py`, `backend/app/routers/m2_organizer.py` (lines 141–145), `start.py`, `frontend/src/features/auth/LoginPage.tsx`, `frontend/src/shared/ui/AppShell.tsx`, `frontend/src/shared/api/endpoints.ts`, `frontend/src/shared/types/api.ts`, `docs/api-contract.md`, `docs/backend-contracts.md`.

---

## 1. Responsibility Boundary and Invariants

- **Owned paths (you may edit or create):**
  - `backend/app/config.py`
  - `backend/app/dependencies.py`
  - `backend/app/main.py`
  - `backend/app/services/security.py`
  - `backend/app/v3_accounts/store.py`
  - `backend/app/v3_events/store.py`
  - `backend/app/routers/dev.py`
  - `backend/app/routers/m2_organizer.py` (ONLY the `list_demo_volunteers` handler at lines 141–145)
  - `start.py`
  - `frontend/src/shared/types/api.ts`
  - `frontend/src/shared/api/endpoints.ts`
  - `frontend/src/features/auth/LoginPage.tsx`
  - `frontend/src/shared/ui/AppShell.tsx`
  - `docs/api-contract.md`
  - `docs/backend-contracts.md`
  - **New files to create:**
    - `backend/app/routers/system.py`
    - `backend/scripts/seed_demo.py`
    - `backend/tests/test_app_mode_and_seed.py`
- **Untouched / single-owner paths (decision gate required before any edit):**
  - `contracts/**`, `scripts/**`, `backend/tests/test_contracts_conformance.py` (owned by Task 14 `feat/contract-verification`)
  - `backend/app/domain/**`, `backend/app/repositories/port.py`, `backend/app/repositories/sqlite_repo.py`, `backend/app/repositories/in_memory_repo.py`, `backend/app/repositories/mock_fixtures.py`
  - `backend/app/services/ports.py`, `backend/app/services/checkin.py`, `backend/app/services/scheduler.py`, `backend/app/services/import_service.py`, `backend/app/services/schedule_view.py`
  - `backend/app/m2_organizer/**`, `backend/app/m2_live/**`, `backend/app/v3_governance/**`, `backend/app/v3_trainings/**`, `backend/app/v3_maps_profiles/**`, `backend/app/v3_community/**`
  - `frontend/src/index.css`, `frontend/src/shared/ui/Button.tsx`, `frontend/src/shared/ui/Card.tsx`
  - All existing test files under `backend/tests/`, `backend/requirements.txt`, `frontend/package.json`
- **Code and repo invariants:**
  - **Default backward compatibility:** Every new constructor parameter (`allow_demo_accounts`, `seed_demo_accounts`, `seed_demo_staff`) MUST default to `True` so existing tests and callers behave identically when `APP_MODE` is unset (`demo` default).
  - **AST architectural rules:** `backend/app/domain/` stays pure stdlib; `backend/app/routers/system.py` MUST NOT import `app.repositories` or `sqlite3`; `backend/app/services/security.py`, `backend/app/v3_accounts/store.py`, and `backend/app/v3_events/store.py` contain zero `fastapi`/`starlette` imports.
  - **No hand-typed metrics:** Every test count, build output, and CLI JSON output reported in the PR description must come verbatim from executed commands.
  - **Frozen stack:** Python 3.10+, FastAPI, Pydantic v2, stdlib `sqlite3`, React 18, TypeScript, Vite. Use separate git worktrees if running parallel agents locally.
  - Commit in small logical steps (one commit per numbered workstream).

## 2. Goal, Grounding, and Settled Decisions

Make the boundary between live SQLite persistence and demo seed data explicit via `APP_MODE=demo|clean` and `GET /api/v1/system/mode`, remove stale `"M0 Mock"` metadata strings that mislead developers, hide/disable demo-only shortcuts in `clean` mode (with zero UI flash on load), and provide a deterministic offline Python seed CLI (`backend/scripts/seed_demo.py`) that populates SQLite through real application services.

### Baseline Grounding

- The frontend already calls real FastAPI endpoints backed by persistent SQLite (`19` tables, `85` OpenAPI operations). No shift/volunteer/event arrays are hardcoded in React UI components.
- Perceived "mock" coupling comes from three sources: (1) automatic demo fixture/account seeding when the DB is empty (`seed_fixtures_if_empty=True` in `backend/app/dependencies.py` and `_seed_demo_accounts()` in `backend/app/v3_accounts/store.py`), (2) stale `"M0 Mock"` docstrings/OpenAPI metadata in `backend/app/main.py`, `backend/app/config.py`, `backend/app/routers/dev.py`, and `start.py`, and (3) unlabelled quick-demo login controls in `frontend/src/features/auth/LoginPage.tsx`.
- Current `backend/app/routers/m2_organizer.py` lines 141–145 expose `GET /api/v1/auth/demo-volunteers` unconditionally regardless of runtime mode.
- Current `frontend/src/shared/ui/AppShell.tsx` truncates `"Event Shifts"` on `1280px` desktop viewports when the `Volunteer` role renders 6 nav links.

### Settled Decisions (Do Not Re-Research)

- **No prebuilt binary `event.db` on Google Drive:** Rejected because downloading a binary DB before startup breaks offline single-command launch, causes silent binary schema drift (`OperationalError: no such column`), wipes user persistence on restart, and risks leaking real PII from `voluntari.csv`. Use a deterministic offline Python seed CLI (`backend/scripts/seed_demo.py`) invoking real services instead.
- **Keep `demo` as the default `APP_MODE`:** Existing hackathon reviewers, `start.py --check`, and all `113` existing tests expect demo seed accounts and fixtures out of the box when `APP_MODE` is unset. `clean` mode is strictly opt-in via `APP_MODE=clean` or `python3 start.py --mode clean`.
- **Single source of truth for runtime mode:** `backend/app/config.py` defines `get_app_mode()` and `is_demo_mode()`; all backend checks and `GET /api/v1/system/mode` read from them.

## 3. Ordered Workstreams

Execute in strict order: `0 -> 1 -> 2 -> 3 -> 4`. Commit after each numbered workstream.

### 0. Backend `APP_MODE`, System Mode Endpoint, and Clean-Mode Hardening

- **`backend/app/config.py`:**
  - Update docstring to `"Runtime configuration, APP_MODE settings, and demo seed accounts."`
  - Add constants `APP_MODE_DEMO = "demo"` and `APP_MODE_CLEAN = "clean"`.
  - Add `get_app_mode() -> str`: reads `os.environ.get("APP_MODE", APP_MODE_DEMO).strip().lower()`, returning `"clean"` if exact match `"clean"`, otherwise `"demo"`.
  - Add `is_demo_mode() -> bool`: returns `get_app_mode() == APP_MODE_DEMO`.
- **`backend/app/services/security.py`:**
  - Add optional parameter `allow_demo_accounts: bool = True` to `SecurityService.__init__`.
  - In `login()`: if `not self._allow_demo_accounts` and `self._account_lookup.authenticate(...)` returns `None`, raise `InvalidCredentialsError("Invalid username or password. Please check your credentials and try again.")` without falling back to `ACCOUNTS_BY_USERNAME`.
  - In `resolve_user()`: check `STATIC_TOKENS` ONLY when `self._allow_demo_accounts` is `True`.
- **`backend/app/v3_accounts/store.py`:**
  - Add keyword-only parameter `seed_demo_accounts: bool = True` to `V3AccountsStore.__init__`.
  - When `True`, keep existing `_seed_demo_accounts()`.
  - When `False`, call new `_seed_bootstrap_admin()` which checks `SELECT 1 FROM accounts WHERE role = 'admin' LIMIT 1`; if none exists, inserts a single super-admin (`id="acc_bootstrap_admin"`, `username="admin"`, password hashed from `os.environ.get("BOOTSTRAP_ADMIN_PASSWORD", "admin123")`, `role="admin"`, `is_super_admin=1`, `status="active"`, `display_name="Platform Admin"`).
- **`backend/app/v3_events/store.py`:**
  - Add keyword-only parameter `seed_demo_staff: bool = True` to `V3EventsStore.__init__` and thread it into `_init_schema(seed_demo_staff=...)`.
  - Always create `evt_default`, but execute `_DEFAULT_STAFF_SEED` insert ONLY when `seed_demo_staff` is `True`.
- **`backend/app/dependencies.py`:**
  - Compute `_demo_mode = is_demo_mode()` and pass it to `SQLiteRepository(..., seed_fixtures_if_empty=_demo_mode)`, `V3AccountsStore(_repo, seed_demo_accounts=_demo_mode)`, `SecurityService(_repo, account_lookup=_v3_accounts_store, allow_demo_accounts=_demo_mode)`, and `V3EventsStore(_repo, seed_demo_staff=_demo_mode)`.
  - Add `get_system_mode_info() -> dict[str, Any]` returning `{"mode": get_app_mode(), "demo_enabled": is_demo_mode(), "db_kind": "sqlite_memory" if str(_resolve_db_path()) == ":memory:" else "sqlite_file"}`.
  - In `reset_state()`: if `not is_demo_mode()`, raise `ForbiddenError("Demo fixture reset is disabled when APP_MODE=clean.")` before calling `_repo.reset_to_fixtures()`.
- **`backend/app/routers/m2_organizer.py` (lines 141–145 ONLY):**
  - In `list_demo_volunteers()`: if `not is_demo_mode()`, raise `ForbiddenError("Demo volunteer listing is disabled when APP_MODE=clean.")`.
- **New file `backend/app/routers/system.py`:**
  - Define `router = APIRouter(prefix="/system", tags=["system"])` and Pydantic `SystemModeResponse(mode: Literal["demo", "clean"], demo_enabled: bool, db_kind: Literal["sqlite_file", "sqlite_memory"])`.
  - Implement `GET /mode` returning `SystemModeResponse(**get_system_mode_info())`. Zero imports from `app.repositories` or `sqlite3`.
- **`backend/app/main.py` and `backend/app/routers/dev.py`:**
  - Update `backend/app/main.py` docstring and FastAPI metadata to `title="Volunteer Event Coordinator API"`, `version="3.0.0"`, `description="Persistent SQLite backend implementing the /api/v1 contract."`.
  - Register `system.router` under `API_PREFIX`.
  - Update `backend/app/routers/dev.py` docstring to `"Development/demo helper to reset persisted SQLite demo fixtures."`.
- **`start.py`:**
  - Remove `"M0 mock"` wording from module docstring and argparse description.
  - Update `spawn_process(cmd, cwd, env=None)` to pass optional `env` dict (verify no duplicate `def spawn_process` line).
  - Add `--mode` CLI flag with `choices=("demo", "clean")` and safe normalized env default: `default="clean" if os.environ.get("APP_MODE", "").strip().lower() == "clean" else "demo"`. Pass `APP_MODE=args.mode` in the backend subprocess environment.

### 1. Deterministic Offline Seed CLI (`backend/scripts/seed_demo.py`)

- **New file to create:** `backend/scripts/seed_demo.py`
- Implement `seed_database(db_path, *, shifts_csv=None, volunteers_csv=None, auto_assign=False, reset=False) -> dict[str, Any]` and `main(argv=None) -> int`:
  - CLI flags: `--db` (default `backend/data/event.db`), `--shifts-csv`, `--volunteers-csv`, `--auto-assign`, `--reset`.
  - If only one of `--shifts-csv` / `--volunteers-csv` is provided, raise `ValueError`.
  - Always open SQLite via `with SQLiteRepository(db_path=resolved_db, seed_fixtures_if_empty=False) as repo:`.
  - Initialize `V3AccountsStore(repo, seed_demo_accounts=True)`, `V3AccountsService(accounts_store)`, and `V3EventsStore(repo, seed_demo_staff=True)`.
  - **Non-destructive default:** if `len(repo.list_shifts()) > 0 or len(repo.list_volunteers()) > 0` and `not reset`, return `{"status": "skipped_non_empty", ...}` and exit `0` without modifying data.
  - If CSV paths are provided, import via real `ImportService(repo, CsvParser(), on_volunteers_imported=accounts_service.reconcile_imported_volunteers)`. Otherwise call `repo.reset_to_fixtures()` and `accounts_service.reconcile_active_event_volunteers()`.
  - If `auto_assign=True`, run `SchedulerService(repo).auto_assign(reset_existing=True)`.
  - Print JSON summary (`status`, `db_path`, `source`, `auto_assigned`, `shifts_count`, `volunteers_count`, `assignments_count`) with zero PII.

### 2. Frontend Mode Clarity (Zero Flash in `clean` Mode)

- **`frontend/src/shared/types/api.ts`:** Add `export type AppMode = "demo" | "clean";` and `export interface SystemModeResponse { mode: AppMode; demo_enabled: boolean; db_kind: "sqlite_file" | "sqlite_memory"; }`.
- **`frontend/src/shared/api/endpoints.ts`:** Update header comment (remove stale `"all 15"` wording) and add `getSystemMode(): Promise<SystemModeResponse>` calling `GET /system/mode`.
- **`frontend/src/features/auth/LoginPage.tsx`:**
  - Initialize `demoEnabled` to `false` and `modeResolved` to `false` (prevents quick-demo cards from flashing for one frame when `APP_MODE=clean`).
  - On mount, call `getSystemMode()`: on success set `demoEnabled = res.demo_enabled`; on catch fall back to `setDemoEnabled(true)` for backward compatibility with older backends; in `finally` set `modeResolved = true`.
  - Call `loadDemoVolunteers()` ONLY when `modeResolved && demoEnabled` (clear list otherwise).
  - Render `<section aria-label="Quick demo access">` and the `"Or sign in with credentials"` divider ONLY when `modeResolved && demoEnabled`.
  - Update heading inside quick-demo section to `"Demo seed accounts · Live SQLite"`, tab label to `demoEnabled ? "Demo & Staff" : "Staff Sign In"`, and subtitle to clearly reflect whether demo seed mode is active.
- **`frontend/src/shared/ui/AppShell.tsx`:**
  - Fetch `getSystemMode()` once on mount (`demoEnabled` defaults to `false`).
  - When `demoEnabled`, render a compact subtle `Demo` pill badge next to the role badge with `title="Demo mode: backed by live SQLite with demo seed accounts"`.
  - Change header container from `max-w-5xl` to `max-w-6xl`, add `shrink-0` on brand `<Link>` and `whitespace-nowrap` on `"Event Shifts"` so the brand label does not truncate at `1280px` under the `Volunteer` role.

### 3. Same-PR Documentation Sync

- Update `docs/api-contract.md`:
  - Document `APP_MODE=demo` restriction (`403 FORBIDDEN` when `APP_MODE=clean`) on `POST /api/v1/dev/reset` and `GET /api/v1/auth/demo-volunteers`.
  - Add `GET /api/v1/system/mode` returning `{ mode: "demo" | "clean", demo_enabled: bool, db_kind: "sqlite_file" | "sqlite_memory" }`.
- Update `docs/backend-contracts.md`: add concise section documenting `APP_MODE=demo|clean`, `BOOTSTRAP_ADMIN_PASSWORD`, `GET /api/v1/system/mode`, and `backend/scripts/seed_demo.py`.

### 4. Automated Verification Suite (`backend/tests/test_app_mode_and_seed.py`)

- **New file to create:** `backend/tests/test_app_mode_and_seed.py`
- Cover both happy and negative paths (using `monkeypatch.setenv` and `tmp_path`, never touching `backend/data/event.db`):
  - `GET /api/v1/system/mode` returns exact shape and dynamically reflects `APP_MODE=demo` and `APP_MODE=clean` (plus arbitrary invalid env value normalizing to `"demo"`).
  - `POST /api/v1/dev/reset` and `GET /api/v1/auth/demo-volunteers` return `403 FORBIDDEN` when `APP_MODE=clean`.
  - Clean bootstrap (`SQLiteRepository(":memory:", seed_fixtures_if_empty=False)` + `V3AccountsStore(..., seed_demo_accounts=False)` + `V3EventsStore(..., seed_demo_staff=False)` + `SecurityService(..., allow_demo_accounts=False)`): `evt_default` exists with `get_event_staff("evt_default") == []`, only `admin` logs in using `BOOTSTRAP_ADMIN_PASSWORD`, demo `organizer`/`coordinator`/`volunteer` logins raise `InvalidCredentialsError`, and `demo-organizer-token` raises `UnauthorizedError`.
  - `seed_demo.seed_database(tmp_path / "seeded_demo.db", auto_assign=True)`: first run seeds cleanly (`shifts_count > 0`, `volunteers_count > 0`, `assignments_count > 0`), mutating data via `replace_volunteers` persists across reopen, second run without `--reset` returns `status == "skipped_non_empty"` without overwriting edits, and `--reset` restores fixture values cleanly.
  - Passing only `--shifts-csv` without `--volunteers-csv` raises `ValueError`.
  - `start.py --mode` env normalization check (invalid `APP_MODE=prod` defaults safely to `"demo"` instead of crashing `argparse`).

## 4. Targets and Stop-Gates

- **Quantitative targets & non-regression floor:**
  - `113` existing backend tests + all new tests in `backend/tests/test_app_mode_and_seed.py` pass (`0 failed`).
  - Frontend `npm run typecheck && npm run build` exits `0`.
  - `0` changes to SQLite table count (`19`) or column DDL.
  - `0` edits to frozen files (`backend/app/domain/**`, `backend/app/repositories/**`, `backend/app/services/ports.py`, `contracts/**`, `scripts/**`).
- **Stop-gates (mandatory):**
  - If any of the `113` existing backend tests fails because a default changed from `demo`, stop and restore default compatibility before proceeding.
  - If adding `is_demo_mode()` to `GET /api/v1/auth/demo-volunteers` breaks an existing test, document the exact failing test and stop for a decision instead of modifying the existing test file.
  - If any subtask stalls for > 30 minutes, stop and escalate with measured options.

## 5. Verification, Negative Tests, and Evidence

Run backend and frontend suites **sequentially** (never concurrently, to avoid CPU contention on the scheduler timing test):

1. Backend (CWD `backend/`): `.venv/bin/python -m pytest -v`
2. Frontend (CWD `frontend/`): `npm run typecheck && npm run build`
3. Offline seed CLI smoke check (CWD repo root):
   `backend/.venv/bin/python backend/scripts/seed_demo.py --db /tmp/nell_seed_smoke.db --auto-assign && rm -f /tmp/nell_seed_smoke.db*`
4. Diff hygiene (CWD repo root): `git diff --check && git status -sb`

### Verification Evidence (PR Description Only — Script Output Only)

| Check | Result | Metric / Count | Evidence Command (CWD) |
| :--- | :--- | :--- | :--- |
| Full backend pytest | | | `.venv/bin/python -m pytest -v` (`backend/`) |
| Frontend typecheck & build | | | `npm run typecheck && npm run build` (`frontend/`) |
| Seed CLI smoke test | | | `backend/.venv/bin/python backend/scripts/seed_demo.py --db /tmp/nell_seed_smoke.db --auto-assign` (repo root) |
| `git diff --check` | | | `git diff --check` (repo root) |

### Cross-Team Handoff Note (for Task 14 `feat/contract-verification`)

Include a 4-line note in the PR description confirming:
- `GET /api/v1/system/mode` was added (`85` -> `86` OpenAPI operations) and documented in `docs/api-contract.md`.
- `POST /api/v1/dev/reset` and `GET /api/v1/auth/demo-volunteers` return `403 FORBIDDEN` when `APP_MODE=clean`.
- If Task 14 (`feat/contract-verification`) is already merged on `main`, rebase onto `main` and run `backend/.venv/bin/python scripts/check_contracts.py --update-snapshot` to sync `contracts/openapi.snapshot.json`.

## 6. Don't

- Do NOT edit `contracts/**`, `scripts/**`, `backend/tests/test_contracts_conformance.py`, `backend/app/domain/**`, `backend/app/repositories/**`, `backend/app/services/ports.py`, `frontend/src/index.css`, or existing test files.
- Do NOT add packages to `backend/requirements.txt` or `frontend/package.json`.
- Do NOT download or commit any binary `.db` file (`backend/data/*.db*`).
- Do NOT kill user processes running on ports `8000` or `5173`.
- Do NOT commit `.agents/`, `qa_verification/`, or `BOOTSTRAP_ADMIN_PASSWORD` secrets.

## 7. Delivery and Honest Handoff

1. **Pre-handoff checks:** Run all 4 commands in Section 5 sequentially and inspect `git diff --name-only main...HEAD`.
2. **Honest reporting:** Paste actual command outputs verbatim and list every unexecuted check under `NOT RUN` with the reason.
3. **Git / PR handoff:** Commit logical steps (one commit per workstream `0..4`) on branch `feat/app-mode-seed`, push, and open a PR into `main` with the evidence table and cross-team handoff note. **Do not merge your own PR**, even if all checks are green.
