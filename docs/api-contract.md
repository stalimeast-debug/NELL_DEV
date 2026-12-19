# API Contract (`/api/v1`)

M0 frozen contract shared by the FastAPI mock backend and the React/TypeScript frontend.
All responses are JSON unless noted otherwise (`204 No Content`).

## Authentication & Demo Accounts

Authenticate with `Authorization: Bearer <token>`.
Tokens are obtained from `POST /api/v1/auth/login` and stored in memory.
Static dev tokens are also accepted for automated checks/reloads:

| `username` | `password` | `role` | `display_name` | `volunteer_id` | Static dev token |
| --- | --- | --- | --- | --- | --- |
| `organizer` | `organizer123` | `organizer` | `Event Organizer` | `null` | `demo-organizer-token` |
| `coordinator` | `coordinator123` | `coordinator` | `Shift Coordinator` | `null` | `demo-coordinator-token` |
| `volunteer` | `volunteer123` | `volunteer` | `Gheorghe Railean` | `"v_001"` | `demo-volunteer-token` |

Active sessions survive `POST /api/v1/dev/reset` (reset restores data fixtures only).

## Security Invariant: Server-Side PII Stripping

`Volunteer.pii` contains `{ email, all_emails, phone, age }`.

- `role == "organizer"`: `GET /volunteers`, `GET /volunteers/{id}`, and `GET /shifts/{id}/candidates` include `pii`.
- Any other role (`coordinator`, `volunteer`, unauthenticated): the `"pii"` key is **physically omitted** from the serialized JSON response (never `null`).
- `GET /shifts`, `GET /public/schedule`, and `GET /volunteer/my-schedule` **never** include PII for any role; assignments expose only `volunteer_name`.

## Error Envelope

All 4xx/5xx errors return:

```json
{
  "error": {
    "code": "SHIFT_FULL",
    "message": "Shift T05 already reached its maximum capacity (6 of 6 volunteers).",
    "details": { "shift_id": "T05", "max_volunteers": 6 }
  }
}
```

Standard error codes:

| HTTP | Code | Meaning |
| --- | --- | --- |
| 400 | `INVALID_CSV` | Empty, binary/non-UTF-8, wrong file type, or malformed CSV header |
| 401 | `INVALID_CREDENTIALS` | Wrong username or password on login |
| 401 | `UNAUTHORIZED` | Missing, malformed, unknown, or logged-out Bearer token |
| 403 | `FORBIDDEN` | Authenticated user lacks required role or resource ownership |
| 404 | `SHIFT_NOT_FOUND` | Unknown `shift_id` |
| 404 | `VOLUNTEER_NOT_FOUND` | Unknown `volunteer_id` |
| 404 | `ASSIGNMENT_NOT_FOUND` | Volunteer is not assigned to the shift |
| 404 | `NOT_FOUND` | Unknown route |
| 405 | `METHOD_NOT_ALLOWED` | Unsupported HTTP method |
| 409 | `ALREADY_ASSIGNED` | Volunteer is already assigned to the shift |
| 409 | `SHIFT_FULL` | Shift reached `max_volunteers` |
| 409 | `SHIFT_OVERLAP` | Volunteer is assigned to an overlapping shift on the same day |
| 422 | `NOT_AVAILABLE` | Volunteer availability slots do not cover the shift window |
| 422 | `VALIDATION_ERROR` | Request payload or query parameter validation failed |
| 500 | `INTERNAL_ERROR` | Unexpected server error (no traceback returned) |

## Enums

- `Role`: `"organizer" | "coordinator" | "volunteer"`
- `DayCode`: `"mon" | "tue" | "wed" | "thu" | "fri" | "sat" | "sun"` (M0.2 widened from `sat | sun`; fixtures still use `sat`/`sun`)
- `AvailabilityStatus`: `"valid" | "unknown" | "out_of_event" | "empty"` (domain enum member for `"valid"` is `AvailabilityStatus.PARSED`)
- `CheckinStatus`: `"pending" | "present" | "late" | "absent"`
- `CoverageStatus`: `"uncovered" | "covered" | "full"`

## Shared Formulas

### Coverage
- `coverage_status`:
  - `"uncovered"` if `assigned_count < min_volunteers`
  - `"full"` if `assigned_count >= max_volunteers`
  - `"covered"` otherwise
- `is_uncovered`: `assigned_count < min_volunteers`
- `coverage_percent`: `100` if `min_volunteers == 0`, else `min(100, round(assigned_count / min_volunteers * 100))`
- In summary counts, `covered_shifts` counts every shift where `coverage_status != "uncovered"` (so `"full"` shifts count as covered).

### Availability & Overlap
- `covers(volunteer, shift)`: some availability slot has `slot.day == shift.day`, `slot.start_time <= shift.start_time`, and `slot.end_time >= shift.end_time`.
- `overlaps(shift_a, shift_b)`: `shift_a.day == shift_b.day`, `shift_a.start_time < shift_b.end_time`, and `shift_b.start_time < shift_a.end_time`. Back-to-back shifts (`13:00` ending, `13:00` starting) do not overlap.

### Check-in Worked Hours (`DEFAULT_LATE_MINUTES = 15`)
- `present`: `late_minutes = 0`, `worked_hours = shift.duration_hours`
- `late`: `late_minutes = payload.late_minutes ?? 15` (`>= 0`), `worked_hours = max(0.0, round(shift.duration_hours - late_minutes / 60.0, 2))`
- `absent`: `late_minutes = 0`, `worked_hours = 0.0`
- `pending`: `late_minutes = 0`, `worked_hours = 0.0`, `checked_in_at = null`

Non-`pending` statuses set `checked_in_at` to the current UTC ISO-8601 timestamp.
Planned and worked hour totals are rounded to 2 decimals.

## Core Data Shapes

### `User`
`{ username: string, role: Role, display_name: string, volunteer_id: string | null }`

### `Shift`
`{ id, day: DayCode, day_label: string (e.g. "Sâmbătă", "Duminică"; supports all 7 days "Luni".."Duminică"), start_time: "HH:MM", end_time: "HH:MM", duration_hours: number, post_key, post_name, min_volunteers: int, max_volunteers: int }`

### `ShiftCoverage`
`{ assigned_count: int, coverage_status: CoverageStatus, is_uncovered: bool, coverage_percent: int }`

### `Assignment`
`{ shift_id, volunteer_id, volunteer_name, checkin_status: CheckinStatus, late_minutes: int, worked_hours: number, checked_in_at: string | null }`

### `ShiftWithAssignments`
`Shift` + `ShiftCoverage` + `{ assignments: Assignment[] }`

### `AvailabilitySlot`
`{ day: DayCode, start_time: "HH:MM", end_time: "HH:MM" }`

### `VolunteerPII`
`{ email: string | null, all_emails: string[], phone: string | null, age: int | null }`

### `Volunteer`
`{ id, full_name, availability_raw: string | null, availability_status: AvailabilityStatus, availability_slots: AvailabilitySlot[], preferred_post: string | null, merged_count: int, notes: string[], assigned_shift_ids: string[], total_worked_hours: number, pii?: VolunteerPII }`

*(M0.2 adds additive `total_worked_hours`.)*

### `VolunteerDetail`
`Volunteer` + `{ assignments: Assignment[] }`

## Endpoints

### 1. `POST /api/v1/auth/login` (Public)
- Body: `{ username, password }`
- `200`: `{ token, user: User }`
- Errors: `401 INVALID_CREDENTIALS`

### 2. `GET /api/v1/auth/me` (Authenticated)
- `200`: `User`
- Errors: `401 UNAUTHORIZED`

### 3. `POST /api/v1/auth/logout` (Authenticated)
- Removes Bearer token from active sessions.
- `204`: empty body
- Errors: `401 UNAUTHORIZED`

### 4. `POST /api/v1/import/shifts` (`organizer`)
- Multipart form-data with field `file`.
- Validates non-empty UTF-8-SIG CSV without NUL bytes, valid `.csv` extension or CSV/text MIME type, and header row with at least 2 columns.
- Note: Persists imported shifts to SQLite and clears stale assignments since M1 (in V3 defaults to `event_id="evt_default"`).
- `200`: `{ shifts_count: int, event_days: string[], warnings: string[] }`
- Errors: `400 INVALID_CSV`, `401`, `403`

### 5. `POST /api/v1/import/volunteers` (`organizer`)
- Multipart form-data with field `file`.
- Same CSV validation rules. Persists deduplicated volunteers to SQLite since M1 (in V3 links to existing `accounts` under Variant A or creates unlinked event-only roster entries inside `event_id`, defaulting to `"evt_default"`).
- Deduplicates by lowercased email column (`email`/`e-mail`), else name column (`nume`/`name`), else keeps rows unique.
- Classifies availability column (`disponib`/`availability`); if missing, counts rows as `empty` with a warning.
- `200`: `{ shifts_count: int, raw_volunteer_rows: int, unique_volunteers: int, merged_duplicate_groups: int, duplicate_rows_removed: int, availability_breakdown: { valid, unknown, out_of_event, empty }, warnings: string[] }`
- Errors: `400 INVALID_CSV`, `401`, `403`

### 6. `GET /api/v1/volunteers` (`organizer`, `coordinator`)
- Query params:
  - `search` (optional): case-insensitive match on `full_name`; for `organizer` also searches `email`, `all_emails`, and `phone`.
  - `availability_status` (optional): exact match on `AvailabilityStatus`.
  - `day` (optional): `DayCode` (`mon..sun`) — keeps volunteers with a slot on that day.
- `200`: `{ total: int, items: Volunteer[] }` (`pii` included only for `organizer`).
- Errors: `401`, `403`

### 7. `GET /api/v1/volunteers/{volunteer_id}` (`organizer`, `coordinator`, `volunteer` own ID only)
- `200`: `VolunteerDetail` (`pii` included only for `organizer`).
- Errors: `401`, `403` (if `volunteer` requests another ID), `404 VOLUNTEER_NOT_FOUND`

### 8. `GET /api/v1/shifts` (`organizer`, `coordinator`, `volunteer`)
- Query params: `day`, `post_key`, `only_uncovered` (`bool`).
- `200`: `{ summary: { total_shifts, covered_shifts, uncovered_shifts }, items: ShiftWithAssignments[] }` (never contains PII).
- Errors: `401`

### 9. `POST /api/v1/shifts/auto-assign` (`organizer`)
- Body: `{ reset_existing: bool = false }`
- Greedy assignment sorted by `(day, start_time, id)`. Picks available, non-overlapping candidates preferring matching `preferred_post`, fewest current assignments, then `id`. Never exceeds `max_volunteers`.
- `200`: `{ assigned_total: int, uncovered_shifts_count: int, uncovered_shift_ids: string[], unassigned_volunteers_count: int }`
- Errors: `401`, `403`

### 10. `GET /api/v1/shifts/{shift_id}/candidates` (`organizer`)
- Returns volunteers who cover the shift, are not already assigned to it, and have no overlapping assignment, sorted by `id`.
- `200`: `{ shift_id, items: Volunteer[] }` (`pii` included for `organizer`), with additive ranking fields `matches_preferred_post: bool` and `current_shifts_count: int` on each item.
- Errors: `401`, `403`, `404 SHIFT_NOT_FOUND`

### 11. `POST /api/v1/shifts/{shift_id}/assignments` (`organizer`)
- Body: `{ volunteer_id }`
- Validation order (updated in M0.2): shift exists (`404 SHIFT_NOT_FOUND`), volunteer exists (`404 VOLUNTEER_NOT_FOUND`), `ALREADY_ASSIGNED` (`409`), `SHIFT_FULL` (`409`), `NOT_AVAILABLE` (`422`), `SHIFT_OVERLAP` (`409`).
- `201`: `{ assignment: Assignment, shift_coverage: ShiftCoverage }`

### 12. `DELETE /api/v1/shifts/{shift_id}/assignments/{volunteer_id}` (`organizer`)
- `200`: `{ shift_id, volunteer_id, shift_coverage: ShiftCoverage }`
- Errors: `401`, `403`, `404 SHIFT_NOT_FOUND`, `404 ASSIGNMENT_NOT_FOUND`

### 13. `PUT /api/v1/shifts/{shift_id}/assignments/{volunteer_id}/checkin` (`coordinator`, `organizer`)
- Body: `{ checkin_status: CheckinStatus, late_minutes?: int | null (>= 0) }`
- `200`: `{ assignment: Assignment, volunteer_total_worked_hours: number, event_total_worked_hours: number }`
- Errors: `401`, `403`, `404 SHIFT_NOT_FOUND`, `404 ASSIGNMENT_NOT_FOUND`, `422 VALIDATION_ERROR`

### 14. `GET /api/v1/public/schedule` (Public)
- `200`: `{ generated_at: string, summary: { total_shifts, covered_shifts, uncovered_shifts, unique_assigned_volunteers, total_planned_hours, total_worked_hours }, shifts: ShiftWithAssignments[] }` (never contains PII).

### 15. `GET /api/v1/volunteer/my-schedule` (`volunteer`)
- `200`: `{ volunteer_id, full_name, total_planned_hours, total_worked_hours, shifts: Array<Shift & { checkin_status, late_minutes, worked_hours, checked_in_at }> }` (never contains PII).
- Errors: `401`, `403`, `404 VOLUNTEER_NOT_FOUND`

### 16. `POST /api/v1/dev/reset` (Public dev helper)
- Resets in-memory fixtures (shifts, volunteers, assignments) to initial state while preserving active auth sessions.
- `200`: `{ reset: true }`

## M2 Organizer Endpoints

Additive endpoints and fields introduced by `feat/m2-be-organizer`. All existing M0/M1 endpoints and response shapes remain backward compatible.

### Additive Fields on Existing Payloads
- `ShiftWithAssignments` (`GET /api/v1/shifts`, `GET /api/v1/public/schedule`):
  - `absent_count: int`
  - `active_count: int` (`assigned_count - absent_count`)
  - `is_understaffed_live: bool` (`active_count < min_volunteers`)
- `Volunteer` / `VolunteerDetail` (when `role == "organizer"` **only**; physically omitted for all other roles):
  - `is_minor: bool` (`age is not None and age < 18`)
- `POST /api/v1/shifts/auto-assign`: when `reset_existing: true`, assignments with `checkin_status != "pending"` stay frozen and count toward `max_volunteers` and volunteer overlap checks.

### Additional Error Codes

| HTTP | Code | Meaning |
| --- | --- | --- |
| 404 | `PREVIEW_NOT_FOUND` | Unknown `preview_id` for CSV import apply |
| 409 | `SHIFT_EXISTS` | Shift with the requested `id` already exists |
| 409 | `HAS_CHECKINS` | Operation would affect or remove non-`pending` check-ins without explicit `recalculate_hours` / `archive_if_checked_in` |
| 409 | `SHIFT_UPDATE_CONFLICT` | Shift edit breaks availability, overlap, or `max_volunteers` (`details.conflicting_volunteer_ids`) |
| 409 | `DUPLICATE_CONTACT` | Normalized email or phone matches an existing volunteer (`details.existing_volunteer_id`) |
| 409 | `ACTIVE_SHIFT_CONFLICT` | Availability update leaves assigned shift(s) uncovered (`details.shift_ids`) |
| 409 | `MERGE_OVERLAP_CONFLICT` | Manual merge involves overlapping or identical shift assignments |
| 409 | `STALE_PREVIEW` | Database changed between CSV `preview` and `apply` (`details.refreshed_summary`) |
| 410 | `PREVIEW_EXPIRED` | Import preview exceeded its 30-minute TTL |
| 422 | `CONFIRMATION_REQUIRED` | `POST /api/v1/event/reset` called without `confirm: true` |

### Endpoints

#### Shift & Volunteer CRUD, Manual Merge, and Event Reset (`organizer` only)
- `POST /api/v1/shifts` (`201`): create manual shift (`source="manual"`). Body: `{ id, day, start_time, end_time, post_key?, post_name, min_volunteers, max_volunteers }`. Errors: `409 SHIFT_EXISTS`, `422 VALIDATION_ERROR`.
- `PATCH /api/v1/shifts/{shift_id}` (`200`): edit shift fields; optional `recalculate_hours` and `force_unassign_conflicting` (body or query). Errors: `404 SHIFT_NOT_FOUND`, `409 HAS_CHECKINS`, `409 SHIFT_UPDATE_CONFLICT`, `422 VALIDATION_ERROR`.
- `DELETE /api/v1/shifts/{shift_id}` (`200`): query `archive_if_checked_in: bool = false`. Archives (`archived=1`) instead of deleting when check-ins exist and flag is true. Returns `{ shift_id, deleted, archived, preserved_checkins }`. Errors: `404 SHIFT_NOT_FOUND`, `409 HAS_CHECKINS`.
- `POST /api/v1/volunteers` (`201`): create manual volunteer (`source="manual"`, `availability_source="manual"`). Body: `{ full_name, preferred_post?, notes?, availability_slots?, availability_raw?, pii?, allow_duplicate? }`. Errors: `409 DUPLICATE_CONTACT`, `422 VALIDATION_ERROR`.
- `PATCH /api/v1/volunteers/{volunteer_id}` (`200`): edit metadata, `notes`, `pii`, and/or `availability_slots` (sets `availability_status="valid"` when non-empty and `availability_source="manual"`); optional `force_unassign_conflicting`. Errors: `404 VOLUNTEER_NOT_FOUND`, `409 ACTIVE_SHIFT_CONFLICT`, `409 HAS_CHECKINS`, `422 VALIDATION_ERROR`.
- `DELETE /api/v1/volunteers/{volunteer_id}` (`200`): query `archive_if_checked_in: bool = false`. Returns `{ volunteer_id, deleted, archived, preserved_checkins }`. Errors: `404 VOLUNTEER_NOT_FOUND`, `409 HAS_CHECKINS`.
- `POST /api/v1/volunteers/merge` (`200`): body `{ primary_id, secondary_id }`. Atomically merges notes, `all_emails`, missing contact fields, availability slots, and non-conflicting assignments. Returns `{ primary, merged_secondary_id, transferred_assignments }`. Errors: `404 VOLUNTEER_NOT_FOUND`, `409 MERGE_OVERLAP_CONFLICT`, `422 VALIDATION_ERROR`.
- `POST /api/v1/event/reset` (`200`): body `{ confirm: bool, mode: "empty" | "fixtures" = "empty" }`. Preserves active auth sessions and clears `import_previews`. Errors: `422 CONFIRMATION_REQUIRED`.

#### Claimable Profile Authentication (Public)
- `POST /api/v1/auth/volunteer-login` (`200`): body `{ identifier: string }` (matches normalized `email`, `all_emails`, or `phone`). Returns `{ token, user }`. Returns identical `401 INVALID_CREDENTIALS` when not found or ambiguous (shared phone).
- `GET /api/v1/auth/demo-volunteers` (`200`): returns `{ items: Array<{ id, full_name }> }` capped at `25` non-archived volunteers with zero PII fields.

#### Statistics & CSV Exports
- `GET /api/v1/stats/overview` (`organizer`, `200`): returns `{ total_shifts, covered_shifts, uncovered_shifts, understaffed_live_shifts, total_volunteers, action_required_volunteers, unassigned_volunteers, overloaded_volunteers, attendance_breakdown, total_planned_hours, total_worked_hours, coverage_by_post }`.
- `GET /api/v1/export/timesheet.csv` (`organizer`, `200`): `text/csv; charset=utf-8` with UTF-8 BOM, attachment `timesheet.csv`, formula-injection sanitized (preserving readable numeric phone numbers). Columns: `volunteer_id,full_name,email,phone,age,shift_id,day,start_time,end_time,post_name,checkin_status,late_minutes,worked_hours`.
- `GET /api/v1/export/schedule.csv` (Public / any role, `200`): `text/csv; charset=utf-8` with UTF-8 BOM, attachment `schedule.csv`, strictly zero PII. Columns: `shift_id,day,day_label,start_time,end_time,post_name,assigned_count,min_volunteers,max_volunteers,active_count,coverage_status,volunteers`.

#### Two-Step CSV Import (`Preview -> Resolve -> Apply`, `organizer` only)
- `POST /api/v1/import/shifts/preview` (`200`): multipart `file` + form `mode: "replace" | "merge"` (default `"merge"`). Does not mutate DB. Returns `{ preview_id, mode, expires_at, summary, additions, conflicts, conflicts_total, conflicts_truncated, warnings }` (30-min TTL, conflicts capped at 200). Errors: `400 INVALID_CSV`.
- `POST /api/v1/import/shifts/apply` (`200`): JSON `{ preview_id, resolutions?: Record<string, "skip" | "overwrite"> }`. Runs atomically under `RLock` with `db_version` check. Returns `{ shifts_count, applied, skipped, warnings }`. Errors: `404 PREVIEW_NOT_FOUND`, `409 STALE_PREVIEW`, `410 PREVIEW_EXPIRED`.
- `POST /api/v1/import/volunteers/preview` (`200`): multipart `file` + form `mode: "replace" | "merge"` (default `"merge"`). Does not mutate DB. Returns `{ preview_id, mode, expires_at, summary, additions, conflicts, conflicts_total, conflicts_truncated, merged_groups, warnings }` (30-min TTL, conflicts capped at 200). Errors: `400 INVALID_CSV`.
- `POST /api/v1/import/volunteers/apply` (`200`): JSON `{ preview_id, resolutions?: Record<string, "skip" | "overwrite" | "merge_fields" | "create_new">, split_group_ids?: string[] }`. Runs atomically under `RLock` with `db_version` check; preserves existing `volunteer_id`, assignments, check-ins, and `availability_source="manual"` rows unless `"overwrite"` is explicitly chosen. Returns `{ volunteers_count, applied, skipped, created, updated, warnings }`. Errors: `404 PREVIEW_NOT_FOUND`, `409 STALE_PREVIEW`, `410 PREVIEW_EXPIRED`.

## M2 Live Endpoints

Additive endpoints introduced by `feat/m2-be-live`. All existing M0/M1 endpoints and response shapes remain backward compatible.

### Security Guarantee
`GET /api/v1/shifts/{shift_id}/swap-candidates`, `POST /api/v1/shifts/{shift_id}/swap`, `GET /api/v1/notifications`, and `GET /api/v1/events/log` physically omit `pii`, `email`, `phone`, `age`, and `is_minor` for every role (including `organizer`). Notification texts and `event_log` payloads never store email addresses, phone numbers, or ages.

### Additional Error Codes

| HTTP | Code | Meaning |
| --- | --- | --- |
| 409 | `CHECKIN_LOCKED` | Volunteer cannot release a shift whose `checkin_status != "pending"` |
| 409 | `ACTIVE_SHIFT_CONFLICT` | New availability leaves assigned shift(s) uncovered (`details.conflicting_shift_ids`) |
| 409 | `HAS_CHECKINS` | Volunteer cannot withdraw application after check-in history exists |
| 409 | `AMBIGUOUS_CONTACT` | Multiple existing profiles match the walk-in email/phone (no PII disclosed) |

### Endpoints

#### Quick Swap & PII-Free Swap Candidates (`organizer`, `coordinator`)
- `GET /api/v1/shifts/{shift_id}/swap-candidates` (`200`): returns `{ shift_id, items: Array<{ id, full_name, preferred_post, matches_preferred_post, current_shifts_count }> }` sorted by `(not matches_preferred_post, current_shifts_count, id)`. Zero PII for both roles. Errors: `404 SHIFT_NOT_FOUND`.
- `POST /api/v1/shifts/{shift_id}/swap` (`200`): body `{ out_volunteer_id, in_volunteer_id, reason? }`. Atomically swaps outgoing volunteer for incoming volunteer under `RLock`, records outgoing prior check-in status and reason in `event_log` (`"quick_swap"`), and notifies `organizer`, `out_volunteer_id`, and `in_volunteer_id`. Returns `{ shift_id, removed_volunteer_id, assigned_volunteer_id, assigned_volunteer_name, shift_coverage, event_log_id }`. Errors: `404 SHIFT_NOT_FOUND`, `404 ASSIGNMENT_NOT_FOUND`, `404 VOLUNTEER_NOT_FOUND`, `409 ALREADY_ASSIGNED`, `409 SHIFT_OVERLAP`, `422 NOT_AVAILABLE`.

#### Volunteer Self-Signup, Self-Release, Availability, Walk-in & Withdrawal
- `GET /api/v1/volunteer/open-shifts` (`volunteer`, `200`): returns `{ volunteer_id, items }` of eligible non-overlapping shifts with `assigned_count < max_volunteers`, sorted uncovered first then `(day, start_time, id)`.
- `POST /api/v1/volunteer/shifts/{shift_id}/signup` (`volunteer`, `201`): TOCTOU-safe self-signup under `RLock`. Returns `{ assignment, shift_coverage, event_log_id }`. Errors: `404 SHIFT_NOT_FOUND`, `404 VOLUNTEER_NOT_FOUND`, `409 ALREADY_ASSIGNED`, `409 SHIFT_FULL`, `409 SHIFT_OVERLAP`, `422 NOT_AVAILABLE`.
- `POST /api/v1/volunteer/shifts/{shift_id}/drop` (`volunteer`, `200`): optional body `{ reason? }`. Forbidden when `checkin_status != "pending"`. Returns `{ shift_id, volunteer_id, shift_coverage, event_log_id }`. Errors: `404 SHIFT_NOT_FOUND`, `404 ASSIGNMENT_NOT_FOUND`, `409 CHECKIN_LOCKED`.
- `PUT /api/v1/volunteer/me/availability` (`volunteer`, `200`): body `{ availability_slots: AvailabilitySlot[] }` (max 28 slots, `start_time < end_time`). Rejects narrowing/removing windows covering assigned shifts. Returns `{ volunteer_id, availability_status, availability_slots, event_log_id }`. Errors: `409 ACTIVE_SHIFT_CONFLICT`, `422 VALIDATION_ERROR`.
- `POST /api/v1/volunteers/apply` (Public, `201`): body `{ full_name, email?, phone?, age?, preferred_post?, availability_slots?, availability_raw?, notes? }`. Claims existing profile on unique normalized email/phone match (`claimed_existing: true`) or creates new walk-in volunteer (`claimed_existing: false`), issuing a fresh volunteer session token. Returns `{ token, user, volunteer_id, claimed_existing }`. Errors: `409 AMBIGUOUS_CONTACT`, `422 VALIDATION_ERROR`.
- `DELETE /api/v1/volunteer/me/application` (`volunteer`, `200`): forbidden if any check-in exists; otherwise withdraws (archives when `archived` column exists, else deletes) volunteer and invalidates active sessions. Returns `{ volunteer_id, withdrawn, archived, event_log_id }`. Errors: `409 HAS_CHECKINS`.

#### Offline In-App Notifications & Event Log
- `GET /api/v1/notifications` (`organizer`, `coordinator`, `volunteer`, `200`): query `unread_only: bool = false`, `limit: int = 50` (max `100`). Strictly scoped to caller role / `volunteer_id`. Returns `{ unread_count, items }`.
- `POST /api/v1/notifications/{notification_id}/read` (`organizer`, `coordinator`, `volunteer`, `200`): marks notification read only inside caller's scope. Returns `404 NOT_FOUND` for missing or foreign IDs.
- `POST /api/v1/notifications/read-all` (`organizer`, `coordinator`, `volunteer`, `200`): marks all unread notifications in caller's scope read. Returns `{ updated_count }`.
- `GET /api/v1/events/log` (`organizer`, `200`): query `event_type?`, `shift_id?`, `limit: int = 100` (max `200`). Returns `{ total, items }` ordered newest first, strictly without PII.

## V3 Platform Endpoints (Target Multi-Event & 4-Role Contract — Waves 1–3)

Additive target contract for transitioning to a multi-event platform with a 4th governance role (`admin`) under **Variant A** (exclusive platform account control by `admin`, while `organizer` retains event-scoped roster import and PII for their curated events).

> **Status:** Planned (not yet implemented on `main @ 833303e`). Existing M0/M1/M2 endpoints and tests remain 100% backward compatible.

### V3 Conventions, Backward Compatibility & PII Matrix
- **Default Event Scoping:** All existing M0/M1/M2 routes accept an optional `?event_id=` query parameter (or header/body override where noted). When omitted, they transparently resolve to `evt_default` so the 70 existing tests and hackathon mentor checks run unmodified.
- **Extended Role Enum:** `Role = "admin" | "organizer" | "coordinator" | "volunteer"`.
- **PII Matrix (Variant A):**
  - `organizer` (scoped strictly to their curated events in `event_staff`): receives `pii` (`email`, `all_emails`, `phone`, `age`, `is_minor`) on `/api/v1/volunteers`, `/api/v1/volunteers/{id}`, `/api/v1/shifts/{id}/candidates`, and `/api/v1/export/timesheet.csv`.
  - `admin`: manages platform `accounts` and moderation, **never** receives operational `pii` on `/api/v1/volunteers` or foreign event rosters.
  - `coordinator`, `volunteer`, `public`: `pii` and `is_minor` are physically omitted everywhere (including dossiers, complaints, trainings, notifications, maps, staff profiles, swap board, and daily puzzle).

### Additional Error Codes (V3)

| HTTP | Code | Wave | Meaning |
| --- | --- | --- | --- |
| 403 | `EVENT_ACCESS_DENIED` | W1 | Caller is not assigned to the requested `event_id` |
| 403 | `ACCOUNT_SUSPENDED` | W1 | Authenticated account has `status == "suspended"` |
| 403 | `SELF_MODERATION_FORBIDDEN` | W2 | Targeted `admin` attempted to read or modify a complaint filed against themselves |
| 404 | `EVENT_NOT_FOUND` | W1 | Unknown `event_id` |
| 404 | `ACCOUNT_NOT_FOUND` | W1 | Unknown `account_id` |
| 404 | `COMPLAINT_NOT_FOUND` | W2 | Unknown `complaint_id` |
| 404 | `TRAINING_NOT_FOUND` | W2 | Unknown `training_id` |
| 404 | `SWAP_REQUEST_NOT_FOUND` | W3 | Unknown `request_id` |
| 409 | `ACCOUNT_EXISTS` | W1 | Duplicate `username` or normalized email |
| 409 | `ALREADY_ENROLLED` | W1 | Volunteer is already enrolled in the event |
| 409 | `CONFIRMATION_LOCKED` | W2 | Cannot change 72h confirmation after check-in started (`checkin_status != "pending"`) |
| 409 | `SWAP_REQUEST_EXISTS` | W3 | Open P2P swap request already exists for this shift/volunteer |
| 409 | `SWAP_REQUEST_CLOSED` | W3 | Swap request was already accepted or cancelled |
| 422 | `INVALID_TRAINING_SCHEMA` | W2 | Training JSON/Markdown payload failed schema validation |

### Wave 1 — Multi-Event, `admin` Governance & Platform Accounts (Variant A)

#### Admin Account Management (`admin` only)
- `GET /api/v1/admin/accounts` (`200`): query `role?`, `status?`, `search?`, `limit?`. Lists platform accounts (no password hashes).
- `POST /api/v1/admin/accounts` (`201`): body `{ username, password, role, display_name, email?, phone?, is_super_admin? }`. Errors: `409 ACCOUNT_EXISTS`, `422 VALIDATION_ERROR`.
- `PATCH /api/v1/admin/accounts/{account_id}` (`200`): edit `role`, `status` (`"active" | "suspended"`), `display_name`, `bio`, `avatar_url`. Suspending invalidates active sessions. Errors: `404 ACCOUNT_NOT_FOUND`, `422 VALIDATION_ERROR`.
- `POST /api/v1/admin/accounts/import` (`200`): multipart `file` (CSV). Bulk-creates/links platform accounts exclusively under `admin`. Returns `{ created, skipped, conflicts, warnings }`. Errors: `400 INVALID_CSV`.
- `POST /api/v1/admin/events/{event_id}/volunteers/{volunteer_id}/promote-account` (`201`): promotes an event-only guest roster entry (`account_link_status="unlinked"`) into a full platform `accounts` record and links it. Errors: `404 EVENT_NOT_FOUND`, `404 VOLUNTEER_NOT_FOUND`, `409 ACCOUNT_EXISTS`.

#### Events Catalog, Search, Editing & Completeness
- `GET /api/v1/events` (Public / Authenticated, `200`): query `search?`, `location?`, `day?`, `category?`, `beginner_friendly?`, `status?` (non-staff callers see `"published"` only). Returns `{ total, items }` with `completeness_percent`, `missing_fields`, and `is_enrolled` (for volunteers).
- `GET /api/v1/events/{event_id}` (Public / Authenticated, `200`): detailed event card including `missing_fields: string[]`, `completeness_percent: int`, staff summary (photos/names, no volunteer PII), and venue map summary. Errors: `404 EVENT_NOT_FOUND`.
- `POST /api/v1/events` (`admin`, `organizer`, `201`): creates an event (`organizer`-created events start as `"draft"` until approved by `admin`). Returns event with `missing_fields` and `completeness_percent`.
- `PATCH /api/v1/events/{event_id}` (`admin`, assigned `organizer`, `200`): updates metadata, dates, address, coordinates, `assembly_point`, `beginner_friendly`, and recomputes `missing_fields[]`. Errors: `403 EVENT_ACCESS_DENIED`, `404 EVENT_NOT_FOUND`.
- `DELETE /api/v1/events/{event_id}` (`admin`, assigned `organizer`, `200`): archives event when check-ins exist (`status="archived"`), else deletes. Errors: `403 EVENT_ACCESS_DENIED`, `404 EVENT_NOT_FOUND`.
- `POST /api/v1/admin/events/{event_id}/approve` (`admin`, `200`): body `{ status: "published" | "draft" | "archived" }`.
- `PUT /api/v1/events/{event_id}/staff` (`admin`, `200`): body `{ staff: Array<{ account_id, staff_role: "organizer" | "coordinator", post_key?: string | null }> }`. Replaces curated staff assignments for the event.
- `POST /api/v1/events/{event_id}/enroll` (`volunteer`, `201`): enrolls caller into a published event's roster (linked by `account_id`). Errors: `404 EVENT_NOT_FOUND`, `409 ALREADY_ENROLLED`.
- `DELETE /api/v1/events/{event_id}/enroll` (`volunteer`, `200`): unenrolls caller if no check-in history exists on this event. Errors: `409 HAS_CHECKINS`.

### Wave 2 — Charter, Anonymous Complaints, Dossier, Trainings & 72h/24h Notifications

#### Charter & Anonymous Complaints
- `GET /api/v1/charter` (Public, `200`): returns `{ version, title, content_md, updated_at }`.
- `PUT /api/v1/admin/charter` (`admin`, `200`): body `{ title, content_md }`. Increments `version`.
- `POST /api/v1/complaints` (Authenticated, `201`): body `{ target_role: "organizer" | "coordinator" | "admin", target_account_id, event_id?, category, body }`. Stores anonymously (`reporter_hash` only, never exposed). Complaints with `target_role == "admin"` are restricted to `role == "organizer"` and stored **append-only**. Returns `{ complaint_id, status: "open" }`. Errors: `403 FORBIDDEN`, `422 VALIDATION_ERROR`.
- `GET /api/v1/admin/complaints` (`admin`, `200`): returns anonymous complaints **excluding** any row where `target_account_id == caller.account_id`. Zero reporter identity fields returned.
- `PATCH /api/v1/admin/complaints/{complaint_id}` (`admin`, `200`): body `{ status: "open" | "reviewing" | "resolved", resolution_note? }`. Rejects if caller is the targeted `admin`. Errors: `403 SELF_MODERATION_FORBIDDEN`, `404 COMPLAINT_NOT_FOUND`.

#### Cross-Event Volunteer Dossier & Certificate
- `GET /api/v1/volunteers/{volunteer_id}/dossier` (Authenticated, `200`):
  - Peer volunteer view: `{ display_name, avatar_url, experience_tier: "newcomer" | "active" | "mentor", total_verified_hours, events_count, opted_in_trainings }` (zero PII, zero organizer notes, zero punitive ratings).
  - Assigned `organizer` view (only for volunteers in their curated `event_id`): adds event-scoped history and notes **strictly within that organizer's events**. Foreign event queries return `403 EVENT_ACCESS_DENIED`.
- `GET /api/v1/volunteer/me/certificate` (`volunteer`, `200`): returns printable/JSON verified hours summary across completed check-ins (no third-party PII).

#### Anonymous & Voluntary Trainings (+ AI Authoring Format)
- `GET /api/v1/trainings` (Authenticated / Public summary, `200`): query `status?`, `category?`. Non-admin callers see `"published"` (plus own drafts for `organizer`).
- `GET /api/v1/trainings/{training_id}` (`200`): returns structured lesson JSON (`cards[]`, optional `quiz[]`, `duration_minutes`). Errors: `404 TRAINING_NOT_FOUND`.
- `POST /api/v1/trainings` (`admin`, `organizer`, `201`): validates canonical lesson schema (AI-authorable JSON/Markdown format). `admin` publishes immediately; `organizer` submissions enter `"pending_approval"`. Errors: `422 INVALID_TRAINING_SCHEMA`.
- `PATCH /api/v1/trainings/{training_id}` (`admin`, authoring `organizer`, `200`): edits lesson content/status. Errors: `403 FORBIDDEN`, `422 INVALID_TRAINING_SCHEMA`.
- `POST /api/v1/admin/trainings/{training_id}/review` (`admin`, `200`): body `{ decision: "published" | "rejected", review_note? }`.
- `POST /api/v1/trainings/{training_id}/complete` (`volunteer`, `200`): body `{ quiz_answers?, show_badge: bool = false }`. Records anonymous aggregate completion; attaches to caller dossier **only** when `show_badge == true`.

#### 72h Confirmation, 24h Reminders & Staffing Alerts
- `POST /api/v1/shifts/{shift_id}/reminders` (`organizer`, `admin`, `200`): body `{ kind: "confirmation_72h" | "reminder_24h" }`. Creates in-app notifications scoped to assigned volunteers and returns `{ sent_count, mailto_digest }` for optional off-platform email use.
- `POST /api/v1/volunteer/shifts/{shift_id}/confirm` (`volunteer`, `200`): body `{ status: "confirmed" | "declined" }`. On `"declined"`, notifies the event's curated `organizer` and `coordinator` with swap prompt. Errors: `404 ASSIGNMENT_NOT_FOUND`, `409 CONFIRMATION_LOCKED`.
- `GET /api/v1/notifications` (additive V3 filters): `event_id?`, `category?` (`"shift" | "confirmation" | "staffing_alert" | "swap" | "training" | "governance" | "system"`).

### Wave 3 — Maps, Staff Profiles, P2P Swap Board & Daily Puzzle

#### Venue & Post Maps (`Google Maps iframe`, zero API keys)
- `GET /api/v1/events/{event_id}/map` (Public, `200`): returns venue and post coordinates, `assembly_point`, `maps_query`, safe `embed_url` (`https://maps.google.com/maps?q=...&output=embed`), and external `open_url` fallback.
- `PUT /api/v1/events/{event_id}/posts/{post_key}/location` (`admin`, assigned `organizer`, `200`): body `{ description?, assembly_point?, lat?, lng?, maps_query?, coordinator_account_id? }`. Errors: `403 EVENT_ACCESS_DENIED`.

#### Staff Public Profiles (`organizer`, `coordinator`)
- `GET /api/v1/staff/{account_id}/profile` (Public, `200`): returns `{ account_id, display_name, role, avatar_url, bio, curated_events, curated_posts }` (strictly zero volunteer PII).
- `PATCH /api/v1/staff/me/profile` (`organizer`, `coordinator`, `200`): updates own `display_name`, `avatar_url`, `bio`.

#### Peer-to-Peer Shift Swap Board
- `GET /api/v1/volunteer/swap-requests` (`volunteer`, `200`): query `event_id?`. Returns open swap requests for shifts eligible under caller's availability without overlaps (zero PII).
- `POST /api/v1/volunteer/shifts/{shift_id}/swap-request` (`volunteer`, `201`): body `{ reason? }`. Requires `checkin_status == "pending"`. Errors: `409 CHECKIN_LOCKED`, `409 SWAP_REQUEST_EXISTS`.
- `DELETE /api/v1/volunteer/swap-requests/{request_id}` (`volunteer`, `200`): cancels own open swap request. Errors: `404 SWAP_REQUEST_NOT_FOUND`, `409 SWAP_REQUEST_CLOSED`.
- `POST /api/v1/volunteer/swap-requests/{request_id}/accept` (`volunteer`, `200`): atomically swaps outgoing volunteer for caller under `RLock` via M2 `Quick Swap` transaction logic, emits `event_log` and notifications. Errors: `404 SWAP_REQUEST_NOT_FOUND`, `409 SWAP_REQUEST_CLOSED`, `409 SHIFT_OVERLAP`, `422 NOT_AVAILABLE`.

#### Between-Event Daily Route Puzzle (LinkedIn Zip-style)
- `GET /api/v1/community/daily-puzzle` (`volunteer`, `200`): returns deterministic daily grid puzzle ("connect all posts in one path") and caller's completion status.
- `POST /api/v1/community/daily-puzzle/complete` (`volunteer`, `200`): body `{ puzzle_date, moves_count, duration_sec }`. Idempotent daily completion record.
