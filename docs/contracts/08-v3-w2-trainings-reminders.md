# Task V3-W2-TRAININGS-REMINDERS: Voluntary Anonymous Trainings, 72h/24h Reminders, Confirmation Tracking & Staffing Alerts

> **Hard Guards (read before planning):**
> - **Responsibility boundary:** You own `backend/app/v3_trainings/`, `backend/app/routers/v3_trainings.py`, `backend/tests/test_v3_w2_trainings_reminders.py`, strictly bounded additive edits to `backend/app/m2_live/store.py`, `backend/app/m2_live/service.py`, `backend/app/routers/m2_live.py`, `backend/app/services/schedule_view.py`, and the `# V3 W2 Trainings & Reminders` wiring block in `backend/app/dependencies.py` and `backend/app/main.py`. Do NOT edit `frontend/**`, `backend/app/v3_governance/**`, `backend/app/routers/v3_governance.py`, `backend/app/routers/volunteers.py`, `backend/app/v3_events/middleware.py`, `backend/app/domain/**`, `backend/app/repositories/**`, `backend/app/services/security.py`, `backend/app/services/serialization.py`, `backend/app/services/scheduler.py`, `backend/app/services/checkin.py`, `backend/app/services/import_service.py`, `backend/app/m2_organizer/**`, `backend/app/v3_accounts/**`, `docs/**`, `backend/requirements.txt`, or `start.py`.
> - **No new dependencies or paid external APIs:** Everything runs 100% offline using Python 3.10+ stdlib (`sqlite3`, `hashlib`, `secrets`, `json`, `datetime`) and existing `backend/requirements.txt`. Zero SMTP/email gateways.
> - **Anonymity & PII barriers:** Training completions store `account_id = NULL` by default when `show_badge` is `false`; `completion_hash` is strictly server-side and never returned in any API response. `POST /api/v1/shifts/{shift_id}/reminders` `mailto_digest` and all `notifications` rows MUST contain **zero volunteer email addresses, phone numbers, ages, or `is_minor` flags** for every role (including `organizer` and `admin`).
> - **Database & Windows file-lock safety:** Automated tests (`pytest`) must never read or write `backend/data/event.db`. Always close `SQLiteRepository` connections cleanly in tests.

**Repository:** `NELL_DEV` (local monorepo, `origin` on GitHub)
**Baseline:** `main @ da809e0` (V3 Wave 1 merged + null-handling fix; `86 passed, 1 warning` backend pytest; frontend `tsc --noEmit` & `npm run build` green)
**Status:** This contract specifies future work; it does not mean the work is implemented or tested.
**Owner / Branch:** Person 2 (Backend B) | `feat/v3-w2-trainings-reminders`
**Parallel In-Flight Branches:** `feat/v3-w2-governance` (Person 1 — Backend A) and `feat/v3-w2-frontend` (Person 3 — Frontend)

Read first: `docs/api-contract.md` (`## V3 Platform Endpoints` — Wave 2 Trainings + 72h/24h Reminders/Notifications + Conventions), `docs/backend-contracts.md` (Sections 2.2, 2.3, 3.3, 4), `docs/requirements.md` (`REQ-V3-07`, `REQ-V3-08`), `docs/ufd.md` (`UC-23`, `UC-24`), `backend/app/m2_live/store.py`, `backend/app/m2_live/service.py`, `backend/app/routers/m2_live.py`, `backend/app/services/schedule_view.py`, `backend/app/dependencies.py`, `backend/app/main.py`, `backend/tests/test_m2_live.py`, `backend/tests/test_m02_architecture.py`.

---

## 1. Responsibility Boundary and Invariants

- **Owned paths (you may edit or create):**
  - `backend/app/m2_live/store.py` (strictly additive: ensure `notifications` columns `category`, `recipient_account_id`, `shift_id` + index `(event_id, category)`; optional defaulted kwargs on `insert_notification` and `list_notifications`; add `event_id`, `category`, `shift_id` to `_row_to_notification` while preserving all existing M2 fields)
  - `backend/app/m2_live/service.py` (strictly additive: pass/validate optional `event_id` and `category` in `list_notifications`; emit `category="staffing_alert"` + `shift_id` notifications to both `organizer` and `coordinator` on understaffed `drop_shift` and full `signup_for_shift`, while keeping `len(org_notifs) == 1` on `swap_volunteer`)
  - `backend/app/routers/m2_live.py` (strictly additive: optional `event_id` and `category` query params on `GET /api/v1/notifications`)
  - `backend/app/services/schedule_view.py` (single-owner Wave 2 serializer update per Rule 2 of `docs/backend-contracts.md`: optional `confirmation_lookup: Optional[ConfirmationLookupPort] = None` attaching `confirmation_status` and `confirmed_at` on `GET /api/v1/shifts` and `GET /api/v1/volunteer/my-schedule`)
  - `backend/app/dependencies.py` (additive `# V3 W2 Trainings & Reminders` wiring block ONLY: `_v3_trainings_store`, `_v3_trainings_service`, pass `confirmation_lookup=_v3_trainings_store` into `ScheduleViewService`, `get_v3_trainings_service()`)
  - `backend/app/main.py` (additive `# V3 W2 Trainings & Reminders` router registration ONLY)
  - **New files to create:**
    - `backend/app/v3_trainings/__init__.py`
    - `backend/app/v3_trainings/errors.py`
    - `backend/app/v3_trainings/schemas.py`
    - `backend/app/v3_trainings/store.py`
    - `backend/app/v3_trainings/service.py`
    - `backend/app/routers/v3_trainings.py`
    - `backend/tests/test_v3_w2_trainings_reminders.py`
- **Untouched / single-owner paths (decision gate required before any edit):**
  - `frontend/**` (owned by `feat/v3-w2-frontend`)
  - `backend/app/v3_governance/**`, `backend/app/routers/v3_governance.py`, `backend/app/routers/volunteers.py`, `backend/app/v3_events/middleware.py` (owned by `feat/v3-w2-governance`)
  - `backend/app/domain/**`, `backend/app/repositories/**` (`StoragePort` 15 signatures stay frozen)
  - `backend/app/services/security.py`, `backend/app/services/serialization.py`, `backend/app/services/scheduler.py`, `backend/app/services/checkin.py`, `backend/app/services/import_service.py`, `backend/app/services/ports.py`
  - `backend/app/m2_organizer/**`, `backend/app/v3_accounts/**`, `backend/app/v3_events/**`
  - `backend/tests/test_m0_contract.py`, `backend/tests/test_m02_architecture.py`, `backend/tests/test_m2_live.py`, `backend/tests/test_be3_sqlite.py`
  - `backend/requirements.txt`, `docs/**`, `start.py`
- **Code and repo invariants:**
  - All backend tests remain green from CWD `backend/`: `.venv/bin/python -m pytest -v`.
  - **AST architectural rules:** `backend/app/domain/` stays pure stdlib; `backend/app/v3_trainings/`, `backend/app/m2_live/`, and `backend/app/services/` contain zero `fastapi`/`starlette` imports; `backend/app/routers/v3_trainings.py` and `backend/app/routers/m2_live.py` contain zero `app.repositories` imports.
  - **Reuse existing error classes (Rule 4 of `docs/backend-contracts.md`):** define ONLY `TrainingNotFoundError`, `InvalidTrainingSchemaError`, and `ConfirmationLockedError` in `v3_trainings/errors.py`; reuse `DomainError`, `ForbiddenError`, `ValidationDomainError`, `ShiftNotFoundError`, `AssignmentNotFoundError`, and `VolunteerNotFoundError` from `app.domain.errors`.
  - **Optional string nullability (Rule 6 of `docs/backend-contracts.md`):** optional string fields (`description`, `review_note`, `tip`, `explanation`) accept `Optional[str] = None`; explicit `null` on `PATCH` clears nullable `description`.
  - **No hand-typed metrics:** every test count and command outcome in the PR summary comes verbatim from command output.
  - **Frozen stack:** Python 3.10+, FastAPI, Pydantic v2, stdlib `sqlite3`. Use separate git worktrees if running parallel local agents.
  - Commit in small logical steps (one commit per numbered workstream).

## 2. Goal, Grounding, and Settled Decisions

Implement V3 Wave 2 Trainings and Reminders (`REQ-V3-07`, `REQ-V3-08`): voluntary anonymous trainings with the canonical AI-authorable `TrainingContent` (`schema_version: 1`) validator and `admin` pre-moderation, 72h confirmation and 24h reminder triggers with PII-free `mailto_digest`, volunteer `confirmed`/`declined` tracking persisted on `/api/v1/shifts` and `/api/v1/volunteer/my-schedule`, and `event_id`/`category`/`shift_id` notification upgrades inside `m2_live`.

### Baseline Snapshot

- `main @ da809e0`: `86 passed, 1 warning` across all backend pytest suites.
- `notifications` table in `backend/app/m2_live/store.py` currently has `(id, recipient_role, recipient_volunteer_id, event_log_id, title, message, is_read, created_at, event_id)` and lacks `category`, `recipient_account_id`, and `shift_id`.
- `backend/tests/test_m2_live.py` asserts exact `len(org_notifs) == 1` after `swap_volunteer` and calls `list_notifications(actor_role=..., volunteer_id=..., unread_only=..., limit=...)` without `event_id` or `category`.

### Settled Decisions (Do Not Re-Research)

- **Deterministic keyed `completion_hash`:** Store `completion_hash = sha256(f"{server_salt}:{training_id}:{caller_key}")` with `UNIQUE (training_id, completion_hash)` on `training_completions` so `caller_completed` and idempotent `show_badge` toggling (`false <-> true`) never inflate `completion_count` even while `account_id IS NULL`.
- **Single-owner serializer edits:** Only this branch edits `backend/app/services/schedule_view.py` (with defaulted `confirmation_lookup=None` so isolated unit tests pass unchanged) and `backend/app/m2_live/store.py` / `service.py` / `routers/m2_live.py`. Do NOT edit `backend/app/v3_events/middleware.py` (owned by `feat/v3-w2-governance`).
- **Backward-compatible `m2_live` notifications:** Preserve all existing M2 keys (`id`, `recipient_role`, `recipient_volunteer_id`, `event_log_id`, `title`, `message`, `is_read`, `created_at`) alongside additive V3 keys (`event_id`, `category`, `shift_id`). Keep `swap_volunteer` emitting exactly 1 organizer notification (`category="swap"`, `shift_id=shift.id`).
- **PII-free `mailto_digest`:** Never query or embed volunteer email addresses or phone numbers in `POST /api/v1/shifts/{shift_id}/reminders`; return `{ subject, body, recipients_count }` safe for both `organizer` and `admin`.

## 3. Ordered Workstreams

Execute in strict order: `0 -> 1 -> 2 -> 3`. Commit after each numbered workstream.

### 0. Errors, `TrainingContent` Validator, Store & Tables (`trainings`, `training_completions`, `assignments` Columns)

- Create `backend/app/v3_trainings/__init__.py` and `backend/app/v3_trainings/errors.py`:
  - `TrainingNotFoundError(DomainError)` -> `code = "TRAINING_NOT_FOUND"`, `http_status = 404`
  - `InvalidTrainingSchemaError(DomainError)` -> `code = "INVALID_TRAINING_SCHEMA"`, `http_status = 422`
  - `ConfirmationLockedError(DomainError)` -> `code = "CONFIRMATION_LOCKED"`, `http_status = 409`
- Create `backend/app/v3_trainings/schemas.py` (Pydantic v2, zero `fastapi`/`starlette` imports):
  - Implement strict `validate_training_content(raw: Any) -> dict[str, Any]` converting any structural error into `InvalidTrainingSchemaError` (`422 INVALID_TRAINING_SCHEMA` with field path in `details`):
    - `schema_version == 1` (exact integer `1`, rejecting booleans)
    - `summary`: non-empty stripped string
    - `cards`: list with `1..30` items; each item has non-empty `id`, `title`, `body_md`, optional nullable `tip`
    - `quiz`: optional list (default `[]`) with `0..20` items; each item has non-empty `id`, `question`, `options` list length `>= 2` of non-empty strings, integer `correct_index` (not boolean) with `0 <= correct_index < len(options)`, optional nullable `explanation`
  - Request models: `TrainingCreateRequest` (`title`, `description: Optional[str] = None`, `category`, `duration_minutes`, `content: Any`, `submit_for_review: bool = True`), `TrainingUpdateRequest` (`title?`, `description?`, `category?`, `duration_minutes?`, `content?`, `submit_for_review?`), `TrainingReviewRequest` (`decision: Literal["published", "rejected"]`, `review_note: Optional[str] = None`), `TrainingCompleteRequest` (`quiz_answers: Optional[dict[str, int]] = None`, `show_badge: bool = False`), `ShiftReminderRequest` (`kind: Literal["confirmation_72h", "reminder_24h"]`), `ShiftConfirmRequest` (`status: Literal["confirmed", "declined"]`).
- Create `backend/app/v3_trainings/store.py` (sharing `SQLiteRepository._conn`, `_lock`, `_transaction()`, zero `fastapi`/`starlette` imports):
  - Idempotently create `trainings`: `id TEXT PRIMARY KEY NOT NULL`, `title TEXT NOT NULL`, `description TEXT`, `category TEXT NOT NULL`, `duration_minutes INTEGER NOT NULL`, `content_json TEXT NOT NULL`, `status TEXT NOT NULL`, `author_account_id TEXT NOT NULL`, `author_role TEXT NOT NULL`, `review_note TEXT`, `reviewed_by_account_id TEXT`, `created_at TEXT NOT NULL`, `updated_at TEXT NOT NULL`, plus indexes on `(status)` and `(category)`.
  - Idempotently create `training_completions`: `id INTEGER PRIMARY KEY AUTOINCREMENT`, `training_id TEXT NOT NULL REFERENCES trainings(id) ON DELETE CASCADE`, `completion_hash TEXT NOT NULL`, `account_id TEXT`, `show_badge INTEGER NOT NULL DEFAULT 0`, `completed_at TEXT NOT NULL`, `UNIQUE (training_id, completion_hash)`, plus index on `(account_id, show_badge)`.
  - Idempotently `ALTER TABLE assignments` (`PRAGMA table_info`) to add:
    - `confirmation_status TEXT NOT NULL DEFAULT 'unconfirmed'`
    - `confirmed_at TEXT`
    - `reminder_72h_sent_at TEXT`
    - `reminder_24h_sent_at TEXT`
  - Seed 1 concise published starter training (`id = "trn_orientation_basics"`, `status = "published"`, `category = "orientation"`) idempotently when `trainings` is empty.
  - Implement `get_confirmations_map(event_id: str) -> dict[tuple[str, str], tuple[str, Optional[str]]]` returning `(shift_id, volunteer_id) -> (confirmation_status, confirmed_at)` for `ScheduleViewService`.

### 1. Trainings Service & Endpoints (CRUD, Moderation, Anonymous Idempotent Completion)

- Implement in `backend/app/v3_trainings/service.py` and expose via `backend/app/routers/v3_trainings.py` (zero `app.repositories` imports):
  - `GET /api/v1/trainings` (Public / Authenticated, `200`, query `status?`, `category?`, `search?`): `admin` sees all statuses; `organizer` sees `"published"` plus own authored drafts/submissions; `volunteer`, `coordinator`, and public callers see `"published"` only. Returns `{ total, items: TrainingSummary[] }` where each summary includes `id`, `title`, `description`, `category`, `duration_minutes`, `status`, `author_account_id`, `author_role`, `review_note`, `completion_count`, `caller_completed`, `caller_show_badge`, `created_at`, `updated_at`.
  - `GET /api/v1/trainings/{training_id}` (Public / Authenticated, `200`): returns `TrainingDetail` (`TrainingSummary` + `content`). Missing or unauthorized non-published draft returns `404 TRAINING_NOT_FOUND`.
  - `POST /api/v1/trainings` (`admin`, `organizer`, `201`): validates `title` non-empty, `category` non-empty, `1 <= duration_minutes <= 600` (`422 VALIDATION_ERROR`), and `content` via `validate_training_content` (`422 INVALID_TRAINING_SCHEMA`). `admin` saves as `"published"`; `organizer` saves as `"pending_approval"` when `submit_for_review=True`, else `"draft"`. Returns `TrainingDetail`.
  - `PATCH /api/v1/trainings/{training_id}` (`admin`, authoring `organizer`, `200`): `404 TRAINING_NOT_FOUND` if missing; non-author `organizer` gets `403 FORBIDDEN`. Explicit `null` clears nullable `description`. Re-validates `content` if provided. If authoring `organizer` passes `submit_for_review=True` on a `"draft"` or `"rejected"` training, transitions status to `"pending_approval"`. Returns `TrainingDetail`.
  - `POST /api/v1/admin/trainings/{training_id}/review` (`admin`, `200`): sets `status = decision` (`"published"` or `"rejected"`), `review_note`, `reviewed_by_account_id`, `updated_at`. Returns `TrainingDetail`.
  - `POST /api/v1/trainings/{training_id}/complete` (`volunteer`, `200`): requires training exists with `status == "published"` (else `404 TRAINING_NOT_FOUND`). Computes deterministic `completion_hash = sha256(f"{server_salt}:{training_id}:{caller_key}")`. Scores submitted `quiz_answers` (`quiz_score = None` if quiz empty or no answers supplied, else count of exact matches; `quiz_total = len(quiz)`). Inside `_transaction()` under `RLock`, upserts on `(training_id, completion_hash)`: sets `account_id = caller.account_id` (falling back to `caller.user_id` only if `account_id` is absent) strictly when `show_badge` is `True`, and `account_id = NULL` when `show_badge` is `False`. Toggling `show_badge` `false <-> true <-> false` NEVER changes `completion_count`. Returns `{ training_id, completed: true, show_badge, quiz_score, quiz_total, completion_count }`.

### 2. 72h/24h Reminders, Volunteer Confirmation, Notifications Upgrade & Serializer Integration

- Expose in `backend/app/routers/v3_trainings.py`:
  - `POST /api/v1/shifts/{shift_id}/reminders` (`organizer`, `admin`, `200`): body `{ kind: "confirmation_72h" | "reminder_24h" }`. Resolves `shift` in active `event_id` (`404 SHIFT_NOT_FOUND`). Inside `_transaction()` under `RLock`, lists all assignments on that shift, updates `reminder_72h_sent_at` (for `confirmation_72h`) or `reminder_24h_sent_at` (for `reminder_24h`), and emits one in-app notification per assigned volunteer via `M2LiveStore.insert_notification` (`recipient_role="volunteer"`, `recipient_volunteer_id=display_vol_id`, `category="confirmation"` for 72h / `"shift"` for 24h, `shift_id=shift.id`, zero PII). Returns `{ shift_id, kind, sent_count, mailto_digest: { subject, body, recipients_count } }` with **zero** volunteer emails or phone numbers.
  - `POST /api/v1/volunteer/shifts/{shift_id}/confirm` (`volunteer`, `200`): body `{ status: "confirmed" | "declined" }`. Verifies shift (`404 SHIFT_NOT_FOUND`) and caller's assignment (`404 ASSIGNMENT_NOT_FOUND`). If `checkin_status != CheckinStatus.PENDING`, raises `ConfirmationLockedError` (`409 CONFIRMATION_LOCKED`). Updates `confirmation_status` and `confirmed_at` inside `_transaction()`. When `status == "declined"`, emits `category="staffing_alert"` notifications with `shift_id=shift.id` to BOTH `organizer` and `coordinator` (zero PII) and sets `alert_emitted = True`; when `"confirmed"`, `alert_emitted = False`. Returns `{ shift_id, volunteer_id, confirmation_status, confirmed_at, alert_emitted }`.
- Upgrade `backend/app/m2_live/store.py`:
  - Idempotently ensure `notifications` columns: `category TEXT NOT NULL DEFAULT 'shift'`, `recipient_account_id TEXT NULL`, `shift_id TEXT NULL`, plus index `idx_notifications_event_category ON notifications(event_id, category)`.
  - Extend `insert_notification` with optional defaulted kwargs `category: str = "shift"`, `shift_id: Optional[str] = None`, `recipient_account_id: Optional[str] = None`.
  - Update `_row_to_notification` to return `{ id, event_id, category, shift_id, recipient_role, recipient_volunteer_id, event_log_id, title, message, is_read, created_at }`.
  - Extend `list_notifications` with optional defaulted kwargs `event_id: Optional[str] = None`, `category: Optional[str] = None` (when `event_id` is passed, scope to that `event_id`, else use `get_active_event_id()`; when `category` is passed, add `AND category = ?`).
- Upgrade `backend/app/m2_live/service.py` and `backend/app/routers/m2_live.py`:
  - Define `VALID_NOTIFICATION_CATEGORIES = frozenset({"shift", "confirmation", "staffing_alert", "swap", "training", "governance", "system"})`; raise `ValidationDomainError` (`422 VALIDATION_ERROR`) on unknown `category`.
  - Pass `category="swap", shift_id=shift.id` in `swap_volunteer` (preserving exact `1` organizer notification).
  - Pass `category="staffing_alert", shift_id=shift.id` to BOTH `organizer` and `coordinator` when `drop_shift` causes `coverage.is_uncovered` or `signup_for_shift` reaches `CoverageStatus.FULL` (normal non-alert signup/drop notifications use `category="shift", shift_id=shift.id`).
  - Expose optional `event_id: Optional[str] = Query(default=None)` and `category: Optional[str] = Query(default=None)` on `GET /api/v1/notifications`.
- Upgrade `backend/app/services/schedule_view.py`:
  - Add optional `confirmation_lookup: Optional[ConfirmationLookupPort] = None` to `ScheduleViewService.__init__`.
  - Attach `confirmation_status` (default `"unconfirmed"`) and `confirmed_at` (default `None`) to assignment dicts inside `_build_shift_with_assignments` (`GET /api/v1/shifts`) and inside each shift entry of `get_volunteer_schedule` (`GET /api/v1/volunteer/my-schedule`).
- Wire `# V3 W2 Trainings & Reminders` in `backend/app/dependencies.py` (passing `confirmation_lookup=_v3_trainings_store` into `ScheduleViewService`) and include `v3_trainings.router` in `backend/app/main.py`.

### 3. Tests (`backend/tests/test_v3_w2_trainings_reminders.py`)

- **New file to create:** `backend/tests/test_v3_w2_trainings_reminders.py` (isolated `tmp_path` SQLite DB, closing repo cleanly) covering:
  - **Training schema validation:** bad `schema_version` (`2` and `True`), empty `cards`, `31` cards, quiz option length `1`, and out-of-range `correct_index` all return `422 INVALID_TRAINING_SCHEMA`.
  - **Trainings lifecycle & RBAC:** starter published training exists; `admin` creation publishes immediately; `organizer` creation enters `"pending_approval"` and returns `404 TRAINING_NOT_FOUND` to volunteer; `admin` rejects with `review_note`; authoring `organizer` edits (including `description: null` clearing `description`) and resubmits; non-author `organizer` `PATCH` returns `403 FORBIDDEN`; `admin` publishes -> visible to volunteer.
  - **Anonymous & idempotent completion:** volunteer completes with `show_badge=False` (`completion_count == 1`, DB `account_id IS NULL`, `caller_completed is True`, `caller_show_badge is False`); toggles `show_badge=True` (`completion_count` stays `1`, DB `account_id` populated); toggles back to `show_badge=False` (`completion_count` stays `1`, DB `account_id IS NULL`); quiz scoring returns exact `quiz_score` and `quiz_total`.
  - **72h/24h reminders & PII barrier:** `POST /api/v1/shifts/{id}/reminders` creates volunteer notifications with `category="confirmation"` / `"shift"` and `shift_id`, returns `mailto_digest` containing zero `@`, zero `+373`, and zero volunteer emails for both `organizer` and `admin`; `coordinator` and `volunteer` get `403 FORBIDDEN`.
  - **Confirmation flow & check-in lock:** volunteer confirms -> `confirmation_status == "confirmed"` appears on both `GET /api/v1/shifts` and `GET /api/v1/volunteer/my-schedule`; switches to `"declined"` -> `alert_emitted is True` and both `organizer` and `coordinator` receive `category="staffing_alert"` notification with `shift_id`; after coordinator marks check-in `present`, `POST /api/v1/volunteer/shifts/{id}/confirm` returns `409 CONFIRMATION_LOCKED`.
  - **Notifications filters & staffing alerts:** `GET /api/v1/notifications?category=staffing_alert&event_id=evt_default` filters accurately, preserves all M2 keys, and includes `event_id`, `category`, `shift_id`; invalid category returns `422 VALIDATION_ERROR`; understaffed drop and full shift signup emit `staffing_alert` to both `organizer` and `coordinator`.
  - **Standalone middleware note:** because `backend/app/v3_events/middleware.py` is owned by `feat/v3-w2-governance`, tests running standalone on this branch use the demo `organizer` (already in `evt_default`'s `event_staff`) or attach custom test organizers to `evt_default` when calling `/trainings`.
  - **AST purity test:** zero `fastapi`/`starlette` imports in `backend/app/v3_trainings/` and `backend/app/m2_live/`; zero `app.repositories` imports in `backend/app/routers/v3_trainings.py` and `backend/app/routers/m2_live.py`.

### Parallel Decoupling

- `feat/v3-w2-governance` reads `trainings` and `training_completions` defensively via `sqlite_master` (`account_id IS NOT NULL AND show_badge = 1`). Keep exact column names (`training_id`, `account_id`, `show_badge`, `completed_at`).
- Only `backend/app/dependencies.py` and `backend/app/main.py` are shared additive merge seams (`# V3 W2 Governance` block vs `# V3 W2 Trainings & Reminders` block).
- `feat/v3-w2-frontend` consumes exact routes and response shapes from `docs/api-contract.md` (`## V3 Platform Endpoints` — Wave 2).

## 4. Targets and Stop-Gates

- **Non-regression floor:** 100% pass across all existing suites (`86 passed`, including `test_m2_live.py` unmodified) plus new `test_v3_w2_trainings_reminders.py`.
- **Anonymity & PII leak count:** `0` (`completion_hash` never exposed; `account_id` stays `NULL` when `show_badge=False`; zero emails/phones in `mailto_digest` or notifications).
- **Stop-gates (mandatory):**
  - If modifying `m2_live` or `schedule_view.py` breaks any assertion in `test_m2_live.py`, `test_m0_contract.py`, `test_m02_architecture.py`, or `test_be3_sqlite.py`, stop and report the exact failure instead of weakening existing tests.
  - If a required schema field contradicts `docs/api-contract.md` or `docs/backend-contracts.md`, stop and escalate with the exact mismatch.
  - If any subtask stalls > 30 minutes, stop and escalate with measured options.

## 5. Verification, Negative Tests, and Evidence

Run backend tests from working directory `backend/` (using `.venv/bin/python` on Linux/macOS or `.venv/Scripts/python` on Windows):

1. Targeted suite: `.venv/bin/python -m pytest tests/test_v3_w2_trainings_reminders.py tests/test_m2_live.py -v`
2. Full regression suite: `.venv/bin/python -m pytest -v`
3. Boundary checks (from repo root):
   - `git diff --check`
   - `git diff --name-only main...HEAD` (confirm zero changes in `frontend/**`, `backend/app/v3_events/middleware.py`, `backend/app/routers/volunteers.py`, `backend/app/domain/**`, `backend/app/repositories/**`, `docs/**`)
   - Confirm `backend/data/event.db` is untouched / untracked (`git status --short`).

### Verification Evidence (PR Description / Handoff Summary — Script Output Only)

| Check | Result | Count / Metric | Evidence Command (CWD) |
| :--- | :--- | :--- | :--- |
| `test_v3_w2_trainings_reminders.py` + `test_m2_live.py` | | | `.venv/bin/python -m pytest tests/test_v3_w2_trainings_reminders.py tests/test_m2_live.py -v` (`backend/`) |
| Full backend suite | | | `.venv/bin/python -m pytest -v` (`backend/`) |
| Boundary & whitespace | | | `git diff --check && git diff --name-only main...HEAD` (repo root) |

### Cross-Team Handoff Note

Add a short PR note confirming:
- Exact `training_completions` columns (`training_id`, `account_id`, `show_badge`, `completed_at`) matching `feat/v3-w2-governance`'s defensive dossier query;
- `GET /api/v1/shifts` and `GET /api/v1/volunteer/my-schedule` now include `confirmation_status` and `confirmed_at`;
- `GET /api/v1/notifications` preserves all M2 keys and adds `event_id`, `category`, `shift_id` plus query filters.

## 6. Don't

- Do NOT edit `frontend/**`, `backend/app/v3_governance/**`, `backend/app/routers/v3_governance.py`, `backend/app/routers/volunteers.py`, `backend/app/v3_events/middleware.py`, `backend/app/domain/**`, `backend/app/repositories/**`, `docs/**`, `backend/requirements.txt`, or `start.py`.
- Do NOT expose `completion_hash` or store `account_id` on `training_completions` when `show_badge` is `false`.
- Do NOT include volunteer emails or phone numbers in `mailto_digest` or notifications.
- Do NOT add external email/SMTP/queue dependencies.
- Do NOT weaken or delete assertions in `test_m2_live.py` or any other existing test suite.

## 7. Delivery and Honest Handoff

1. **Pre-handoff checks:** `git diff --check` and `git status --short` (repo root), `.venv/bin/python -m pytest -v` (`backend/`).
2. **Honest reporting:** Paste verbatim command outputs into the verification table; list any unexecuted check under `NOT RUN` with the reason.
3. **Git / PR handoff:** Commit workstreams `0 -> 1 -> 2 -> 3` to `feat/v3-w2-trainings-reminders`, push to `origin/feat/v3-w2-trainings-reminders`, and open a PR into `main`. **Do not merge your own PR**, even if all checks are green.
