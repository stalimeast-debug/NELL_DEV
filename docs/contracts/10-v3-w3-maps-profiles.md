# Task V3-W3-MAPS-PROFILES: Venue & Post Maps (Zero-Key Google Maps Iframe) and Public Staff Profiles

> **Hard Guards (read before planning):**
> - **Responsibility boundary:** You own `backend/app/v3_maps_profiles/`, `backend/app/routers/v3_maps_profiles.py`, `backend/tests/test_v3_w3_maps_profiles.py`, and the `# V3 W3 Maps & Profiles` additive wiring block in `backend/app/dependencies.py` and `backend/app/main.py`. Do NOT edit `frontend/**`, `backend/app/v3_community/**`, `backend/app/routers/v3_community.py`, `backend/app/domain/**`, `backend/app/repositories/**`, `backend/app/services/**`, `backend/app/m2_organizer/**`, `backend/app/m2_live/**`, `backend/app/v3_accounts/**`, `backend/app/v3_events/**`, `backend/app/v3_governance/**`, `backend/app/v3_trainings/**`, any existing router, any existing test file, `backend/requirements.txt`, `docs/**`, or `start.py`.
> - **Zero paid external APIs or new packages:** Everything runs 100% offline using Python 3.10+ stdlib (`sqlite3`, `urllib.parse`, `re`, `json`) and existing `backend/requirements.txt`. Maps use free zero-key `https://maps.google.com/maps?q=...&z=15&output=embed` URLs only.
> - **Strict PII & URL safety barriers:** `GET /api/v1/events/{event_id}/map`, `PUT /api/v1/events/{event_id}/posts/{post_key}/location`, `GET /api/v1/staff/{account_id}/profile`, and `PATCH /api/v1/staff/me/profile` MUST NEVER expose volunteer `pii`, `email`, `phone`, `age`, `is_minor`, staff `email`, staff `phone`, or `password_hash`. Reject unsafe `avatar_url` schemes (`javascript:`, `data:`, `vbscript:`) with `422 VALIDATION_ERROR`.
> - **Database & Windows file-lock safety:** Automated tests (`pytest`) must never read or write `backend/data/event.db`. Always close `SQLiteRepository` connections cleanly in tests.

**Repository:** `NELL_DEV` (local monorepo, `origin` on GitHub)
**Baseline:** `main @ ccff2f3` (V3 Waves 1–2 merged + demo dossier fix; `99 passed, 1 warning` backend pytest; frontend `tsc --noEmit` & `npm run build` green)
**Status:** This contract specifies future work; it does not mean the work is implemented or tested.
**Owner / Branch:** Person 1 (Backend A) | `feat/v3-w3-maps-profiles`
**Parallel In-Flight Branches:** `feat/v3-w3-swap-puzzle` (Person 2 — Backend B) and `feat/v3-w3-frontend` (Person 3 — Frontend)

Read first: `docs/api-contract.md` (`## V3 Platform Endpoints` — Wave 3 Maps & Staff Profiles + Conventions), `docs/backend-contracts.md` (Sections 2.1, 2.3, 3.4, 4), `docs/requirements.md` (`REQ-V3-09`, `REQ-V3-10`), `docs/ufd.md` (`UC-25`, `UC-26`), `backend/app/v3_events/service.py` (`_build_venue_map`), `backend/app/v3_events/store.py`, `backend/app/v3_events/middleware.py`, `backend/app/v3_accounts/store.py`, `backend/app/dependencies.py`, `backend/app/main.py`, `backend/tests/test_m02_architecture.py`.

---

## 1. Responsibility Boundary and Invariants

- **Owned paths (you may edit or create):**
  - `backend/app/dependencies.py` (additive `# V3 W3 Maps & Profiles` wiring block ONLY: `_v3_maps_profiles_store`, `_v3_maps_profiles_service`, `get_v3_maps_profiles_service()`)
  - `backend/app/main.py` (additive `# V3 W3 Maps & Profiles` router registration ONLY)
  - **New files to create:**
    - `backend/app/v3_maps_profiles/__init__.py`
    - `backend/app/v3_maps_profiles/schemas.py`
    - `backend/app/v3_maps_profiles/store.py`
    - `backend/app/v3_maps_profiles/service.py`
    - `backend/app/routers/v3_maps_profiles.py`
    - `backend/tests/test_v3_w3_maps_profiles.py`
- **Untouched / single-owner paths (decision gate required before any edit):**
  - `frontend/**` (owned by `feat/v3-w3-frontend`)
  - `backend/app/v3_community/**`, `backend/app/routers/v3_community.py` (owned by `feat/v3-w3-swap-puzzle`)
  - `backend/app/domain/**`, `backend/app/repositories/**`, `backend/app/services/**` (`StoragePort` 15 signatures stay unchanged)
  - `backend/app/m2_organizer/**`, `backend/app/m2_live/**`, `backend/app/v3_accounts/**`, `backend/app/v3_events/**`, `backend/app/v3_governance/**`, `backend/app/v3_trainings/**`
  - All existing routers (`auth.py`, `checkin.py`, `dev.py`, `imports.py`, `m2_live.py`, `m2_organizer.py`, `schedule.py`, `shifts.py`, `v3_accounts.py`, `v3_events.py`, `v3_governance.py`, `v3_trainings.py`, `volunteers.py`)
  - All existing test files, `backend/requirements.txt`, `docs/**`, `start.py`
- **Code and repo invariants:**
  - All backend tests remain green from CWD `backend/`: `.venv/bin/python -m pytest -v`.
  - **AST architectural rules:** `backend/app/domain/` stays pure stdlib; `backend/app/v3_maps_profiles/` contains zero `fastapi`/`starlette` imports; `backend/app/routers/v3_maps_profiles.py` contains zero `app.repositories` imports.
  - **Reuse existing error classes (Rule 4 of `docs/backend-contracts.md`):** zero new error classes required; reuse `EventNotFoundError` and `EventAccessDeniedError` from `app.v3_events.errors`, `AccountNotFoundError` from `app.v3_accounts.errors`, and `ForbiddenError` / `ValidationDomainError` from `app.domain.errors`.
  - **Optional string nullability (Rule 6 of `docs/backend-contracts.md`):** all optional string fields (`post_name`, `description`, `assembly_point`, `maps_query`, `coordinator_account_id`, `display_name`, `avatar_url`, `bio`) accept `Optional[str] = None`, and `lat`/`lng` accept `Optional[float] = None`. Explicit `null` clears optional nullable fields; omitted fields stay untouched on `PATCH`.
  - **No hand-typed metrics:** every test count and command outcome in the PR summary comes verbatim from command output.
  - **Frozen stack:** Python 3.10+, FastAPI, Pydantic v2, stdlib `sqlite3`. Use separate git worktrees if running parallel local agents.
  - Commit in small logical steps (one commit per numbered workstream).

## 2. Goal, Grounding, and Settled Decisions

Implement V3 Wave 3 Venue & Post Maps (`REQ-V3-09`) and Public Staff Profiles (`REQ-V3-10`): zero-key Google Maps `output=embed` `iframe` URL generation for events and per-post locations (persisted in `event_posts`), plus public organizer/coordinator profiles with self-service profile editing (`PATCH /api/v1/staff/me/profile`).

### Baseline Snapshot

- `main @ ccff2f3`: `99 passed, 1 warning` across all 12 backend pytest suites; `backend/app/v3_events/middleware.py` already exempts `/api/v1/events*` (except `/events/log`) and `/api/v1/staff/`, so all 4 endpoints in this contract work globally without false `403 EVENT_ACCESS_DENIED`.
- `backend/app/v3_events/service.py` already implements `_build_venue_map` using `https://maps.google.com/maps?q={query_expr}&z=15&output=embed` and `https://maps.google.com/maps?q={query_expr}`.
- `accounts` table already stores `avatar_url` and `bio`; `event_staff` already stores `(event_id, account_id, staff_role, post_key)`.

### Settled Decisions (Do Not Re-Research)

- **Zero API keys for maps:** Build URLs strictly with `urllib.parse.quote_plus`: priority order `maps_query` -> `f"{lat},{lng}"` -> `address` -> `location_name`. Produce `embed_url = f"https://maps.google.com/maps?q={expr}&z=15&output=embed"` and `open_url = f"https://maps.google.com/maps?q={expr}"` (or `(None, None)` when no field is present).
- **Post discovery from `shifts`:** `GET /api/v1/events/{event_id}/map` merges saved `event_posts` rows with distinct `(post_key, post_name)` discovered from `shifts WHERE event_id = ?` so imported events expose every post before manual customization. A post without its own `maps_query`/`lat,lng`/`assembly_point` returns `embed_url: null, open_url: null` so the UI cleanly indicates inheritance from the venue map.
- **Route registration order:** Register `PATCH /api/v1/staff/me/profile` **before** `GET /api/v1/staff/{account_id}/profile` in `backend/app/routers/v3_maps_profiles.py`.
- **Zero PII on staff profiles:** `GET /api/v1/staff/{account_id}/profile` exposes `account_id`, `display_name`, `role`, `avatar_url`, `bio`, `curated_events`, and `curated_posts` only — never `email`, `phone`, `password_hash`, or volunteer records.

## 3. Ordered Workstreams

Execute in strict order: `0 -> 1 -> 2 -> 3`. Commit after each numbered workstream.

### 0. Schemas, URL Builders & `event_posts` Table

- Create `backend/app/v3_maps_profiles/__init__.py` and `backend/app/v3_maps_profiles/schemas.py` (Pydantic v2, zero `fastapi`/`starlette` imports):
  - `PostLocationUpdateRequest`: `post_name: Optional[str] = None`, `description: Optional[str] = None`, `assembly_point: Optional[str] = None`, `lat: Optional[float] = None`, `lng: Optional[float] = None`, `maps_query: Optional[str] = None`, `coordinator_account_id: Optional[str] = None`.
  - `StaffProfileUpdateRequest`: `display_name: Optional[str] = None`, `avatar_url: Optional[str] = None`, `bio: Optional[str] = None`.
- Create `backend/app/v3_maps_profiles/store.py` (sharing `SQLiteRepository._conn`, `_lock`, `_transaction()`, zero `fastapi`/`starlette` imports):
  - Idempotently create `event_posts`:
    - `event_id TEXT NOT NULL REFERENCES events(id) ON DELETE CASCADE`
    - `post_key TEXT NOT NULL`
    - `post_name TEXT NOT NULL`
    - `description TEXT`
    - `assembly_point TEXT`
    - `lat REAL`
    - `lng REAL`
    - `maps_query TEXT`
    - `coordinator_account_id TEXT`
    - `PRIMARY KEY (event_id, post_key)`
    - Index `idx_event_posts_event ON event_posts(event_id)` and `idx_event_posts_coord ON event_posts(coordinator_account_id)`.
  - Implement query helpers for `events`, `event_posts` (upsert + lookup), distinct shift posts per `event_id`, `accounts` public lookup (`role IN ('organizer', 'coordinator')`, zero PII columns), `accounts` profile update, and `event_staff JOIN events` curated event listings.
- Implement pure validation helpers in `backend/app/v3_maps_profiles/service.py`:
  - `build_map_urls(maps_query, lat, lng, address=None, location_name=None) -> tuple[Optional[str], Optional[str]]`.
  - Coordinate validation: reject `lat` outside `[-90.0, 90.0]`, `lng` outside `[-180.0, 180.0]`, NaN/inf, or half-specified coordinates (`lat` without `lng` or `lng` without `lat`) with `422 VALIDATION_ERROR`.
  - `validate_avatar_url(raw: Optional[str]) -> Optional[str]`: coerce `None` or blank string to `None`; max length `512`; allow only `https://`, `http://`, or relative paths starting with single `/` (not `//`); reject `javascript:`, `data:`, `vbscript:`, or other schemes with `422 VALIDATION_ERROR`.

### 1. Venue & Post Maps Service and Endpoints

- Implement in `backend/app/v3_maps_profiles/service.py` and expose via `backend/app/routers/v3_maps_profiles.py` (zero `app.repositories` imports):
  - `GET /api/v1/events/{event_id}/map` (Public, `200`): verify event exists (`404 EVENT_NOT_FOUND`). Build `venue` (`location_name`, `address`, `assembly_point`, `lat`, `lng`, `maps_query`, `embed_url`, `open_url`) from `events` row. Merge `event_posts` rows with distinct `(post_key, post_name)` from `shifts WHERE event_id = ?` (sorted by `post_key`). For each post, compute `embed_url`/`open_url` from the post's own `maps_query` / `(lat, lng)` / `assembly_point` (returning `None` if all three are empty) and attach `coordinator_display_name` from `accounts` when `coordinator_account_id` is set. Return `{ event_id, venue, posts }`.
  - `PUT /api/v1/events/{event_id}/posts/{post_key}/location` (`admin`, assigned `organizer`, `200`): verify event exists (`404 EVENT_NOT_FOUND`). Verify `caller.role == "admin"` or caller is an `organizer` assigned to `event_id` in `event_staff` (else `403 EVENT_ACCESS_DENIED`). Validate `post_key` stripped length `1..64` (`422 VALIDATION_ERROR`). If `coordinator_account_id` is non-empty, verify account exists (`404 ACCOUNT_NOT_FOUND`) and has `role in ("coordinator", "organizer")` (else `422 VALIDATION_ERROR`). Validate coordinates (`422 VALIDATION_ERROR`). Resolve fallback `post_name` from existing `event_posts` row, matching shift `post_name`, or `post_key` when omitted/`null`. Explicit `null` clears nullable fields (`description`, `assembly_point`, `lat`, `lng`, `maps_query`, `coordinator_account_id`). Upsert atomically inside `_transaction()` under `RLock` and return `{ event_id, post_key, post_name, description, assembly_point, lat, lng, maps_query, embed_url, open_url, coordinator_account_id }`.

### 2. Public Staff Profiles Service and Endpoints

- Implement in `backend/app/v3_maps_profiles/service.py` and expose via `backend/app/routers/v3_maps_profiles.py`:
  - `PATCH /api/v1/staff/me/profile` (`organizer`, `coordinator`, `200`, registered **before** `GET /staff/{account_id}/profile`): resolve caller's account row (`404 ACCOUNT_NOT_FOUND` if missing). Check `payload.model_fields_set` so omitted fields stay unchanged while explicit `null` clears `avatar_url` and `bio`. Validate `display_name` (non-empty stripped, `<= 120` chars if supplied; `null` rejected with `422 VALIDATION_ERROR` since `display_name` is non-null), `avatar_url` via `validate_avatar_url`, and `bio` (`<= 1000` chars). Persist atomically and return full updated `StaffProfile`. Return `403 FORBIDDEN` to `volunteer` and `admin`.
  - `GET /api/v1/staff/{account_id}/profile` (Public, `200`): load account where `role IN ('organizer', 'coordinator')` (missing or `volunteer`/`admin` account -> `404 ACCOUNT_NOT_FOUND`). Load `curated_events` (`[{ event_id, title, status, staff_role, post_key }]`) from `event_staff JOIN events` and deduplicated sorted `curated_posts: string[]` combining non-empty `event_staff.post_key` and `event_posts.post_key` where `coordinator_account_id == account_id`. Return `{ account_id, display_name, role, avatar_url, bio, curated_events, curated_posts }` with strictly zero `email`, `phone`, `password_hash`, or volunteer PII.
- Wire `# V3 W3 Maps & Profiles` block in `backend/app/dependencies.py` and include `v3_maps_profiles.router` in `backend/app/main.py`.

### 3. Tests (`backend/tests/test_v3_w3_maps_profiles.py`)

- **New file to create:** `backend/tests/test_v3_w3_maps_profiles.py` (isolated `tmp_path` SQLite DB, closing repo cleanly) covering:
  - **Maps read & discovery:** public `GET /api/v1/events/evt_default/map` returns `venue` object plus shift-derived `posts` with zero PII; unknown event returns `404 EVENT_NOT_FOUND`.
  - **Post location upsert & RBAC:** `admin` and assigned `organizer` call `PUT /api/v1/events/{id}/posts/{post_key}/location` (`200`), verify generated `embed_url` starts with `https://maps.google.com/maps?q=` and contains `output=embed` (zero API keys), verify persistence on subsequent `GET /map`, and verify explicit `null` clears optional nullable columns. Unassigned `organizer` gets `403 EVENT_ACCESS_DENIED`; `coordinator` and `volunteer` get `403 FORBIDDEN`. Out-of-range `lat`/`lng` (`999`) and half-specified coordinates (`lat` without `lng`) return `422 VALIDATION_ERROR`. Assigning a `volunteer` account as `coordinator_account_id` returns `422 VALIDATION_ERROR`; unknown account returns `404 ACCOUNT_NOT_FOUND`.
  - **Public staff profiles:** public `GET /api/v1/staff/{account_id}/profile` returns `curated_events` and `curated_posts` (including saved `event_posts` assignment) with zero `email`, `phone`, `password_hash`, or volunteer PII. Unknown or `volunteer`/`admin` account returns `404 ACCOUNT_NOT_FOUND`.
  - **Self-service profile edit:** `organizer` (including one NOT assigned to `evt_default`) and `coordinator` update `display_name`, `avatar_url`, and `bio`, leave omitted fields untouched, and clear `avatar_url`/`bio` with explicit `null`. `avatar_url: "javascript:alert(1)"` and `"data:text/html,hi"` return `422 VALIDATION_ERROR`. `volunteer` and `admin` get `403 FORBIDDEN`.
  - **AST purity test:** zero `fastapi`/`starlette` imports in `backend/app/v3_maps_profiles/`; zero `app.repositories` imports in `backend/app/routers/v3_maps_profiles.py`.

### Parallel Decoupling

- `feat/v3-w3-swap-puzzle` owns `backend/app/v3_community/` and `backend/app/routers/v3_community.py` (zero shared tables or services).
- Only `backend/app/dependencies.py` and `backend/app/main.py` are shared additive merge seams (`# V3 W3 Maps & Profiles` vs `# V3 W3 Community`).
- `feat/v3-w3-frontend` calls exact routes and response shapes from `docs/api-contract.md` (`## V3 Platform Endpoints` — Wave 3).

## 4. Targets and Stop-Gates

- **Non-regression floor:** 100% pass across all 12 existing suites (`99 passed`) plus new `test_v3_w3_maps_profiles.py`.
- **PII & unsafe URL leak count:** `0` (`email`, `phone`, `password_hash`, volunteer PII never emitted; `javascript:`/`data:`/`vbscript:` avatar URLs rejected).
- **Stop-gates (mandatory):**
  - If any test in `test_m0_contract.py`, `test_m02_architecture.py`, `test_be3_sqlite.py`, `test_v3_w1_events.py`, or `test_v3_w2_governance.py` fails, stop and report the exact failure instead of weakening existing tests.
  - If a required schema field contradicts `docs/api-contract.md` or `docs/backend-contracts.md`, stop and escalate with the exact mismatch.
  - If any subtask stalls > 30 minutes, stop and escalate with measured options.

## 5. Verification, Negative Tests, and Evidence

Run backend tests from working directory `backend/` (using `.venv/bin/python` on Linux/macOS or `.venv/Scripts/python` on Windows):

1. Targeted suite: `.venv/bin/python -m pytest tests/test_v3_w3_maps_profiles.py -v`
2. Full regression suite: `.venv/bin/python -m pytest -v`
3. Boundary checks (from repo root):
   - `git diff --check`
   - `git diff --name-only main...HEAD` (confirm only `backend/app/v3_maps_profiles/**`, `backend/app/routers/v3_maps_profiles.py`, `backend/tests/test_v3_w3_maps_profiles.py`, `backend/app/dependencies.py`, and `backend/app/main.py` changed)
   - Confirm `backend/data/event.db` is untouched / untracked (`git status --short`).

### Verification Evidence (PR Description / Handoff Summary — Script Output Only)

| Check | Result | Count / Metric | Evidence Command (CWD) |
| :--- | :--- | :--- | :--- |
| `test_v3_w3_maps_profiles.py` | | | `.venv/bin/python -m pytest tests/test_v3_w3_maps_profiles.py -v` (`backend/`) |
| Full backend suite | | | `.venv/bin/python -m pytest -v` (`backend/`) |
| Boundary & whitespace | | | `git diff --check && git diff --name-only main...HEAD` (repo root) |

### Cross-Team Handoff Note

Add a short PR note confirming:
- Exact `event_posts` schema and zero-key `output=embed` URL format;
- Exact `StaffProfile` keys returned by `GET /api/v1/staff/{account_id}/profile` and `PATCH /api/v1/staff/me/profile` (zero PII, zero `password_hash`).

## 6. Don't

- Do NOT edit `frontend/**`, `backend/app/v3_community/**`, `backend/app/routers/v3_community.py`, `backend/app/domain/**`, `backend/app/repositories/**`, `backend/app/services/**`, `backend/app/m2_organizer/**`, `backend/app/m2_live/**`, `backend/app/v3_accounts/**`, `backend/app/v3_events/**`, `backend/app/v3_governance/**`, `backend/app/v3_trainings/**`, `docs/**`, `backend/requirements.txt`, or `start.py`.
- Do NOT require Google Maps API keys or external geocoding HTTP calls.
- Do NOT expose `email`, `phone`, `password_hash`, or volunteer PII on map or staff profile endpoints.
- Do NOT weaken or delete assertions in existing test suites.

## 7. Delivery and Honest Handoff

1. **Pre-handoff checks:** `git diff --check` and `git status --short` (repo root), `.venv/bin/python -m pytest -v` (`backend/`).
2. **Honest reporting:** Paste verbatim command outputs into the verification table; list any unexecuted check under `NOT RUN` with the reason.
3. **Git / PR handoff:** Commit workstreams `0 -> 1 -> 2 -> 3` to `feat/v3-w3-maps-profiles`, push to `origin/feat/v3-w3-maps-profiles`, and open a PR into `main`. **Do not merge your own PR**, even if all checks are green.
