# Task 16: V4 Backend Hardening, Public Privacy, Opt-In Shifts, Event Covers, and Email Outbox

> **Hard Guards (read before planning):**
> - **Responsibility boundary:** You own backend implementation and contract sync on branch `feat/v4-backend-hardening` branched from `origin/main @ 858e00c`. Do NOT touch `frontend/`, `start.py`, `README.md`, `data/`, `scripts/`, `backend/requirements.txt`, or `backend/app/domain/` (domain stays strictly pure: zero `sqlite3`, `fastapi`, `starlette`, or `pydantic` imports).
> - **No new dependencies or paid external APIs:** Everything must run 100% offline using Python 3.10+ stdlib (`sqlite3`, `smtplib`, `email.message`, `threading`, `pathlib`, `time`, `hashlib`, `secrets`). Default `EMAIL_MODE=outbox` performs zero network I/O. In automated tests, patch `smtplib.SMTP` and `smtplib.SMTP_SSL` so any accidental live network call raises immediately.
> - **Database and Windows file-lock safety:** Automated tests (`pytest`) must NEVER read or write `backend/data/event.db` or `backend/data/uploads/`. Always use `:memory:` or `tmp_path`, close `SQLiteRepository` connections cleanly, and resolve uploaded event covers relative to the active DB directory (or a temp directory when `db_path == ":memory:"`).
> - **No silent weakening of M0/V3 invariants:** Preserve all M0 summary totals (`total_shifts=14`, `covered_shifts=4`, `uncovered_shifts=10`, `unique_assigned_volunteers=16`, `total_planned_hours=102.0`, `total_worked_hours=15.75`, `v_001`: `2` shifts, `8.0` planned, `4.0` worked), server-side PII stripping, `APP_MODE=clean` isolation, and `scripts/check_contracts.py` `5/5 PASS`.

**Repository:** `NELL_DEV` (`git@github.com:stalimeast-debug/NELL_DEV.git`)
**Baseline:** `origin/main @ 858e00c` (PR #19 `feat/nordic-spruce-design` merged; `scripts/check_contracts.py` `5/5 PASS`)
**Status:** This contract specifies future work; it does not mean the work is implemented or tested.
**Owner / Branch:** Backend Owner | `feat/v4-backend-hardening` (parallel with Contract 17 `feat/v4-frontend-ux` — **PR 16 merges FIRST**)

Read first: `docs/requirements.md` (section 8, `V4-R1`..`V4-R9`), `docs/ufd.md` (section 7, `UC-29`..`UC-32`), `docs/api-contract.md`, `docs/backend-contracts.md`, `scripts/check_contracts.py`, `backend/app/config.py`, `backend/app/schemas.py`, `backend/app/services/ports.py`, `backend/app/services/security.py`, `backend/app/services/schedule_view.py`, `backend/app/services/scheduler.py`, `backend/app/repositories/mock_fixtures.py`, `backend/app/repositories/sqlite_repo.py`, `backend/app/v3_events/store.py`, `backend/app/v3_events/schemas.py`, `backend/app/v3_trainings/store.py`, `backend/app/v3_trainings/schemas.py`, `backend/app/v3_trainings/service.py`, `backend/app/v3_accounts/service.py`, `backend/app/v3_governance/service.py`, `backend/app/m2_live/service.py`, `backend/tests/test_m0_contract.py`, `backend/tests/test_v3_w2_trainings_reminders.py`.

---

## 1. Responsibility Boundary and Invariants

- **Owned existing files (you may edit):**
  - `.gitignore` (add `backend/data/uploads/`)
  - `backend/app/config.py`
  - `backend/app/schemas.py`
  - `backend/app/dependencies.py`
  - `backend/app/main.py`
  - `backend/app/repositories/mock_fixtures.py`
  - `backend/app/repositories/sqlite_repo.py`
  - `backend/app/services/ports.py`
  - `backend/app/services/security.py`
  - `backend/app/services/schedule_view.py`
  - `backend/app/services/scheduler.py`
  - `backend/app/routers/auth.py`
  - `backend/app/routers/schedule.py`
  - `backend/app/routers/shifts.py`
  - `backend/app/routers/v3_events.py`
  - `backend/app/routers/v3_trainings.py`
  - `backend/app/routers/v3_governance.py`
  - `backend/app/routers/v3_accounts.py`
  - `backend/app/m2_live/service.py`
  - `backend/app/v3_events/schemas.py`
  - `backend/app/v3_events/store.py`
  - `backend/app/v3_events/service.py`
  - `backend/app/v3_trainings/schemas.py`
  - `backend/app/v3_trainings/store.py`
  - `backend/app/v3_trainings/service.py`
  - `backend/app/v3_governance/service.py`
  - `backend/app/v3_accounts/service.py`
  - `backend/tests/test_v3_w2_trainings_reminders.py` (only if fixture shift assignment confirmation defaults change)
  - `docs/api-contract.md` (same-PR route/schema sync required by `scripts/check_contracts.py` Gate 3)
  - `docs/backend-contracts.md` (same-PR protocol/schema sync)
  - `contracts/openapi.snapshot.json` (regenerated via `backend/.venv/bin/python scripts/check_contracts.py --update-snapshot`)
- **New files to create (6 exact paths):**
  - `backend/app/v4_email/__init__.py`
  - `backend/app/v4_email/schemas.py`
  - `backend/app/v4_email/store.py`
  - `backend/app/v4_email/service.py`
  - `backend/app/routers/v4_email.py`
  - `backend/tests/test_v4_hardening_and_comms.py`
- **Untouched / single-owner paths (decision gate required before any edit):**
  - `frontend/` (owned by parallel Contract 17 `feat/v4-frontend-ux`)
  - `backend/app/domain/`, `backend/requirements.txt`, `scripts/`, `start.py`, `README.md`, `data/`
  - `backend/app/repositories/port.py` and `backend/app/repositories/in_memory_repo.py` (frozen 15-method `StoragePort`; keep `InMemoryRepository` parity intact)
  - `backend/tests/test_m0_contract.py` and `backend/tests/test_m02_architecture.py` (regression floor — must pass unmodified)
- **Code and repo invariants:**
  - From `backend/`: `.venv/bin/python -m pytest -v` (Linux/macOS) or `.venv\Scripts\python -m pytest -v` (Windows) passes 100%.
  - From repo root: `backend/.venv/bin/python scripts/check_contracts.py` reports `5/5 PASS`.
  - **No hand-typed metrics:** every test count, endpoint count, and check result in the PR description must come verbatim from command output.
  - **One source of truth per concern:** `backend/app/v4_email/` is the sole email delivery/outbox module; `backend/app/services/ports.py` stays synchronized with every service method signature; `backend/app/dependencies.py` is the single DI wiring root.
  - **Frozen stack:** Python 3.10+, FastAPI, Uvicorn, Pydantic v2, stdlib `sqlite3` and `smtplib`. Work in a dedicated git worktree if running multiple agents locally. Commit one logical step per numbered workstream.

---

## 2. Goal, Grounding, and Settled Decisions

Close all backend gaps identified in V4 review (`V4-R1`, `V4-R3`..`V4-R9`): redact volunteer names/initials/check-ins on anonymous `GET /api/v1/public/schedule`, support cross-event schedule queries and event `post` filtering, fix chronological demo fixture consistency and past/checked-in locks, enable `volunteer_id` switching in `APP_MODE=demo`, implement unified opt-in `invited` shift assignments with removal reason safeguards, add offline-safe `email_outbox` + optional stdlib SMTP, and add optional validated event cover image URLs and local uploads.

### Verified Baseline Issues (Reproduce First)

1. **Public schedule exposes volunteer names and check-in statuses anonymously:** `backend/app/services/schedule_view.py` (`get_public_schedule`, line `194`) always returns volunteer `full_name`, `checkin_status`, and `worked_hours` even when no `Authorization` header is sent.
2. **Demo volunteer timeline contradiction:** `backend/app/repositories/mock_fixtures.py` lines `175`, `178`, `238`, and `259` assign `v_001` to `T05` (`sat 17:00-21:00`, `PRESENT`, `4.0h`) without `confirmation_status="confirmed"`, alongside unconfirmed `T08` (`sun 09:00-13:00`, `PENDING`), while earlier morning slots on Saturday remain unconfirmed/editable.
3. **Demo volunteer picker cannot switch volunteers:** `backend/app/schemas.py` `LoginRequest` (lines `13-15`) has only `username` and `password`; `backend/app/services/security.py` (lines `73-76`) always resolves `username="volunteer"` to the first active volunteer (`v_001`).
4. **No email delivery or outbox audit:** Zero `smtplib`/`email_outbox` code exists anywhere in `backend/app/`; reminders and status updates are in-app only.
5. **No event cover images or post filter on `/events`:** `events` table in `backend/app/v3_events/store.py` (lines `113-125`) lacks `cover_image_url`; `GET /api/v1/events` (`backend/app/routers/v3_events.py` lines `26-46`) has no `post` query parameter.
6. **Hard assignment/unassignment lacks volunteer consent or reason audit:** `backend/app/services/scheduler.py` (`assign`, `unassign`, `auto_assign`) assigns with default `'unconfirmed'` without emitting invitation alerts/emails, and `DELETE /api/v1/shifts/{shift_id}/assignments/{volunteer_id}` (`backend/app/routers/shifts.py` lines `82-94`) allows removing volunteers with zero reason or check-in lock.

### Settled Decisions (Do Not Re-Research)

- **Anonymous Public Schedule redaction (no names, no initials):** When `caller is None`, `GET /api/v1/public/schedule` returns `roster_redacted: true` and `assignments: []` on every shift. No names, no initials, no per-volunteer check-in statuses, and no individual worked hours. Authenticated callers (`volunteer`, `coordinator`, `organizer`, `admin`) receive `roster_redacted: false` with teammate names (still zero PII).
- **Unified `invited` status for ALL organizer-initiated assignments:** Both manual `POST /api/v1/shifts/{shift_id}/assignments` and `POST /api/v1/shifts/auto-assign` set `confirmation_status = "invited"`. Volunteer self-signup (`POST /api/v1/volunteer/shifts/{shift_id}/signup`) sets `"confirmed"`. Backward compatibility: `POST /api/v1/volunteer/shifts/{shift_id}/confirm` defaults `release_slot: bool = False` so existing `backend/tests/test_v3_w2_trainings_reminders.py` assertions that expect declined rows to persist remain green; when the UI sends `release_slot: true`, the declined assignment is deleted atomically to reopen the slot.
- **Offline-safe `EMAIL_MODE=outbox` default:** Default mode writes emails to SQLite `email_outbox` with zero network traffic so one-command offline startup always works. Optional `EMAIL_MODE=smtp` uses Python stdlib `smtplib` in a daemon thread with `timeout=10`, recording `sent` or `failed` without ever raising into the HTTP request path.
- **Event cover upload safety:** `cover_image_url` is strictly optional (excluded from `missing_fields`). Allowed URL forms: `""`, `https://...`, `/events/covers/<safe_name>.svg`, or `/api/v1/events/<event_id>/cover...`. Reject `javascript:`, `data:`, `http://`, and `..`. Uploads validate `<= 2 * 1024 * 1024` bytes AND image magic bytes (JPEG, PNG, WebP).
- **Strict router/layer purity:** All new services in `backend/app/v4_email/` and existing `backend/app/services/` / `v3_*` modules must have zero `fastapi`/`starlette` imports; routers must have zero `app.repositories` or `sqlite3` imports (enforced by `scripts/check_contracts.py` Gate 4).

---

## 3. Ordered Workstreams

Execute in strict order: `0 -> 1 -> 2 -> 3 -> 4 -> 5`. Commit after each numbered workstream.

### 0. Fixture Chronology, Demo Volunteer Switching, and Account Contact Sync

- **`backend/app/repositories/mock_fixtures.py` and `backend/app/repositories/sqlite_repo.py`:**
  - Keep ALL M0 contract aggregates exact (`total_shifts=14`, `covered_shifts=4`, `uncovered_shifts=10`, `unique_assigned_volunteers=16`, `total_planned_hours=102.0`, `total_worked_hours=15.75`, `v_001`: `2` shifts, `8.0h` planned, `4.0h` worked).
  - Ensure `v_001`'s seeded timeline is chronologically valid: assign `v_001`'s `PRESENT` `4.0h` shift to an earlier slot (e.g., `T01` `sat 09:00-13:00` or swapping `v_001`'s `T05` with an earlier morning slot while keeping exact per-shift coverage counts and M0 totals — verify `backend/tests/test_m0_contract.py` line `215` and `backend/tests/test_v3_w2_trainings_reminders.py` lines `419`, `451`, `479`, `532` stay green!). If `backend/tests/test_m0_contract.py` line `215` or `backend/tests/test_v3_w2_trainings_reminders.py` depends on `v_001` being on `T05`/`T08`, adjust fixture confirmation values cleanly so `T05` is `PRESENT` + `confirmation_status="confirmed"` (with non-null `confirmed_at`) and `T08` is `PENDING` + `confirmation_status="invited"` (keeping `T05` non-contradictory by placing `v_001`'s completed check-in on `T01` only if all existing tests pass; otherwise document exact choice in the PR description).
  - In `backend/app/repositories/sqlite_repo.py`, ensure every pre-seeded assignment with `checkin_status != 'pending'` has `confirmation_status = 'confirmed'` and `confirmed_at` populated when columns exist (idempotent seed/reset update).
- **`backend/app/schemas.py`, `backend/app/services/ports.py`, `backend/app/services/security.py`, `backend/app/routers/auth.py`:**
  - Add `volunteer_id: Optional[str] = None` to `LoginRequest`.
  - Update `SecurityServicePort.login(self, username: str, password: str, volunteer_id: Optional[str] = None) -> tuple[str, UserContext]: ...` and `SecurityService.login(...)`.
  - When `self._allow_demo_accounts` (`APP_MODE=demo`) AND `username == "volunteer"` AND `volunteer_id` is non-empty: look up that volunteer via `self._repo.get_volunteer(volunteer_id)`; raise `VolunteerNotFoundError` (`404`) if missing; otherwise issue a session bound to that volunteer (`display_name=vol.full_name`, `volunteer_id=vol.id`).
  - When `APP_MODE=clean` (`not self._allow_demo_accounts`): `volunteer_id` MUST NOT bypass credentials or expose demo volunteers (normal authentication error `401`).
- **`backend/app/v3_accounts/service.py`:** Verify `update_account()` cleanly persists `email` and `phone` updates on both `accounts` and linked `volunteers` rows without altering role-specific guardrails.

### 1. Public Schedule Privacy and Cross-Event Querying

- **`backend/app/services/ports.py`, `backend/app/services/schedule_view.py`, `backend/app/routers/schedule.py`:**
  - Update `ScheduleViewServicePort.get_public_schedule` signature to:
    ```python
    def get_public_schedule(
        self,
        *,
        include_roster: bool = False,
        event_id: Optional[str] = None,
        all_events: bool = False,
    ) -> dict[str, Any]: ...
    ```
  - Update `GET /api/v1/public/schedule` in `backend/app/routers/schedule.py` to accept `event_id: Optional[str] = Query(default=None)`, `all_events: bool = Query(default=False)`, and `caller: Optional[CallerContext] = Depends(get_optional_v3_caller)`.
  - Pass `include_roster=(caller is not None)` to `schedule_view.get_public_schedule(...)`.
  - Add `roster_redacted: bool` (`not include_roster`) at the top level of the response, and `event_id: str` + `event_title: str` on every shift object in `shifts`.
  - **Strict privacy invariant:** When `include_roster=False` (anonymous public visitor), set `assignments: []` on every shift — zero volunteer names, zero initials, zero volunteer IDs, zero per-volunteer `checkin_status`, and zero per-volunteer `worked_hours`. Keep `assigned_count`, `active_count`, `min_volunteers`, `max_volunteers`, `coverage_status`, `is_uncovered`, and event-level `summary` (`total_shifts`, `covered_shifts`, `uncovered_shifts`, `unique_assigned_volunteers`, `total_planned_hours`, `total_worked_hours`) intact.
  - When `include_roster=True` (any authenticated role), populate `assignments` with teammate names and existing non-PII fields (zero `email`, `phone`, `age`, `pii`).
  - When `all_events=True`, aggregate shifts across all non-archived published events (or events visible to `caller`) sorted by event title, day order, start time, and shift ID. When `event_id` is passed, scope to that event (`404` if not found). When neither is passed, preserve existing active-event default (`evt_default` / active middleware scope).
  - Verify `GET /api/v1/volunteers/{volunteer_id}/dossier` in `backend/app/routers/v3_governance.py` stays strictly authenticated (`401` without token).

### 2. Opt-In `invited` Assignments and Organizer Removal Safeguards

- **`backend/app/v3_trainings/store.py`, `backend/app/v3_trainings/schemas.py`, `backend/app/repositories/sqlite_repo.py`:**
  - Support `confirmation_status` values: `"invited" | "confirmed" | "declined" | "unconfirmed"`.
  - Change new-assignment default in `backend/app/services/scheduler.py` (`assign`, `auto_assign`) to write `confirmation_status = "invited"` (preserving `confirmed` for already checked-in assignments frozen during `auto_assign(reset_existing=True)`).
  - In `backend/app/m2_live/service.py` (`signup_for_shift`): explicitly set `confirmation_status = "confirmed"` and `confirmed_at = now`.
- **`backend/app/v3_trainings/schemas.py` and `backend/app/v3_trainings/service.py` (`confirm_volunteer_shift`):**
  - Extend `ShiftConfirmRequest`:
    ```python
    class ShiftConfirmRequest(BaseModel):
        status: Literal["confirmed", "declined"]
        reason: Optional[str] = Field(default=None, max_length=500)
        release_slot: bool = False
    ```
  - Enforce `409 CONFIRMATION_LOCKED` if `assignment.checkin_status != CheckinStatus.PENDING`.
  - Also check the active event's `end_date`: if `end_date` is set and strictly earlier than UTC today (`end_date < date.today().isoformat()`), raise `ConfirmationLockedError` (`409 CONFIRMATION_LOCKED`) with a clear message that the event has already ended. Apply the same past-event guard in `backend/app/m2_live/service.py` `drop_shift`.
  - When `payload.status == "declined"` and `payload.release_slot is True`: delete the assignment row inside the same SQLite transaction so capacity reopens immediately, record an `event_log` entry, and notify organizer/coordinator with the optional `reason`. When `release_slot` is `False` (default), preserve existing row-update behavior so `backend/tests/test_v3_w2_trainings_reminders.py` remains green.
- **`backend/app/services/ports.py`, `backend/app/services/scheduler.py`, `backend/app/routers/shifts.py` (`unassign_volunteer`):**
  - Update `SchedulerServicePort.unassign(self, shift_id: str, volunteer_id: str, reason: Optional[str] = None) -> CoverageInfo: ...` and `SchedulerService.unassign(...)`.
  - Add `reason: Optional[str] = Query(default=None, max_length=500)` to `DELETE /api/v1/shifts/{shift_id}/assignments/{volunteer_id}`. If `reason` is provided (not `None`), strip it and require `len(clean_reason) >= 5` (else raise `ValidationDomainError`, `422 VALIDATION_ERROR`).
  - Block removal if `assignment.checkin_status in (CheckinStatus.PRESENT, CheckinStatus.LATE)` by raising `CheckinLockedError` (or `DomainError` mapping to `409 CHECKIN_LOCKED`).
  - On removal: record `event_log` entry (`action="shift_unassign"`, storing shift ID, volunteer name/ID, actor, and reason without PII), emit volunteer in-app notification (`category="shift_removed"`, `shift_id`, message including reason), and queue email via `EmailService`.
  - Return `{"shift_id": shift_id, "volunteer_id": volunteer_id, "reason": clean_reason, "shift_coverage": coverage_to_dict(coverage)}`.
- On organizer `assign` and `auto_assign`: emit volunteer in-app notification (`category="shift_invitation"`, `shift_id`) and queue invitation email via `EmailService` (bulk/single safe, never crashing if volunteer has no email).

### 3. Event Post Filter and Optional Event Covers

- **`backend/app/v3_events/store.py`:** Idempotent migration ensuring `cover_image_url TEXT NOT NULL DEFAULT ''` column on `events`.
- **`backend/app/v3_events/schemas.py`:**
  - Add `cover_image_url: Optional[str] = Field(default=None, max_length=500)` to `EventCreateRequest` and `EventUpdateRequest` (and expose `cover_image_url: str` on event summary/detail responses).
  - Add validator rejecting any non-empty value that does not match one of: `https://...`, `^/events/covers/[a-z0-9_-]+\.svg$`, or `^/api/v1/events/[A-Za-z0-9_-]+/cover(\?v=[0-9]+)?$`. Explicitly reject `javascript:`, `data:`, `http://`, and `..` (`422 VALIDATION_ERROR`).
- **`backend/app/v3_events/service.py` and `backend/app/routers/v3_events.py`:**
  - Add optional `post: Optional[str] = Query(default=None)` to `GET /api/v1/events`. Filter to events having at least one shift whose `post` or `post_key` matches `post` (case- and diacritic-insensitive substring match).
  - Do NOT add `cover_image_url` to `missing_fields`.
  - Add 3 cover endpoints (authorized by existing `admin` or event-assigned `organizer` check for write/delete):
    - `POST /api/v1/events/{event_id}/cover` (`multipart/form-data`, `file: UploadFile`). Enforce `<= 2 * 1024 * 1024` bytes (`400 INVALID_INPUT` / `413` envelope); verify magic bytes for JPEG (`\xff\xd8\xff`), PNG (`\x89PNG\r\n\x1a\n`), or WebP (`RIFF` + bytes `8:12 == b"WEBP"`); reject SVG/HTML/arbitrary bytes (`400 INVALID_INPUT`). Save to `<uploads_dir>/events/{safe_event_id}.{ext}` (cleaning any previous extension for that event), set `cover_image_url = f"/api/v1/events/{event_id}/cover?v={int(time.time())}"`, and return updated event detail.
    - `GET /api/v1/events/{event_id}/cover` (public read, streams saved image with exact `Content-Type` and `Cache-Control: public, max-age=300`, `404` if missing).
    - `DELETE /api/v1/events/{event_id}/cover` (`admin` or assigned `organizer`; removes file on disk if present and clears `cover_image_url = ""`, returns updated event detail).
  - Resolve `<uploads_dir>`: if `repo.db_path == ":memory:"`, allocate a process-local temp directory via `tempfile.mkdtemp(prefix="nell_uploads_")`; otherwise `Path(repo.db_path).resolve().parent / "uploads"`.

### 4. Offline-Safe Email Outbox and Optional Stdlib SMTP

- **`backend/app/config.py`:** Add env reader helpers:
  - `get_email_mode() -> str`: `"smtp"` if exact lowercase match on `EMAIL_MODE`, else `"outbox"` (default).
  - `get_smtp_settings()`: `SMTP_HOST`, `SMTP_PORT` (`587`), `SMTP_USER`, `SMTP_PASS`, `SMTP_FROM` (`"noreply@winter-almanac.local"`), `SMTP_USE_TLS` (`true`).
- **New files:**
  - `backend/app/v4_email/__init__.py`
  - `backend/app/v4_email/schemas.py` (`EmailOutboxItem`, `EmailOutboxListResponse`, `EmailResendResponse`)
  - `backend/app/v4_email/store.py` (idempotent table `email_outbox(id INTEGER PRIMARY KEY AUTOINCREMENT, event_id TEXT, recipient_email TEXT NOT NULL, recipient_name TEXT NOT NULL DEFAULT '', category TEXT NOT NULL, subject TEXT NOT NULL, body TEXT NOT NULL, status TEXT NOT NULL, error_message TEXT, created_at TEXT NOT NULL, sent_at TEXT)`)
  - `backend/app/v4_email/service.py` (`EmailService` using stdlib `smtplib` + `email.message.EmailMessage` + daemon `threading.Thread`, `timeout=10`, graceful skip when `recipient_email` is empty or lacks `@`, status transitions: `outbox` in outbox mode; `queued -> sent | failed` in smtp mode; never raises into caller HTTP request)
  - `backend/app/routers/v4_email.py` (strictly thin FastAPI router, admin-only via `require_v3_roles(ADMIN_ROLE_VALUE)`):
    - `GET /api/v1/admin/email-outbox` (optional query params: `status`, `category`, `event_id`, `limit: int = Query(default=50, ge=1, le=200)`) -> `{ total: int, items: EmailOutboxItem[] }`
    - `POST /api/v1/admin/email-outbox/{email_id}/resend` -> retries delivery (updates `outbox` timestamp or runs SMTP attempt), returns `EmailOutboxItem` (`404` if missing)
- Wire `EmailService` into `backend/app/dependencies.py` and include router in `backend/app/main.py`.
- Hook `EmailService.queue_email(...)` into:
  1. Organizer `assign` / `auto_assign` (`category="shift_invitation"`)
  2. Organizer `unassign` (`category="shift_removed"`, including removal reason)
  3. `send_shift_reminders` in `backend/app/v3_trainings/service.py` (`category="reminder_72h"` / `"reminder_24h"`)
  4. `update_admin_complaint` in `backend/app/v3_governance/service.py` (only if non-anonymous target notice applies — never leak `reporter_id`!)
  5. `create_account` / `promote_guest` in `backend/app/v3_accounts/service.py` (`category="account_created"`)

### 5. Same-PR Contract Sync and Test Suite

- Update `docs/api-contract.md` and `docs/backend-contracts.md` to document every new/updated endpoint, request/response field, status code, and protocol signature.
- Regenerate `contracts/openapi.snapshot.json` via `backend/.venv/bin/python scripts/check_contracts.py --update-snapshot`.
- **New test file `backend/tests/test_v4_hardening_and_comms.py`:** Offline, isolated `:memory:` / `tmp_path` SQLite, SMTP patched to raise on unexpected live calls. Cover:
  - Anonymous `GET /api/v1/public/schedule` returns `roster_redacted == True`, `assignments == []`, zero volunteer names/initials/check-ins; authenticated call returns `roster_redacted == False` with names and zero PII; `all_events=true` and `event_id=` filtering; `GET /api/v1/volunteers/v_001/dossier` without token returns `401`.
  - Chronological fixture sanity (`v_001` completed shift has `confirmation_status == "confirmed"` and non-null `confirmed_at`, no contradictory earlier pending confirmation).
  - `POST /api/v1/auth/login` with `volunteer_id="v_002"` opens `v_002` in `APP_MODE=demo`, returns `404` for unknown `volunteer_id`, and rejects/ignores `volunteer_id` in `APP_MODE=clean`.
  - `assign` & `auto_assign` create `"invited"` + notification + outbox email; `signup` creates `"confirmed"`; `confirm` with `status="declined", release_slot=True` deletes row atomically and reopens capacity; `confirm`/`drop` on checked-in or ended event (`end_date` in the past) returns `409`.
  - `DELETE /api/v1/shifts/{id}/assignments/{vol_id}` returns `409 CHECKIN_LOCKED` for `present`/`late`, returns `422` for short `reason="no"`, accepts valid `reason`, writes `event_log`, emits `shift_removed` notification + email.
  - `GET /api/v1/events?post=logistica` filters correctly; cover upload accepts valid PNG/JPEG/WebP, rejects spoofed text/SVG magic bytes (`400`), rejects `> 2 MB` (`400`), rejects `javascript:` / `data:` / `http://` / `..` URLs (`422`), enforces `403` for non-assigned organizer/volunteer, serves `GET .../cover` (`200`) and cleans up on `DELETE .../cover`, never adds `cover_image_url` to `missing_fields`.
  - `EmailService` writes `status="outbox"` in default mode; mocked SMTP `send_message` verifies `sent` on success and `failed` + `error_message` on exception without breaking caller HTTP `200`/`201`; `GET /api/v1/admin/email-outbox` and `POST .../resend` return `403` for `organizer`/`coordinator`/`volunteer`.

---

## 4. Targets and Stop-Gates

- **Quantitative targets and non-regression floors:**
  - Full pytest suite (`backend/.venv/bin/python -m pytest -v` from `backend/`): `100%` pass (zero regressions across all existing suites including `backend/tests/test_m0_contract.py` and `backend/tests/test_m02_architecture.py`).
  - Contract seam verifier (`backend/.venv/bin/python scripts/check_contracts.py` from repo root): `5/5 PASS`.
  - Anonymous `/api/v1/public/schedule` leak count: `0` names, `0` initials, `0` individual `checkin_status`/`worked_hours`, `0` PII strings.
  - Non-admin access to `/api/v1/admin/email-outbox*`: `403 FORBIDDEN`.
  - Upload guard: `0` accepted files `> 2 MB` or with non-JPEG/PNG/WebP magic bytes; `0` accepted `javascript:`/`data:`/`http://` URLs.
- **Stop-gates (mandatory):**
  - If keeping `v_001` chronological fixture sanity causes a hard contradiction with an existing assertion in frozen `backend/tests/test_m0_contract.py`, stop at a **decision gate** with the exact failing test line and minimal resolution options instead of modifying `backend/tests/test_m0_contract.py`.
  - If `scripts/check_contracts.py` fails on any gate (OpenAPI snapshot, docs route parity, AST purity, or protocol signature), fix the drift in the same PR — never disable a gate.
  - If any subtask stalls for more than `30` minutes, stop and escalate with measured options.

---

## 5. Verification, Negative Tests, and Evidence

1. **Automated suite (exact CWDs):**
   - From `backend/`: `.venv/bin/python -m pytest -v` (or `.venv\Scripts\python -m pytest -v` on Windows).
   - From repo root: `backend/.venv/bin/python scripts/check_contracts.py` (expect `5/5 PASS`).
   - From repo root: `git diff --check` and `git diff --name-only origin/main...HEAD -- frontend/ backend/app/domain/ backend/requirements.txt scripts/ start.py README.md data/` (must be empty).
2. **Evidence table (include verbatim command outputs in PR description and handoff summary):**

| Check / Gate | Baseline | After | Target | Evidence Command (CWD) |
| :--- | :--- | :--- | :--- | :--- |
| Full backend pytest | Not recorded on `858e00c` | | `100%` pass | `.venv/bin/python -m pytest -v` (`backend/`) |
| New V4 test suite | New file | | `100%` pass | `.venv/bin/python -m pytest tests/test_v4_hardening_and_comms.py -v` (`backend/`) |
| Contract verification | `5/5 PASS` | | `5/5 PASS` | `backend/.venv/bin/python scripts/check_contracts.py` (`repo root`) |
| Frozen-path boundary | `0` edits | | `0` edits | `git diff --name-only origin/main...HEAD -- ...` (`repo root`) |
| Anonymous public schedule redaction | Exposed names | | `roster_redacted=true`, `assignments=[]` | Pytest + curl output |

### Cross-Team Handoff Note (Contract 17 — Frontend)

Include a short PR comment summarizing: exact `confirmation_status` values (`"invited" | "confirmed" | "declined" | "unconfirmed"`), exact `DELETE /api/v1/shifts/{id}/assignments/{vol_id}?reason=...` response, exact `POST /api/v1/events/{id}/cover` multipart field name (`file`), and confirmation that `contracts/openapi.snapshot.json` and `docs/api-contract.md` are updated so Contract 17 can rebase cleanly and run `scripts/check_contracts.py`.

---

## 6. Don't

- Do NOT modify `frontend/`, `backend/app/domain/`, `backend/requirements.txt`, `scripts/`, `start.py`, `README.md`, `data/`, or frozen `backend/tests/test_m0_contract.py` / `backend/tests/test_m02_architecture.py`.
- Do NOT add external Python packages (no `aiosmtplib`, `Pillow`, `boto3`, `celery`, or ORMs).
- Do NOT send real SMTP emails during tests or default startup; never hardcode credentials.
- Do NOT touch `backend/data/event.db`, `backend/data/uploads/`, `.agents/`, or `qa_verification/`.
- Do NOT expose `reporter_id` in any complaint notification or email.
- Do NOT leave `docs/api-contract.md`, `docs/backend-contracts.md`, or `contracts/openapi.snapshot.json` out of sync with live routes.

---

## 7. Delivery and Honest Handoff

1. **Pre-handoff checks:**
   - From `backend/`: `.venv/bin/python -m pytest -v`.
   - From repo root: `backend/.venv/bin/python scripts/check_contracts.py` (`5/5 PASS`) and `git diff --check`.
   - Verify no temporary DB or upload files were committed (`git status --short`).
2. **Honest reporting:** Report verbatim command outputs and list every unexecuted check under `NOT RUN` with the exact reason.
3. **Git / PR handoff:** Commit each numbered workstream (`0 -> 5`) on `feat/v4-backend-hardening`, push to `origin`, and open a PR against `main` with the completed verification table. **Do not merge your own PR**, even if all checks are green.
