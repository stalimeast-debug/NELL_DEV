# Task V3-W1-ACCOUNTS: 4-Role Model, Global `accounts` Table, and Variant A Roster Linking

> **Hard Guards (read before planning):**
> - **Responsibility boundary:** You own `backend/app/v3_accounts/`, `backend/app/routers/v3_accounts.py`, `backend/tests/test_v3_w1_accounts.py`, strictly additive edits to `backend/app/domain/models.py`, `backend/app/config.py`, `backend/app/services/security.py`, `backend/app/services/import_service.py`, and the `# V3 Accounts` wiring block in `backend/app/dependencies.py` and `backend/app/main.py`. Do NOT edit `frontend/**`, `backend/app/repositories/**`, `backend/app/m2_organizer/**`, `backend/app/m2_live/**`, `backend/app/v3_events/**`, `docs/**`, `backend/requirements.txt`, or `start.py`.
> - **No new dependencies or paid external APIs:** Everything runs 100% offline with Python 3.10+ stdlib (`sqlite3`, `hashlib.pbkdf2_hmac`, `hmac`, `secrets`, `csv`, `io`) and existing `backend/requirements.txt`. Do NOT add `bcrypt`, `passlib`, `sqlalchemy`, or any external service.
> - **PII & hackathon rubric protection:** Under **Variant A**, `pii` (`email`, `all_emails`, `phone`, `age`, `is_minor`) on volunteer endpoints remains visible **exclusively** to `Role.ORGANIZER` — `Role.ADMIN` manages platform accounts and moderation and must receive `403 FORBIDDEN` on `/api/v1/volunteers` and zero `pii` from `SecurityService.serialize_volunteer`.
> - **Database & Windows file-lock safety:** Automated tests (`pytest`) must never write to `backend/data/event.db`. Always close `SQLiteRepository` connections cleanly in tests.

**Repository:** `NELL_DEV` (local monorepo, `origin` on GitHub)
**Baseline:** `main @ b7e10e9` (`v2.0-stable`, PR #2–#6 merged; `70 passed` backend pytest with real CSVs)
**Status:** This contract specifies future work; it does not mean the work is implemented or tested.
**Owner / Branch:** Person 1 (Backend A) | `feat/v3-w1-accounts`
**Parallel In-Flight Branches:** `feat/v3-w1-events` (Person 2 — Backend B) and `feat/v3-w1-frontend` (Person 3 — Frontend)

Read first: `docs/api-contract.md` (`## V3 Platform Endpoints` — Wave 1), `docs/backend-contracts.md` (Sections 2.2, 3.2, 4), `docs/requirements.md` (`REQ-V3-02`), `backend/app/domain/models.py`, `backend/app/config.py`, `backend/app/services/security.py`, `backend/app/services/import_service.py`, `backend/app/dependencies.py`, `backend/app/main.py`, `backend/tests/test_m02_architecture.py`.

---

## 1. Responsibility Boundary and Invariants

- **Owned paths (you may edit or create):**
  - `backend/app/domain/models.py` (strictly additive: add `ADMIN = "admin"` to `Role`, add optional `account_id: Optional[str] = None` with default `None` to `UserContext`; pure stdlib only)
  - `backend/app/config.py` (strictly additive: append `admin` / `admin123` / `demo-admin-token` to `DEMO_ACCOUNTS`)
  - `backend/app/services/security.py` (strictly additive: optional DB account lookup during `login`, `status == "suspended"` enforcement in `login` and `resolve_user`, preserve `serialize_volunteer` so `pii` and `is_minor` remain `Role.ORGANIZER`-only)
  - `backend/app/services/import_service.py` (strictly additive: optional `on_volunteers_imported` hook called after `replace_volunteers` to perform Variant A contact auto-linking without creating platform accounts)
  - `backend/app/dependencies.py` (additive `# V3 Accounts` wiring block ONLY)
  - `backend/app/main.py` (additive `# V3 Accounts` router registration ONLY)
  - **New files to create:**
    - `backend/app/v3_accounts/__init__.py`
    - `backend/app/v3_accounts/errors.py`
    - `backend/app/v3_accounts/schemas.py`
    - `backend/app/v3_accounts/store.py`
    - `backend/app/v3_accounts/service.py`
    - `backend/app/routers/v3_accounts.py`
    - `backend/tests/test_v3_w1_accounts.py`
- **Untouched / single-owner paths (decision gate required before any edit):**
  - `frontend/**` (owned by `feat/v3-w1-frontend`)
  - `backend/app/repositories/**` (owned by `feat/v3-w1-events` for `event_id` scoping; `StoragePort` 15 signatures stay frozen)
  - `backend/app/m2_organizer/**`, `backend/app/m2_live/**` (owned by `feat/v3-w1-events` for `event_id` scoping)
  - `backend/app/v3_events/**`, `backend/app/routers/v3_events.py` (owned by `feat/v3-w1-events`)
  - `backend/app/routers/auth.py`, `backend/app/routers/checkin.py`, `backend/app/routers/dev.py`, `backend/app/routers/imports.py`, `backend/app/routers/schedule.py`, `backend/app/routers/shifts.py`, `backend/app/routers/volunteers.py`, `backend/app/routers/m2_organizer.py`, `backend/app/routers/m2_live.py`
  - `backend/tests/test_m0_contract.py`, `backend/tests/test_m02_architecture.py`, `backend/tests/test_be3_sqlite.py`
  - `docs/**`, `backend/requirements.txt`, `start.py`
- **Code and repo invariants:**
  - All backend tests remain green from CWD `backend/`: `.venv/bin/python -m pytest -v`.
  - **AST architectural rules:** `backend/app/domain/` stays pure stdlib; `backend/app/v3_accounts/` and `backend/app/services/` contain zero `fastapi`/`starlette` imports; `backend/app/routers/v3_accounts.py` contains zero `app.repositories` imports.
  - **No hand-typed metrics:** every test count and command outcome in the PR summary comes verbatim from command output.
  - One source of truth per concern: `v3_accounts/store.py` shares `SQLiteRepository`'s `_conn`, `_lock`, and `_transaction()` (matching `m2_organizer/store.py` and `m2_live/store.py`).
  - **Frozen stack:** Python 3.10+, FastAPI, Pydantic v2, stdlib `sqlite3`. Use separate git worktrees if running parallel local agents.
  - Commit in small logical steps (one commit per numbered workstream).

## 2. Goal, Grounding, and Settled Decisions

Implement the V3 Wave 1 platform account layer (`REQ-V3-02`) introducing the 4th governance role (`admin`), a persistent `accounts` table with salted PBKDF2 password hashing, exclusive `admin` account management (CRUD, suspension with session revocation, bulk CSV import, and 1-click promotion of unlinked event roster rows), and **Variant A** auto-linking on organizer volunteer CSV imports — while preserving all 70 existing backend tests and keeping `organizer`-only PII strictly intact.

### Baseline Snapshot

- `main @ b7e10e9` (`v2.0-stable`): `70 passed, 1 warning` across 8 pytest suites; `Role` has 3 members (`organizer`, `coordinator`, `volunteer`); `DEMO_ACCOUNTS` in `backend/app/config.py` has 3 demo accounts; `sessions` table has `(token, user_id, display_name, role, volunteer_id)`; `volunteers` has no `account_id` or `account_link_status` columns.

### Settled Decisions (Do Not Re-Research)

- **Variant A account ownership:** Platform `accounts` are mutated exclusively by `Role.ADMIN`. `organizer` retains `POST /api/v1/import/volunteers` inside their event: rows uniquely matching an existing account by normalized email/phone link automatically (`account_link_status="linked"`), and unmatched rows stay event-only guest entries (`account_id=NULL`, `account_link_status="unlinked"`) without creating platform accounts.
- **No external auth/hash dependencies:** Use stdlib `hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 100_000)` stored as `pbkdf2_sha256$100000$<salt_hex>$<hash_hex>` and compare with `hmac.compare_digest`. Never return password hashes in API responses.
- **Defensive `events` table check for parallel decoupling:** `promote-account` verifies `event_id` defensively: if the `events` table exists (after `feat/v3-w1-events` merges), verify `event_id` exists in `events` (else raise `404 EVENT_NOT_FOUND`); if `events` does not exist yet on this branch standalone, accept `"evt_default"` and raise `404 EVENT_NOT_FOUND` for any other `event_id`.
- **Zero PII escalation for `admin`:** Do NOT grant `Role.ADMIN` access to `/api/v1/volunteers` or add `Role.ADMIN` to the `if role == Role.ORGANIZER:` branch inside `SecurityService.serialize_volunteer`.

## 3. Ordered Workstreams

Execute in strict order: `0 -> 1 -> 2 -> 3`. Commit after each numbered workstream.

### 0. Domain Extension, Config, Errors, and `v3_accounts` Store

- Update `backend/app/domain/models.py`: add `ADMIN = "admin"` to `Role` and optional `account_id: Optional[str] = None` to `UserContext`.
- Update `backend/app/config.py`: add `DemoAccount(username="admin", password="admin123", role=Role.ADMIN, display_name="Platform Admin", volunteer_id=None, static_token="demo-admin-token")` to `DEMO_ACCOUNTS`.
- Create `backend/app/v3_accounts/__init__.py` and `backend/app/v3_accounts/errors.py` with `DomainError` subclasses:
  - `AccountExistsError` (`409`, `ACCOUNT_EXISTS`)
  - `AccountNotFoundError` (`404`, `ACCOUNT_NOT_FOUND`)
  - `AccountSuspendedError` (`403`, `ACCOUNT_SUSPENDED`)
  - `EventNotFoundError` (`404`, `EVENT_NOT_FOUND`)
- Create `backend/app/v3_accounts/store.py` (sharing `SQLiteRepository._conn`, `_lock`, `_transaction()`):
  - Idempotently create `accounts` table with columns: `id TEXT PRIMARY KEY`, `username TEXT NOT NULL UNIQUE`, `password_hash TEXT NOT NULL`, `role TEXT NOT NULL`, `is_super_admin INTEGER NOT NULL DEFAULT 0`, `status TEXT NOT NULL DEFAULT 'active'`, `display_name TEXT NOT NULL`, `email_norm TEXT`, `phone_norm TEXT`, `avatar_url TEXT`, `bio TEXT`, `experience_tier TEXT NOT NULL DEFAULT 'newcomer'`, `created_at TEXT NOT NULL`, `updated_at TEXT NOT NULL`.
  - Add unique partial index on `email_norm` where `email_norm IS NOT NULL AND email_norm != ''`, plus indexes on `role`, `status`, and `phone_norm`.
  - Idempotently ensure additive columns (`PRAGMA table_info` + `ALTER TABLE`):
    - `volunteers.account_id TEXT NULL`
    - `volunteers.account_link_status TEXT NOT NULL DEFAULT 'unlinked'`
    - `sessions.account_id TEXT NULL`
  - Seed default demo accounts idempotently (`INSERT OR IGNORE`) for `admin` (`is_super_admin=1`), `organizer`, `coordinator`, and `volunteer` (`acc_demo_admin`, `acc_demo_organizer`, `acc_demo_coordinator`, `acc_demo_volunteer`).
  - Provide `find_unique_account_by_contact(email_norm, phone_norm) -> Optional[str]` (matches unique active/non-deleted account by email first, else unique phone; returns `None` if 0 or >1 matches to avoid mis-linking shared phones).
  - Provide `link_volunteers_to_accounts_in_tx(event_id: Optional[str] = None) -> dict[str, int]` matching rows in `volunteers` against `accounts` (defensively scopes by `volunteers.event_id` if that column exists after `feat/v3-w1-events` merges).
  - Provide `delete_sessions_for_account(account_id: str) -> int`.

### 1. SecurityService DB Account Login & Suspension Enforcement

- Extend `SecurityService.__init__(self, repo: StoragePort, account_lookup: Optional[AccountAuthPort] = None)` so existing unit tests calling `SecurityService(InMemoryRepository())` keep working with zero changes.
- In `login(username, password)`:
  1. Check DB account lookup first when provided: if account exists, verify PBKDF2 password hash; if `status == "suspended"`, raise `AccountSuspendedError` (`403 ACCOUNT_SUSPENDED`); on valid active account, issue token and persist session with `account_id=account.id` (and resolve `volunteer_id` cleanly if `role == Role.VOLUNTEER`).
  2. Fall back to `ACCOUNTS_BY_USERNAME` if not found in DB (preserves unit tests and `InMemoryRepository`).
- In `resolve_user(token)`: after loading session or static token, if `account_lookup` is present and the account's DB status is `"suspended"`, raise `AccountSuspendedError` (`403 ACCOUNT_SUSPENDED`).
- Verify `serialize_volunteer` continues to emit `pii` and `is_minor` **only** when `role == Role.ORGANIZER`.

### 2. Account Service, Schemas, Router, and Variant A Import Hook

- Create `backend/app/v3_accounts/schemas.py` (Pydantic v2, zero `fastapi`/`starlette` imports): `AccountCreateRequest`, `AccountUpdateRequest` (optional `role`, `status`, `display_name`, `bio`, `avatar_url`).
- Create `backend/app/v3_accounts/service.py` implementing:
  - `list_accounts(role=None, status=None, search=None, limit=100)` (cap `limit` to `1..500`, omit `password_hash`).
  - `create_account(payload)` (validate `username` non-empty, `password >= 6` chars, normalize email/phone; duplicate `username` or `email_norm` raises `409 ACCOUNT_EXISTS`; after insert, reconcile any matching unlinked `volunteers` rows).
  - `update_account(account_id, payload)` (404 if missing; suspending sets `status="suspended"` and revokes all sessions for that `account_id`; returns updated account without `password_hash`).
  - `import_accounts_csv(content: bytes)`: UTF-8-SIG CSV validation (`400 INVALID_CSV` on empty, binary/NUL bytes, missing required `username`/`role` columns, or `> 5000` data rows). Accepts columns `username`, `password` (optional default random temp token flagged in warning when omitted), `role`, `display_name`, `email`, `phone`, `bio`, `experience_tier`. Skips/records conflicts on duplicate `username`/`email` without crashing. Reconciles unlinked `volunteers` rows atomically. Returns `{ created, skipped, conflicts, warnings }`.
  - `promote_volunteer_to_account(event_id, volunteer_id)`: verifies `event_id` defensively (`404 EVENT_NOT_FOUND`), verifies volunteer exists (`404 VOLUNTEER_NOT_FOUND`), checks if already linked (`409 ACCOUNT_EXISTS` if already linked or if normalized email/username collides), creates `Role.VOLUNTEER` account in `accounts` using volunteer's name and normalized contact fields (without exposing `password_hash` or raw temp password outside response metadata), and updates `volunteers.account_id` + `volunteers.account_link_status = "linked"` in one transaction under `RLock`.
  - `reconcile_unlinked_volunteers()` helper wired into `ImportService` as optional `on_volunteers_imported` callback so organizer CSV imports perform Variant A linking without minting platform accounts.
- Create `backend/app/routers/v3_accounts.py` (all 5 endpoints strictly guarded by `Depends(require_roles(Role.ADMIN))`, zero `app.repositories` imports):
  - `GET /api/v1/admin/accounts` (`200`)
  - `POST /api/v1/admin/accounts` (`201`)
  - `PATCH /api/v1/admin/accounts/{account_id}` (`200`)
  - `POST /api/v1/admin/accounts/import` (`200`, multipart `file`)
  - `POST /api/v1/admin/events/{event_id}/volunteers/{volunteer_id}/promote-account` (`201`)
- Wire `# V3 Accounts` block in `backend/app/dependencies.py` (passing `account_lookup` into `SecurityService` and `on_volunteers_imported` into `ImportService`) and include `v3_accounts.router` in `backend/app/main.py`.

### 3. Tests (`backend/tests/test_v3_w1_accounts.py`)

- **New file to create:** `backend/tests/test_v3_w1_accounts.py` covering:
  - Demo `admin` login (`admin` / `admin123`) and `demo-admin-token` resolve to `role == "admin"`.
  - Full CRUD (`GET/POST/PATCH /api/v1/admin/accounts`) with zero `password_hash` leakage in any response.
  - Duplicate `username` and duplicate normalized `email` return `409 ACCOUNT_EXISTS`.
  - Suspending an account revokes active sessions and blocks both subsequent login and existing Bearer tokens with `403 ACCOUNT_SUSPENDED`; re-activating restores login.
  - Bulk CSV account import: happy path (`created`, `skipped`, `conflicts`, `warnings`), invalid/empty/binary/missing-column CSV returns `400 INVALID_CSV` without corrupting existing rows, row limit guard (`> 5000` rejected cleanly).
  - **Variant A linking:** organizer imports `voluntari.csv` (or synthetic CSV) containing 1 row matching an admin-created account and 1 unknown row -> first links (`account_link_status == "linked"`), second stays guest (`account_link_status == "unlinked"`, zero new row created in `accounts`). Calling `promote-account` transitions the guest row to `linked` and creates the `accounts` row.
  - **Negative RBAC & PII barrier:** `organizer`, `coordinator`, and `volunteer` receive `403 FORBIDDEN` on all 5 `/api/v1/admin/*` endpoints; unauthenticated requests receive `401 UNAUTHORIZED`; `admin` receives `403 FORBIDDEN` on `GET /api/v1/volunteers` and `SecurityService.serialize_volunteer(..., Role.ADMIN, ...)` physically omits `"pii"` and `"is_minor"`.
  - **Unknown event check:** `promote-account` with `"unknown_evt"` returns `404 EVENT_NOT_FOUND`.
  - **AST purity test:** zero `fastapi`/`starlette` imports in `backend/app/v3_accounts/`, zero `app.repositories` imports in `backend/app/routers/v3_accounts.py`.

### Parallel Decoupling

- `feat/v3-w1-events` uses a defensive `auth_compat.py` until this PR merges; keep `Role.ADMIN` value strictly `"admin"` and `demo-admin-token` exact.
- `feat/v3-w1-frontend` calls exact JSON paths and response keys from `docs/api-contract.md` (`## V3 Platform Endpoints` — Wave 1).
- Do not copy code from `feat/v3-w1-events`; keep `events` table checks defensive.

## 4. Targets and Stop-Gates

- **Non-regression floor:** 100% pass across all 8 existing suites (`70 passed`) plus new `test_v3_w1_accounts.py`.
- **PII leak count:** `0` (`admin` never sees `pii`/`is_minor` on volunteer endpoints or `serialize_volunteer`).
- **Password safety:** `0` plaintext passwords or `password_hash` values in DB plaintext or API JSON responses.
- **Stop-gates (mandatory):**
  - If editing `backend/app/domain/models.py`, `config.py`, `security.py`, or `import_service.py` breaks any assertion in `test_m0_contract.py`, `test_m02_architecture.py`, or `test_be3_sqlite.py`, stop and report the exact failure instead of weakening existing tests.
  - If a dependency fails on Linux/Windows or any subtask stalls > 30 minutes, stop and escalate with measured options.

## 5. Verification, Negative Tests, and Evidence

Run from working directory `backend/` (using `.venv/bin/python` on Linux/macOS or `.venv/Scripts/python` on Windows):

1. Targeted suite: `.venv/bin/python -m pytest tests/test_v3_w1_accounts.py -v`
2. Full regression suite: `.venv/bin/python -m pytest -v`
3. Repo boundary checks (from repo root):
   - `git diff --check`
   - `git diff --name-only main...HEAD` (confirm zero changes in `frontend/**`, `backend/app/repositories/**`, `backend/app/m2_organizer/**`, `backend/app/m2_live/**`, `docs/**`)
   - Confirm `backend/data/event.db` is untouched / untracked (`git status --short`).

### Verification Evidence (PR Description / Handoff Summary — Script Output Only)

| Check | Result | Count / Metric | Evidence Command (CWD) |
| :--- | :--- | :--- | :--- |
| `test_v3_w1_accounts.py` | | | `.venv/bin/python -m pytest tests/test_v3_w1_accounts.py -v` (`backend/`) |
| Full backend suite | | | `.venv/bin/python -m pytest -v` (`backend/`) |
| Boundary & whitespace | | | `git diff --check && git diff --name-only main...HEAD` (repo root) |

### Cross-Team Handoff Note

Add a short PR note confirming:
- Exact account object fields returned by `GET/POST/PATCH /api/v1/admin/accounts` (and confirm `password_hash` omitted);
- `import_accounts_csv` expected CSV column headers and returned summary shape;
- How `volunteers.account_id` / `account_link_status` behaves after `POST /api/v1/import/volunteers` and `promote-account`;
- Confirmation that `Role.ADMIN` is added cleanly and `demo-admin-token` is active for integration with `feat/v3-w1-events`.

## 6. Don't

- Do NOT edit `frontend/**`, `backend/app/repositories/**`, `backend/app/m2_organizer/**`, `backend/app/m2_live/**`, `backend/app/v3_events/**`, `docs/**`, `backend/requirements.txt`, or `start.py`.
- Do NOT allow `Role.ORGANIZER`, `Role.COORDINATOR`, or `Role.VOLUNTEER` to mutate `accounts`.
- Do NOT grant `Role.ADMIN` access to `pii` or `is_minor` on `/api/v1/volunteers`.
- Do NOT add external password-hashing or ORM packages.
- Do NOT weaken or delete assertions in existing test suites.

## 7. Delivery and Honest Handoff

1. **Pre-handoff checks:** `git diff --check` and `git status --short` (repo root), `.venv/bin/python -m pytest -v` (`backend/`).
2. **Honest reporting:** Paste verbatim command outputs into the verification table; list any unexecuted check under `NOT RUN` with the reason.
3. **Git / PR handoff:** Commit workstreams `0 -> 1 -> 2 -> 3` to `feat/v3-w1-accounts`, push to `origin/feat/v3-w1-accounts`, and open a PR into `main`. **Do not merge your own PR**, even if all checks are green.
