# Task V3-W2-GOVERNANCE: Charter, Anonymous Complaints, Cross-Event Volunteer Dossier, Certificate & Wave 2 Global Middleware Exemptions

> **Hard Guards (read before planning):**
> - **Responsibility boundary:** You own `backend/app/v3_governance/`, `backend/app/routers/v3_governance.py`, `backend/tests/test_v3_w2_governance.py`, strictly bounded additive edits to `backend/app/v3_events/middleware.py`, `backend/app/routers/volunteers.py`, and the `# V3 W2 Governance` wiring block in `backend/app/dependencies.py` and `backend/app/main.py`. Do NOT edit `frontend/**`, `backend/app/v3_trainings/**`, `backend/app/routers/v3_trainings.py`, `backend/app/m2_live/**`, `backend/app/routers/m2_live.py`, `backend/app/domain/**`, `backend/app/repositories/**`, `backend/app/services/**`, `backend/app/m2_organizer/**`, `backend/app/v3_accounts/**`, `docs/**`, `backend/requirements.txt`, or `start.py`.
> - **No new dependencies or paid external APIs:** Everything runs 100% offline using Python 3.10+ stdlib (`sqlite3`, `hashlib`, `secrets`, `json`, `datetime`) and existing `backend/requirements.txt`.
> - **Strict PII, anonymity, and anti-self-moderation barriers:** Complaint responses MUST NEVER return `reporter_hash`, reporter username, email, or account ID. Complaints targeting `admin` are strictly `organizer`-only, stored **append-only**, physically excluded from the targeted `admin`'s `GET /api/v1/admin/complaints` listing, and blocked from self-moderation with `403 SELF_MODERATION_FORBIDDEN`. Operational volunteer `pii` on `/api/v1/volunteers/{id}/dossier` is returned **exclusively** to an `organizer` assigned to `event_id` in `event_staff`, strictly scoped to that single `event_id`.
> - **Database & Windows file-lock safety:** Automated tests (`pytest`) must never read or write `backend/data/event.db`. Always close `SQLiteRepository` connections cleanly in tests.

**Repository:** `NELL_DEV` (local monorepo, `origin` on GitHub)
**Baseline:** `main @ da809e0` (V3 Wave 1 merged + null-handling fix; `86 passed, 1 warning` backend pytest; frontend `tsc --noEmit` & `npm run build` green)
**Status:** This contract specifies future work; it does not mean the work is implemented or tested.
**Owner / Branch:** Person 1 (Backend A) | `feat/v3-w2-governance`
**Parallel In-Flight Branches:** `feat/v3-w2-trainings-reminders` (Person 2 — Backend B) and `feat/v3-w2-frontend` (Person 3 — Frontend)

Read first: `docs/api-contract.md` (`## V3 Platform Endpoints` — Wave 2 Charter/Complaints/Dossier/Certificate + Conventions), `docs/backend-contracts.md` (Sections 2.2, 2.3, 3.3, 4), `docs/requirements.md` (`REQ-V3-05`, `REQ-V3-06`), `docs/ufd.md` (`UC-21`, `UC-22`), `backend/app/v3_events/middleware.py`, `backend/app/v3_events/store.py`, `backend/app/v3_events/auth_compat.py`, `backend/app/v3_accounts/store.py`, `backend/app/routers/volunteers.py`, `backend/app/dependencies.py`, `backend/app/main.py`, `backend/tests/test_m02_architecture.py`.

---

## 1. Responsibility Boundary and Invariants

- **Owned paths (you may edit or create):**
  - `backend/app/v3_events/middleware.py` (strictly additive global Wave 2/3 route exemptions in `_is_middleware_excluded_path` and `/volunteers/*/dossier` staff-check exemption in `_is_staff_check_exempt_path`; keep `except DomainError` untouched)
  - `backend/app/routers/volunteers.py` (single-owner Wave 1 carryover per Rule 2 of `docs/backend-contracts.md`: inject `V3GovernanceService` via `Depends(get_v3_governance_service)` with zero `app.repositories` imports to enrich `GET /api/v1/volunteers` items and `GET /api/v1/volunteers/{volunteer_id}` with non-PII `account_id` and `account_link_status`)
  - `backend/app/dependencies.py` (additive `# V3 W2 Governance` wiring block ONLY: `_v3_governance_store`, `_v3_governance_service`, `get_v3_governance_service()`)
  - `backend/app/main.py` (additive `# V3 W2 Governance` router registration ONLY)
  - **New files to create:**
    - `backend/app/v3_governance/__init__.py`
    - `backend/app/v3_governance/errors.py`
    - `backend/app/v3_governance/schemas.py`
    - `backend/app/v3_governance/store.py`
    - `backend/app/v3_governance/service.py`
    - `backend/app/routers/v3_governance.py`
    - `backend/tests/test_v3_w2_governance.py`
- **Untouched / single-owner paths (decision gate required before any edit):**
  - `frontend/**` (owned by `feat/v3-w2-frontend`)
  - `backend/app/v3_trainings/**`, `backend/app/routers/v3_trainings.py`, `backend/app/m2_live/**`, `backend/app/routers/m2_live.py`, `backend/app/services/schedule_view.py` (owned by `feat/v3-w2-trainings-reminders`)
  - `backend/app/domain/**`, `backend/app/repositories/**`, `backend/app/services/**` (all frozen for Backend A; `StoragePort` 15 signatures stay unchanged)
  - `backend/app/m2_organizer/**`, `backend/app/v3_accounts/**`
  - `backend/app/v3_events/store.py`, `backend/app/v3_events/service.py`, `backend/app/v3_events/schemas.py`, `backend/app/v3_events/errors.py`, `backend/app/v3_events/auth_compat.py`
  - `backend/app/routers/auth.py`, `backend/app/routers/checkin.py`, `backend/app/routers/dev.py`, `backend/app/routers/imports.py`, `backend/app/routers/schedule.py`, `backend/app/routers/shifts.py`, `backend/app/routers/m2_organizer.py`, `backend/app/routers/v3_accounts.py`, `backend/app/routers/v3_events.py`
  - `backend/tests/test_m0_contract.py`, `backend/tests/test_m02_architecture.py`, `backend/tests/test_be3_sqlite.py`
  - `backend/requirements.txt`, `docs/**`, `start.py`
- **Code and repo invariants:**
  - All backend tests remain green from CWD `backend/`: `.venv/bin/python -m pytest -v`.
  - **AST architectural rules:** `backend/app/domain/` stays pure stdlib; `backend/app/v3_governance/` contains zero `fastapi`/`starlette` imports; `backend/app/routers/v3_governance.py` and `backend/app/routers/volunteers.py` contain zero `app.repositories` imports.
  - **Reuse existing error classes (Rule 4 of `docs/backend-contracts.md`):** define ONLY `ComplaintNotFoundError` and `SelfModerationForbiddenError` in `v3_governance/errors.py`; import `DomainError`, `ForbiddenError`, `ValidationDomainError`, `VolunteerNotFoundError` from `app.domain.errors`, `AccountNotFoundError` from `app.v3_accounts.errors`, and `EventAccessDeniedError` / `EventNotFoundError` from `app.v3_events.errors`.
  - **Optional string nullability (Rule 6 of `docs/backend-contracts.md`):** all optional string request fields (`event_id`, `resolution_note`) accept `Optional[str] = None`, never failing with `422 VALIDATION_ERROR` on explicit `null`.
  - **No hand-typed metrics:** every test count and command outcome in the PR summary comes verbatim from command output.
  - **Frozen stack:** Python 3.10+, FastAPI, Pydantic v2, stdlib `sqlite3`. Use separate git worktrees if running parallel local agents.
  - Commit in small logical steps (one commit per numbered workstream).

## 2. Goal, Grounding, and Settled Decisions

Implement V3 Wave 2 Governance (`REQ-V3-05`, `REQ-V3-06`) — versioned platform Charter, anonymous Complaints with `admin` append-only anti-self-moderation, cross-event Volunteer Dossier (with neutral experience tiers and strict peer vs assigned-organizer scoping), printable Hours Certificate — plus the two single-owner Wave 1 carryovers assigned in `docs/backend-contracts.md`: global Wave 2/3 route exemptions in `EventScopeMiddleware` and `account_id`/`account_link_status` enrichment on `/api/v1/volunteers` responses.

### Baseline Snapshot

- `main @ da809e0`: `86 passed, 1 warning` across all backend pytest suites.
- `backend/app/v3_events/middleware.py` currently only excludes `/admin*` and `/events*` (except `/events/log`) in `_is_middleware_excluded_path`; Wave 2/3 global routes (`/charter`, `/complaints*`, `/trainings*`, `/staff/*`, `/community/*`, `/volunteer/me/certificate`) and self-scoped `/volunteers/{id}/dossier` would falsely trigger `403 EVENT_ACCESS_DENIED` for `organizer`/`coordinator` users not in `evt_default`'s `event_staff`.
- `volunteers.account_id` and `volunteers.account_link_status` exist in SQLite (added in Wave 1), but `GET /api/v1/volunteers` and `GET /api/v1/volunteers/{id}` do not yet serialize them.

### Settled Decisions (Do Not Re-Research)

- **Global route exemptions (Rule 5 of `docs/backend-contracts.md`):** Exclude `/api/v1/charter`, `/api/v1/complaints`, `/api/v1/complaints/*`, `/api/v1/trainings`, `/api/v1/trainings/*`, `/api/v1/staff/*`, `/api/v1/community/*`, and `/api/v1/volunteer/me/certificate` in `_is_middleware_excluded_path`. For `/api/v1/volunteers/{volunteer_id}/dossier`, keep it inside middleware event-id validation (`404 EVENT_NOT_FOUND` on unknown `?event_id=`) and add it to `_is_staff_check_exempt_path` so `organizer` access scoping runs inside `V3GovernanceService.get_volunteer_dossier`.
- **Single-owner enrichment on `routers/volunteers.py`:** Enrich the serialized dicts returned by `schedule_view.list_volunteers` and `schedule_view.get_volunteer_detail` inside `backend/app/routers/volunteers.py` via `V3GovernanceService` instead of modifying `schedule_view.py` (which belongs to `feat/v3-w2-trainings-reminders`) or `serialization.py` / `security.py` / `domain/models.py`.
- **No complaint reporter exposure:** Hash reporter identity as `sha256(f"{server_salt}:{caller_key}")` using a persistent or instance-level secret salt (`reporter_hash TEXT NOT NULL`). Never include `reporter_hash` or any reporter field in any HTTP response or log payload.
- **No punitive volunteer ratings:** Use deterministic neutral experience tiers (`newcomer`, `active`, `mentor`) only — never star ratings, rejection scores, or cross-event organizer notes.
- **Defensive training-badge query for parallel decoupling:** When `training_completions` or `trainings` tables do not yet exist on this branch standalone, `list_opted_in_trainings` checks `sqlite_master` and returns `[]` without raising.

## 3. Ordered Workstreams

Execute in strict order: `0 -> 1 -> 2 -> 3`. Commit after each numbered workstream.

### 0. Middleware Global Route Exemptions, Errors, Store & Tables (`charter_documents`, `complaints`)

- Update `backend/app/v3_events/middleware.py`:
  - In `_is_middleware_excluded_path(path)`: return `True` for:
    - `path == f"{API_PREFIX}/charter"`
    - `path == f"{API_PREFIX}/complaints" or path.startswith(f"{API_PREFIX}/complaints/")`
    - `path == f"{API_PREFIX}/trainings" or path.startswith(f"{API_PREFIX}/trainings/")`
    - `path.startswith(f"{API_PREFIX}/staff/")`
    - `path.startswith(f"{API_PREFIX}/community/")`
    - `path == f"{API_PREFIX}/volunteer/me/certificate"`
  - In `_is_staff_check_exempt_path(path)`: return `True` when `path.startswith(f"{API_PREFIX}/volunteers/") and path.endswith("/dossier")`.
  - Keep existing `except DomainError as exc:` handler unchanged.
- Create `backend/app/v3_governance/__init__.py` and `backend/app/v3_governance/errors.py`:
  - `ComplaintNotFoundError(DomainError)` -> `code = "COMPLAINT_NOT_FOUND"`, `http_status = 404`
  - `SelfModerationForbiddenError(DomainError)` -> `code = "SELF_MODERATION_FORBIDDEN"`, `http_status = 403`
- Create `backend/app/v3_governance/schemas.py` (Pydantic v2, zero `fastapi`/`starlette` imports):
  - `CharterUpdateRequest`: `title: str`, `content_md: str`
  - `ComplaintCreateRequest`: `target_role: Literal["organizer", "coordinator", "admin"]`, `target_account_id: str`, `event_id: Optional[str] = None`, `category: Literal["conduct", "fairness", "safety", "abuse_of_power", "other"]`, `body: str`
  - `ComplaintUpdateRequest`: `status: Literal["open", "reviewing", "resolved"]`, `resolution_note: Optional[str] = None`
- Create `backend/app/v3_governance/store.py` (sharing `SQLiteRepository._conn`, `_lock`, `_transaction()`, zero `fastapi`/`starlette` imports):
  - Idempotently create `charter_documents`: `id TEXT PRIMARY KEY NOT NULL`, `version INTEGER NOT NULL`, `title TEXT NOT NULL`, `content_md TEXT NOT NULL`, `updated_by_account_id TEXT`, `updated_at TEXT NOT NULL`. Seed `id = "default"`, `version = 1` with a concise default Volunteer Platform Code of Conduct when empty.
  - Idempotently create `complaints`: `id INTEGER PRIMARY KEY AUTOINCREMENT`, `event_id TEXT`, `target_role TEXT NOT NULL`, `target_account_id TEXT NOT NULL`, `category TEXT NOT NULL`, `body TEXT NOT NULL`, `reporter_hash TEXT NOT NULL`, `is_append_only INTEGER NOT NULL DEFAULT 0`, `status TEXT NOT NULL DEFAULT 'open'`, `resolution_note TEXT`, `reviewed_by_account_id TEXT`, `created_at TEXT NOT NULL`, `updated_at TEXT NOT NULL`, plus indexes `idx_complaints_status_created` on `(status, created_at DESC)`, `idx_complaints_target_account` on `(target_account_id)`, and `idx_complaints_target_role` on `(target_role)`.
  - Implement `get_volunteer_account_links(event_id: str) -> dict[str, tuple[Optional[str], str]]` reading `id, account_id, account_link_status` from `volunteers` scoped by `event_id`.
  - Implement defensive `list_opted_in_trainings(account_id: str) -> list[dict[str, str]]`: inspect `sqlite_master` for both `trainings` and `training_completions`; if both exist, query `training_id, title, category, completed_at` where `account_id = ? AND show_badge = 1` ordered by `completed_at DESC`; otherwise return `[]`.

### 1. Charter & Anonymous Complaints Service and Endpoints

- Implement in `backend/app/v3_governance/service.py` and expose via `backend/app/routers/v3_governance.py` (zero `app.repositories` imports):
  - `GET /api/v1/charter` (Public, `200`): returns `CharterDocument` `{ id, version, title, content_md, updated_by_account_id, updated_at }`.
  - `PUT /api/v1/admin/charter` (`admin`, `200`): validates stripped `title` and `content_md` are non-empty (else `422 VALIDATION_ERROR`); increments `version` atomically inside `_transaction()`; sets `updated_by_account_id = caller.account_id or caller.user_id`; returns updated `CharterDocument`.
  - `GET /api/v1/complaints/targets` (Authenticated, `200`, optional `?event_id=`): returns `{ items: [{ account_id, display_name, role, event_id }] }` with zero PII (`email`, `phone`, `password_hash` omitted). Excludes caller's own `account_candidate_ids()`. Includes active `role == "admin"` accounts **ONLY** when `caller.role == "organizer"`. Includes curated `organizer`/`coordinator` staff from `event_staff` (filtered to `event_id` when supplied, validating event existence if provided -> `404 EVENT_NOT_FOUND`).
  - `POST /api/v1/complaints` (Authenticated, `201`): validates stripped `body` length is `10..4000` (else `422 VALIDATION_ERROR`). Verifies `target_account_id` exists in `accounts` (`404 ACCOUNT_NOT_FOUND`) with `role == target_role` (else `422 VALIDATION_ERROR`). If `target_role == "admin"`: requires `caller.role == "organizer"` (else `403 FORBIDDEN`) and sets `is_append_only = 1`; otherwise `is_append_only = 0`. Computes `reporter_hash = sha256(f"{salt}:{caller_key}")` (server-side only). Returns `{ id, complaint_id, status: "open", is_append_only, created_at }` with `id == complaint_id`.
  - `GET /api/v1/admin/complaints` (`admin`, `200`): query `status?`, `target_role?`, `event_id?`, `limit: int = 100` (clamped `1..200`). Validates `status`/`target_role` literals if provided (`422 VALIDATION_ERROR`). Physically excludes any row where `target_account_id` is in `caller.account_candidate_ids()` or `caller.staff_candidate_ids()`. Joins `accounts.display_name` as `target_display_name`. Never returns `reporter_hash` or any reporter field. Returns `{ total, items: ComplaintItem[] }`.
  - `PATCH /api/v1/admin/complaints/{complaint_id}` (`admin`, `200`): if missing -> `404 COMPLAINT_NOT_FOUND`. If `target_account_id` matches caller's candidate IDs -> `403 SELF_MODERATION_FORBIDDEN`. Updates ONLY `status`, `resolution_note` (explicit `null` clears it), `reviewed_by_account_id`, and `updated_at`; NEVER deletes or overwrites `body`, `target_role`, `target_account_id`, or `is_append_only`. Returns full updated `ComplaintItem`.

### 2. Cross-Event Volunteer Dossier, Certificate & Volunteer Account-Link Enrichment

- Implement in `backend/app/v3_governance/service.py` and expose via `backend/app/routers/v3_governance.py`:
  - `GET /api/v1/volunteers/{volunteer_id}/dossier` (Authenticated, `200`, optional `?event_id=` defaulting to `evt_default`):
    - If `volunteer_id == "me"`: allow only `caller.role == "volunteer"` (else `404 VOLUNTEER_NOT_FOUND`); resolve caller's volunteer row in active `event_id` (via `caller.volunteer_id` or `volunteers.account_id`), falling back to any linked volunteer row across events for that `account_id` when not enrolled in active `event_id`.
    - For concrete `volunteer_id`: resolve row in active `event_id` (`404 VOLUNTEER_NOT_FOUND` if missing; note organizer check below).
    - **Organizer scoping:** when `caller.role == "organizer"`, verify caller is in `event_staff` for `event_id` with `staff_role = "organizer"` AND the target volunteer row belongs to `event_id`; otherwise raise `403 EVENT_ACCESS_DENIED`.
    - **Cross-event aggregation:** if the resolved volunteer row has `account_id` not `None`, aggregate across ALL `volunteers` rows linked to that `account_id`; otherwise compute strictly for that single `volunteer_id` (`opted_in_trainings = []`).
      - `total_verified_hours`: rounded sum (`2` decimals) of `assignments.worked_hours` where `checkin_status IN ('present', 'late')`.
      - `completed_shifts_count`: count of assignments where `checkin_status IN ('present', 'late')`.
      - `events_count`: count of distinct `event_id` values across those linked `volunteers` rows.
      - `experience_tier`: `"mentor"` if `events_count >= 3` or `total_verified_hours >= 20.0`, `"active"` if `events_count >= 1` and `completed_shifts_count >= 1`, else `"newcomer"` (if linked account has a higher persisted tier, preserve the higher tier).
    - **Strict role projection:**
      - `volunteer`, `coordinator`, `admin` -> `scope: "peer"`, exact `PeerDossier` fields (`volunteer_id`, `account_id`, `display_name`, `avatar_url`, `experience_tier`, `total_verified_hours`, `events_count`, `completed_shifts_count`, `opted_in_trainings`, `scope`) with ZERO `pii`, ZERO `notes`, ZERO `organizer_event_context`.
      - Authorized `organizer` -> `scope: "organizer"` plus `organizer_event_context: { event_id, notes, preferred_post, shifts_in_event: [{ shift_id, day, start_time, end_time, post_name, checkin_status, worked_hours }], pii }` strictly scoped to `event_id` (`pii` is `VolunteerPII` dict or `null` when `pii_present == 0`; foreign event notes/PII are excluded).
  - `GET /api/v1/volunteer/me/certificate` (`volunteer`, `200`): aggregates verified hours across all events linked to caller's `account_id` (or caller's single `volunteer_id` if unlinked), returning `{ certificate_id, generated_at, account_id, volunteer_name, experience_tier, total_verified_hours, events_count, completed_shifts_count, events: [{ event_id, event_title, start_date, end_date, verified_hours, shifts_completed }], opted_in_trainings: [{ training_id, title, completed_at }] }` with zero third-party PII.
- Wire `account_id` / `account_link_status` enrichment in `backend/app/routers/volunteers.py`:
  - Call `governance.enrich_volunteers_payload(payload)` in `list_volunteers` and `governance.enrich_volunteer_detail(payload)` in `get_volunteer` (using `get_active_event_id()` inside the service, NEVER importing `app.repositories` in the router). Preserve existing PII stripping 100%.
- Wire `# V3 W2 Governance` block in `backend/app/dependencies.py` and include `v3_governance.router` in `backend/app/main.py`.

### 3. Tests (`backend/tests/test_v3_w2_governance.py`)

- **New file to create:** `backend/tests/test_v3_w2_governance.py` (using isolated `tmp_path` SQLite DB, closing repo cleanly) covering:
  - **Charter:** public `GET /api/v1/charter` returns `version == 1`; `admin` `PUT /api/v1/admin/charter` increments to `version == 2`; `organizer`, `coordinator`, and `volunteer` get `403 FORBIDDEN`; blank title/content gets `422 VALIDATION_ERROR`.
  - **Complaints targets:** `volunteer` and `coordinator` see event staff targets and ZERO `admin` targets; `organizer` sees `admin` targets too; zero `email`, `phone`, or `password_hash` in response text.
  - **Complaints submission & anti-self-moderation:**
    - `volunteer` files complaint against `organizer`/`coordinator` (`201`, `is_append_only is False`, `id == complaint_id`).
    - `volunteer` and `coordinator` filing with `target_role="admin"` receive `403 FORBIDDEN`.
    - `organizer` files complaint against `admin_1` (`201`, `is_append_only is True`).
    - `admin_1` calls `GET /api/v1/admin/complaints` -> complaint against `admin_1` is absent.
    - `admin_1` calls `PATCH /api/v1/admin/complaints/{id}` -> `403 SELF_MODERATION_FORBIDDEN`.
    - Second admin `admin_2` sees the complaint (with zero `reporter_hash` and zero reporter username/email in `response.text`), transitions `open -> reviewing -> resolved` with `resolution_note` (and verifies explicit `resolution_note: null` clears it), while `body` and `is_append_only` stay unchanged.
    - Missing complaint ID returns `404 COMPLAINT_NOT_FOUND`.
  - **Dossier & Certificate:**
    - Peer view (`volunteer`, `coordinator`, `admin`) returns `scope == "peer"`, zero `pii`, zero `notes`, zero `organizer_event_context`; `volunteer_id == "me"` works for authenticated volunteer and returns `404 VOLUNTEER_NOT_FOUND` for non-volunteer.
    - Cross-event aggregation across 2 events linked to one `account_id` sums verified hours (`present`/`late` only, excluding `absent`/`pending`) and sets `events_count == 2`.
    - Defensive `opted_in_trainings`: works cleanly when `training_completions` table does not exist (`[]`); when `trainings` + `training_completions` exist with `show_badge=1` and `show_badge=0`, only `show_badge=1` appears.
    - Assigned `organizer` on `event_1` gets `scope == "organizer"` with `organizer_event_context` and `pii` strictly from `event_1` (notes from `event_2` absent); unassigned `organizer` gets `403 EVENT_ACCESS_DENIED`.
    - `GET /api/v1/volunteer/me/certificate` returns accurate per-event breakdown and zero third-party PII; non-volunteers get `403 FORBIDDEN`.
  - **Wave 1 carryovers:**
    - `GET /api/v1/volunteers` and `GET /api/v1/volunteers/{id}` include `account_id` and `account_link_status` (`"linked"` / `"unlinked"`), while still omitting `"pii"` for `coordinator`.
    - Newly created `organizer` NOT assigned to `evt_default` succeeds on `/api/v1/charter`, `/api/v1/complaints/targets`, and `/api/v1/complaints` (no false `403 EVENT_ACCESS_DENIED`).
  - **AST purity test:** zero `fastapi`/`starlette` imports in `backend/app/v3_governance/`; zero `app.repositories` imports in `backend/app/routers/v3_governance.py` and `backend/app/routers/volunteers.py`.

### Parallel Decoupling

- `feat/v3-w2-trainings-reminders` owns `trainings` and `training_completions` tables, `m2_live`, and `schedule_view.py`. Keep `list_opted_in_trainings` defensive via `sqlite_master` so this branch works standalone and integrates cleanly upon merge.
- Only `backend/app/dependencies.py` and `backend/app/main.py` are shared additive merge seams (`# V3 W2 Governance` block vs `# V3 W2 Trainings & Reminders` block).
- `feat/v3-w2-frontend` calls exact routes and response shapes from `docs/api-contract.md` (`## V3 Platform Endpoints` — Wave 2).

## 4. Targets and Stop-Gates

- **Non-regression floor:** 100% pass across all existing suites (`86 passed`) plus new `test_v3_w2_governance.py`.
- **Anonymity & PII leak count:** `0` (`reporter_hash` and reporter identity never returned; `pii` never returned on peer dossier, certificate, complaint targets, or admin complaints; foreign event notes never leaked).
- **Stop-gates (mandatory):**
  - If editing `backend/app/v3_events/middleware.py` or `backend/app/routers/volunteers.py` breaks any assertion in `test_m0_contract.py`, `test_m02_architecture.py`, `test_be3_sqlite.py`, or `test_v3_w1_events.py`, stop and report the exact failure instead of weakening existing tests.
  - If a required contract change contradicts `docs/api-contract.md` or `docs/backend-contracts.md`, stop and escalate with the exact mismatch.
  - If any subtask stalls > 30 minutes, stop and escalate with measured options.

## 5. Verification, Negative Tests, and Evidence

Run backend tests from working directory `backend/` (using `.venv/bin/python` on Linux/macOS or `.venv/Scripts/python` on Windows):

1. Targeted suite: `.venv/bin/python -m pytest tests/test_v3_w2_governance.py -v`
2. Full regression suite: `.venv/bin/python -m pytest -v`
3. Boundary checks (from repo root):
   - `git diff --check`
   - `git diff --name-only main...HEAD` (confirm zero changes in `frontend/**`, `backend/app/domain/**`, `backend/app/repositories/**`, `backend/app/services/**`, `backend/app/m2_live/**`, `backend/app/m2_organizer/**`, `backend/app/v3_accounts/**`, `docs/**`)
   - Confirm `backend/data/event.db` is untouched / untracked (`git status --short`).

### Verification Evidence (PR Description / Handoff Summary — Script Output Only)

| Check | Result | Count / Metric | Evidence Command (CWD) |
| :--- | :--- | :--- | :--- |
| `test_v3_w2_governance.py` | | | `.venv/bin/python -m pytest tests/test_v3_w2_governance.py -v` (`backend/`) |
| Full backend suite | | | `.venv/bin/python -m pytest -v` (`backend/`) |
| Boundary & whitespace | | | `git diff --check && git diff --name-only main...HEAD` (repo root) |

### Cross-Team Handoff Note

Add a short PR note confirming:
- All Wave 2/3 global prefixes added to `backend/app/v3_events/middleware.py` (including `/charter`, `/complaints*`, `/trainings*`, `/staff/*`, `/community/*`, `/volunteer/me/certificate`, and staff-exempt `/volunteers/*/dossier`);
- `GET /api/v1/volunteers` and `GET /api/v1/volunteers/{id}` now include `account_id` and `account_link_status`;
- Exact response shapes for Charter, Complaints (`id` + `complaint_id`, zero `reporter_hash`), Dossier (`scope: "peer" | "organizer"`), and Certificate.

## 6. Don't

- Do NOT edit `frontend/**`, `backend/app/v3_trainings/**`, `backend/app/routers/v3_trainings.py`, `backend/app/m2_live/**`, `backend/app/routers/m2_live.py`, `backend/app/domain/**`, `backend/app/repositories/**`, `backend/app/services/**`, `docs/**`, `backend/requirements.txt`, or `start.py`.
- Do NOT expose `reporter_hash` or any reporter identifier in any response or log entry.
- Do NOT allow `admin` to view or mutate complaints where `target_account_id` matches the caller.
- Do NOT allow deletion or body modification of complaints (especially `is_append_only = 1`).
- Do NOT weaken or delete assertions in existing test suites.

## 7. Delivery and Honest Handoff

1. **Pre-handoff checks:** `git diff --check` and `git status --short` (repo root), `.venv/bin/python -m pytest -v` (`backend/`).
2. **Honest reporting:** Paste verbatim command outputs into the verification table; list any unexecuted check under `NOT RUN` with the reason.
3. **Git / PR handoff:** Commit workstreams `0 -> 1 -> 2 -> 3` to `feat/v3-w2-governance`, push to `origin/feat/v3-w2-governance`, and open a PR into `main`. **Do not merge your own PR**, even if all checks are green.
