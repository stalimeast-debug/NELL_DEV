# Task 20 (Stretch): Social Media Links for Events, Staff, Admins, and Volunteers

> **Hard Guards (read before planning):**
> - **Branch-isolated non-executable docs rule:** This is an **optional stretch branch** (`feat/v5-social-links`). ALL required updates to `docs/requirements.md`, `docs/ufd.md`, `docs/api-contract.md`, `docs/backend-contracts.md`, and `contracts/openapi.snapshot.json` MUST stay strictly inside branch `feat/v5-social-links` in the same PR. **Do NOT commit these doc/OpenAPI changes to `main`** before PR review and merge, so `main` stays completely clean if this feature misses the demo freeze.
> - **URL & XSS security guard:** Accept ONLY allowlisted keys (`website`, `instagram`, `facebook`, `linkedin`, `telegram`) and strictly `https://` URLs with a non-empty hostname (`<= 300` chars). Reject `http://`, `javascript:`, `data:`, embedded whitespace/control characters, and unknown keys with `422 VALIDATION_ERROR`. Render all links with `target="_blank" rel="noopener noreferrer"` after re-verifying `https://` client-side.
> - **Volunteer PII / privacy guard:** Volunteer social links are personal data. NEVER expose volunteer `social_links` on `/api/v1/public/schedule`, NEVER expose them to `coordinator` on `/api/v1/volunteers` or `/api/v1/shifts`, and expose them on `/api/v1/volunteers/{volunteer_id}/dossier` ONLY when `scope in ("self", "organizer", "admin")` (strictly omit the key for `"peer"`).
> - **Frozen M0 contract guard:** Do NOT edit `backend/app/domain/`, `backend/app/repositories/port.py`, `backend/app/repositories/in_memory_repo.py`, `backend/app/repositories/sqlite_repo.py`, `backend/tests/test_m0_contract.py`, `backend/tests/test_m02_architecture.py`, `backend/requirements.txt`, or `frontend/package*.json`.
> - **Database & test safety:** Never read, modify, or commit `backend/data/event.db` or `backend/data/uploads/`. Automated tests must use `:memory:` or `tmp_path` SQLite files.

**Repository:** `NELL_DEV` (`git@github.com:stalimeast-debug/NELL_DEV.git`)
**Baseline:** `main` @ `ad4d2d6` (branch from latest `main`; if `feat/v5-final-polish` merges first, rebase cleanly before opening the PR)
**Target Branch:** `feat/v5-social-links` (optional stretch; independent of Contract 19 `feat/v5-volunteer-skills`)
**Status:** This contract specifies future stretch work; it does not mean the work is implemented or tested.
**Owner / Issue:** Stretch item #6 — validated `https://` social links for events, organizers, coordinators, admins, and volunteers

Read first: `backend/app/v3_maps_profiles/schemas.py`, `backend/app/v3_maps_profiles/store.py`, `backend/app/v3_maps_profiles/service.py`, `backend/app/routers/v3_maps_profiles.py`, `backend/app/v3_events/schemas.py`, `backend/app/v3_events/store.py`, `backend/app/v3_events/service.py`, `backend/app/v3_accounts/schemas.py`, `backend/app/v3_accounts/store.py`, `backend/app/v3_accounts/service.py`, `backend/app/v3_governance/store.py`, `backend/app/v3_governance/schemas.py`, `backend/app/v3_governance/service.py`, `backend/app/routers/v3_governance.py`, `frontend/src/shared/types/api.ts`, `frontend/src/shared/api/endpoints.ts`, `frontend/src/shared/ui/index.ts`, `frontend/src/features/events/EventEditorModal.tsx`, `frontend/src/features/events/EventDetailPage.tsx`, `frontend/src/features/events/EventsCatalogPage.tsx`, `frontend/src/features/staff/EditMyProfileModal.tsx`, `frontend/src/features/staff/StaffProfilePage.tsx`, `frontend/src/features/admin/AccountCrudModal.tsx`, `frontend/src/features/schedule/MySchedulePage.tsx`, `frontend/src/features/governance/DossierPage.tsx`, `scripts/check_contracts.py`.

---

## 1. Responsibility Boundary and Invariants

- **Owned paths (you may edit or create inside `feat/v5-social-links`):**
  - **Backend new files to create (explicit):**
    - `backend/app/v3_maps_profiles/social_links.py` (pure Python stdlib `urllib.parse` validator/serializer; zero FastAPI/Starlette imports)
    - `backend/tests/test_v5_social_links.py`
  - **Backend (existing):**
    - `backend/app/v3_events/schemas.py`, `backend/app/v3_events/store.py`, `backend/app/v3_events/service.py`
    - `backend/app/v3_accounts/schemas.py`, `backend/app/v3_accounts/store.py`, `backend/app/v3_accounts/service.py`
    - `backend/app/v3_maps_profiles/schemas.py`, `backend/app/v3_maps_profiles/store.py`, `backend/app/v3_maps_profiles/service.py`
    - `backend/app/routers/v3_maps_profiles.py` (allow `admin` alongside `organizer` and `coordinator` on `PATCH /staff/me/profile`)
    - `backend/app/v3_governance/schemas.py`, `backend/app/v3_governance/store.py`, `backend/app/v3_governance/service.py`
    - `backend/app/routers/v3_governance.py` (add `PUT /volunteer/me/social-links`)
  - **Frontend new file to create (explicit):**
    - `frontend/src/shared/ui/SocialLinksRow.tsx` (exports `SocialLinksRow`, `SocialLinksEditor`, `isSafeSocialUrl`)
  - **Frontend (existing):**
    - `frontend/src/shared/ui/index.ts` (export `SocialLinksRow`, `SocialLinksEditor`, `isSafeSocialUrl`)
    - `frontend/src/shared/types/api.ts` (add `SocialLinkKey`, `SocialLinks`, optional `social_links?: SocialLinks` on Event/Account/StaffProfile/Dossier types)
    - `frontend/src/shared/api/endpoints.ts` (add `updateMySocialLinks`, pass `social_links` in event/account/staff payloads)
    - `frontend/src/features/events/EventEditorModal.tsx`
    - `frontend/src/features/events/EventDetailPage.tsx`
    - `frontend/src/features/events/EventsCatalogPage.tsx` (optional subtle social link count/indicator)
    - `frontend/src/features/staff/EditMyProfileModal.tsx`
    - `frontend/src/features/staff/StaffProfilePage.tsx`
    - `frontend/src/features/admin/AccountCrudModal.tsx`
    - `frontend/src/features/schedule/MySchedulePage.tsx`
    - `frontend/src/features/governance/DossierPage.tsx`
  - **Branch-local docs & contract snapshot (updated ONLY in this branch/PR):**
    - `docs/requirements.md`
    - `docs/ufd.md`
    - `docs/api-contract.md`
    - `docs/backend-contracts.md`
    - `contracts/openapi.snapshot.json` (regenerated via `backend/.venv/bin/python scripts/check_contracts.py --update-snapshot`)
- **Untouched / single-owner paths (decision gate required before any edit):**
  - `backend/app/domain/`, `backend/app/repositories/port.py`, `backend/app/repositories/in_memory_repo.py`, `backend/app/repositories/sqlite_repo.py`
  - `backend/app/services/`, `backend/app/routers/volunteers.py`, `backend/app/routers/schedule.py`, `backend/app/routers/shifts.py`, `backend/app/v3_trainings/`, `backend/app/v4_email/`
  - `backend/tests/test_m0_contract.py`, `backend/tests/test_m02_architecture.py`
  - `backend/requirements.txt`, `frontend/package.json`, `frontend/package-lock.json`
  - `frontend/src/features/auth/`, `frontend/src/features/checkin/`, `frontend/src/features/import/`, `frontend/src/features/trainings/`
  - `frontend/src/styles/`, `frontend/src/app/App.tsx`, `frontend/src/app/routes.tsx`, `start.py`, `README.md`, `data/`, `scripts/`
- **Code and repo invariants:**
  - Pure Python stdlib in `backend/app/v3_maps_profiles/social_links.py` and all `*/{store,service,schemas}.py` modules (zero FastAPI/Starlette imports).
  - Zero `app.repositories` imports in `backend/app/routers/`.
  - `scripts/check_contracts.py` passes `5/5 PASS` after regenerating `contracts/openapi.snapshot.json` inside this branch.
  - All checks pass with explicit working directories: `backend/.venv/bin/python -m pytest -v` (from `backend/`), `npx tsc --noEmit && npm run build` (from `frontend/`).
  - **No hand-typed metrics:** every test count and timing comes verbatim from command output.
  - Commit in small logical steps (`0 -> 4`), one commit per numbered workstream.
  - **Frozen stack:** Python 3.10+ / FastAPI / stdlib `sqlite3` / React 18 / Vite 5.4 / TypeScript 5.6 / Tailwind CSS 3.4.

### Parallel Decoupling

- Independent of Contract 18 (`feat/v5-final-polish`) and Contract 19 (`feat/v5-volunteer-skills`). Keep edits cleanly additive in shared files (`v3_governance/{store,schemas,service}.py`, `routers/v3_governance.py`, `shared/types/api.ts`, `shared/api/endpoints.ts`, `MySchedulePage.tsx`, `DossierPage.tsx`, docs/OpenAPI snapshot) to minimize merge friction if both stretch branches land.

## 2. Goal, Grounding, and Settled Decisions

Add validated, allowlisted `https://` social media links (`website`, `instagram`, `facebook`, `linkedin`, `telegram`) for events (public), staff/admins (public on staff profile), and volunteers (private — visible only to self, assigned organizer, and admin) with zero XSS risk and zero PII leakage.

### Baseline / Verified Facts on `main` (`ad4d2d6`)

- `backend/app/v3_events/store.py` (line 106) and `backend/app/v3_accounts/store.py` (line 137) already implement idempotent `_ensure_column(table, column, ddl)`.
- `backend/app/v3_maps_profiles/store.py` strictly selects non-PII columns (`id`, `display_name`, `role`, `avatar_url`, `bio`).
- `PATCH /api/v1/staff/me/profile` in `backend/app/routers/v3_maps_profiles.py` (line 42) currently allows only `"organizer"` and `"coordinator"` — it must be expanded to include `ADMIN_ROLE_VALUE` so admins can update their own social links.
- No social links column or table exists yet for events, accounts, or volunteers.

### Settled Decisions (Do Not Re-Research)

- **Shared validator module (`backend/app/v3_maps_profiles/social_links.py`):** One source of truth for key allowlist, URL scheme/host checks, and JSON parsing across events, accounts, staff profiles, and volunteers.
- **Separate `volunteer_social_links` table in `V3GovernanceStore`:** Supports both linked and unlinked volunteer records without modifying `StoragePort`, `InMemoryRepository`, or core `volunteers` schema.
- **Volunteer social links are PII:** Public `/schedule`, coordinator views, and peer volunteer dossiers must omit the `"social_links"` key completely (not `null` or `{}`).
- **Branch-isolated docs:** `docs/requirements.md`, `docs/ufd.md`, `docs/api-contract.md`, `docs/backend-contracts.md`, and `contracts/openapi.snapshot.json` are updated strictly in this branch so `main` stays clean if this branch is deferred.

## 3. Ordered Workstreams

Execute in strict order: `0 -> 1 -> 2 -> 3 -> 4`.

### 0. Shared Validator Module

- **New file to create:** `backend/app/v3_maps_profiles/social_links.py` (stdlib `json`, `urllib.parse`, `typing` only):
  - `ALLOWED_SOCIAL_KEYS: frozenset[str] = frozenset({"website", "instagram", "facebook", "linkedin", "telegram"})`
  - `MAX_SOCIAL_URL_LEN = 300`
  - `validate_social_links(raw: Optional[dict[str, Any]]) -> dict[str, str]`:
    - `None` or `{}` -> `{}`.
    - Reject unknown keys (not in `ALLOWED_SOCIAL_KEYS`) with `ValueError`.
    - For each `(key, value)`: if value is `None` or blank after `.strip()`, omit it (allows clearing a link); otherwise require `len(url) <= 300`, no ASCII control chars or whitespace, `urlparse(url).scheme.lower() == "https"`, and non-empty `urlparse(url).netloc` (no bare `"https://"`).
    - Return canonical dict sorted by key.
  - `parse_social_links_json(raw: Optional[str]) -> dict[str, str]`: safely parses JSON, returns `{}` on invalid JSON, keeps only allowlisted keys with `https://` strings.

### 1. Backend Schema, Services & Endpoints

- **Events (`backend/app/v3_events/{schemas,store,service}.py`):**
  - `_ensure_column("events", "social_links_json", "TEXT NOT NULL DEFAULT '{}'")` in `_init_schema()`.
  - Add optional `social_links: Optional[dict[str, Optional[str]]] = None` with Pydantic validator delegating to `validate_social_links` on `EventCreateRequest` and `EventUpdateRequest` (explicit `null` clears).
  - Include `social_links: dict[str, str]` in event summary and detail payloads (events are public non-PII).
- **Accounts (`backend/app/v3_accounts/{schemas,store,service}.py`):**
  - `_ensure_column("accounts", "social_links_json", "TEXT NOT NULL DEFAULT '{}'")` in `_init_schema()`.
  - Add optional `social_links: Optional[dict[str, Optional[str]]] = None` on `AccountCreateRequest` and `AccountUpdateRequest` (works for `admin`, `organizer`, `coordinator`, and `volunteer` accounts).
  - Return `social_links: dict[str, str]` in `_row_to_account_dict` (admin account management responses).
- **Staff & Admin Profiles (`backend/app/v3_maps_profiles/{schemas,store,service}.py`, `backend/app/routers/v3_maps_profiles.py`):**
  - Add optional `social_links: Optional[dict[str, Optional[str]]] = None` on `StaffProfileUpdateRequest`.
  - Allow `"social_links_json"` updates in `V3MapsProfilesStore` and return `social_links: dict[str, str]` in `GET /api/v1/staff/{account_id}/profile` (only for `admin`, `organizer`, `coordinator` accounts — never expose volunteer social links via this endpoint).
  - Expand `PATCH /api/v1/staff/me/profile` role guard to `require_v3_roles(ADMIN_ROLE_VALUE, "organizer", "coordinator")`.
- **Volunteers (`backend/app/v3_governance/{schemas,store,service}.py`, `backend/app/routers/v3_governance.py`):**
  - Add idempotent table in `V3GovernanceStore._init_schema()`:
    ```sql
    CREATE TABLE IF NOT EXISTS volunteer_social_links (
        volunteer_id TEXT PRIMARY KEY,
        social_links_json TEXT NOT NULL DEFAULT '{}',
        updated_at TEXT NOT NULL
    );
    ```
  - Add `VolunteerSocialLinksUpdateRequest(BaseModel)` with `social_links: dict[str, Optional[str]]`.
  - Add `PUT /api/v1/volunteer/me/social-links` (`require_v3_roles("volunteer")`): validates via `validate_social_links` (`422 VALIDATION_ERROR` on invalid URL/key), resolves caller's volunteer row in active event (`404 NOT_FOUND` if missing), persists transactionally, returns `{ "volunteer_id": str, "social_links": dict[str, str] }`.
  - In `V3GovernanceService.get_volunteer_dossier(...)`: include `"social_links": dict[str, str]` **strictly when `scope in ("self", "organizer", "admin")`**. For `scope == "peer"`, omit the `"social_links"` key completely.
  - Keep `/api/v1/public/schedule`, `/api/v1/volunteers` (coordinator), and `/api/v1/shifts` free of volunteer `social_links`.

### 2. Frontend Shared Component, Types & UI Wiring

- **New file to create:** `frontend/src/shared/ui/SocialLinksRow.tsx` (exported from `frontend/src/shared/ui/index.ts`):
  - `isSafeSocialUrl(raw: string): boolean`: checks `raw.startsWith("https://")` and valid `new URL(raw).hostname`.
  - `SocialLinksRow`: renders compact external link pills (`lucide-react` icons with `strokeWidth={1.75}` — `Globe`, `ExternalLink`, `Send`, `Briefcase`, `Share2`; zero emojis) with `target="_blank" rel="noopener noreferrer"`; skips any unsafe URL.
  - `SocialLinksEditor`: controlled fieldset for the 5 allowlisted keys (`website`, `instagram`, `facebook`, `linkedin`, `telegram`) with `https://` placeholders and inline validation messaging.
- **`frontend/src/shared/types/api.ts` & `frontend/src/shared/api/endpoints.ts`:**
  - Add `SocialLinkKey`, `SocialLinks = Partial<Record<SocialLinkKey, string>>`, optional `social_links?: SocialLinks` on Event/Account/StaffProfile/Dossier payloads, and `updateMySocialLinks(social_links: SocialLinks)`.
- **Wire UI surfaces (Nordic Spruce tokens, `0px` horizontal overflow at `360px`, `768px`, `1280px`):**
  - `EventEditorModal.tsx`: add `SocialLinksEditor` section for event links.
  - `EventDetailPage.tsx`: render `SocialLinksRow` when `event.social_links` has entries.
  - `EventsCatalogPage.tsx`: optional subtle non-overflowing link count label on event cards that define links.
  - `EditMyProfileModal.tsx` & `StaffProfilePage.tsx`: edit and display staff/admin `social_links` (ensure admins viewing their own profile can edit too).
  - `AccountCrudModal.tsx`: add collapsible/clean `SocialLinksEditor` for admin account CRUD across all roles.
  - `MySchedulePage.tsx`: add private `"My Social Links"` editor card calling `updateMySocialLinks`, noting clearly that links are visible only to you, your event organizers, and platform admins.
  - `DossierPage.tsx`: render `SocialLinksRow` strictly when `dossier.social_links` is present (never renders for peer scope).

### 3. Branch-Local Docs, UFD & Contract Sync (NEVER push to `main` outside this PR)

Update strictly inside branch `feat/v5-social-links`:
- **`docs/requirements.md`:** Add `FR-V5-SOCIAL-01` (events/staff/admin/volunteer links & allowlist), `NFR-V5-SOCIAL-01` (`https://`-only XSS prevention), and `NFR-V5-SOCIAL-02` (volunteer social links PII gating).
- **`docs/ufd.md`:** Document Event/Staff social link editing and private Volunteer social link visibility rules.
- **`docs/api-contract.md`:** Document `social_links` on Events, Accounts, Staff Profiles, Dossier (scoped), expanded `PATCH /api/v1/staff/me/profile` roles (`admin`), and `PUT /api/v1/volunteer/me/social-links`.
- **`docs/backend-contracts.md`:** Document `social_links.py`, `social_links_json` columns on `events`/`accounts`, and `volunteer_social_links` table.
- **OpenAPI snapshot:** Run from repo root:
  ```bash
  backend/.venv/bin/python scripts/check_contracts.py --update-snapshot
  backend/.venv/bin/python scripts/check_contracts.py
  ```
  Confirm `5/5 PASS`.

### 4. Tests (`backend/tests/test_v5_social_links.py`)

- **New file to create:** `backend/tests/test_v5_social_links.py` covering:
  1. Event create/update/get persists `social_links` across SQLite close/reopen; empty string clears a single key.
  2. Admin account CRUD stores/updates `social_links` across `admin`, `organizer`, `coordinator`, and `volunteer` accounts.
  3. `PATCH /api/v1/staff/me/profile` works for `admin`, `organizer`, and `coordinator`, and `GET /api/v1/staff/{id}/profile` exposes them publicly.
  4. `PUT /api/v1/volunteer/me/social-links` saves valid links for volunteers and persists across reopen.
  5. Dossier scoping: `social_links` present for `self`, `organizer`, and `admin`; `"social_links"` key completely **absent** for `peer`.
  6. **Negative & security tests:**
     - `javascript:alert(1)`, `http://example.com`, `data:text/html,hi`, `https://`, whitespace inside URL, URL length `301`, and unknown key `"tiktok"` -> all return `422 VALIDATION_ERROR`.
     - Volunteer calling `PATCH /api/v1/staff/me/profile` -> `403`; organizer calling `PUT /api/v1/volunteer/me/social-links` -> `403`.
     - `GET /api/v1/public/schedule` and coordinator `GET /api/v1/volunteers` contain `0` occurrences of volunteer social link URLs.
     - `GET /api/v1/staff/{volunteer_account_id}/profile` does not leak volunteer social links.

## 4. Targets and Stop-Gates

- **Quantitative targets & non-regression floor:**
  - `scripts/check_contracts.py`: `5/5 PASS` inside `feat/v5-social-links`.
  - `pytest -v`: `100%` pass (all existing suites + `test_v5_social_links.py`).
  - `npx tsc --noEmit && npm run build`: `0` errors, `0` warnings.
  - Unsafe URL acceptance rate: `0` (all non-`https://` / invalid-host / unknown-key inputs rejected with `422`).
  - Volunteer social link leak count on public/coordinator/peer endpoints: `0`.
- **Stop-gates (mandatory):**
  - If existing `test_v3_w3_maps_profiles.py` asserts that `admin` receives `403` on `PATCH /api/v1/staff/me/profile`, **stop and report the exact assertion** before modifying the test.
  - If any branch-local change touches frozen M0 invariants (`domain/`, `StoragePort`, `InMemoryRepository`), **stop at a decision gate**.
  - If any subtask stalls for > 30 minutes, stop and escalate with measured options.

## 5. Verification, Negative Tests, and Evidence

1. **Targeted & full backend tests (from `backend/`):**
   - `backend/.venv/bin/python -m pytest tests/test_v5_social_links.py -v`
   - `backend/.venv/bin/python -m pytest -v`
2. **Contract conformance (from repo root):**
   - `backend/.venv/bin/python scripts/check_contracts.py` -> `5/5 PASS`
3. **Frontend typecheck & build (from `frontend/`):**
   - `npx tsc --noEmit && npm run build` -> `0` errors, `0` warnings
4. **Live smoke check (isolated temp DB):**
   - Save event social links -> visible on `/events/evt_default` with `rel="noopener noreferrer"`.
   - Save staff/admin profile links -> visible on `/staff/:accountId`.
   - Save volunteer social links on `/my-schedule` -> visible on own dossier, absent on `/schedule` and peer dossier.

### Verification Evidence (PR Description / Handoff Summary — Script Output Only)

| Check / Suite | Result | Count / Metric | Evidence Command (CWD) |
| :--- | :--- | :--- | :--- |
| `test_v5_social_links.py` | | | `backend/.venv/bin/python -m pytest tests/test_v5_social_links.py -v` (`backend/`) |
| Full backend `pytest` | | | `backend/.venv/bin/python -m pytest -v` (`backend/`) |
| Contract suite (`5/5`) | | | `backend/.venv/bin/python scripts/check_contracts.py` (repo root) |
| Frontend `tsc` + `vite build` | | | `npx tsc --noEmit && npm run build` (`frontend/`) |
| Branch docs & OpenAPI diff check | | | `git diff --stat main...HEAD -- docs/ contracts/` (repo root) |

## 6. Don't

- Do NOT push `docs/requirements.md`, `docs/ufd.md`, `docs/api-contract.md`, `docs/backend-contracts.md`, or `contracts/openapi.snapshot.json` edits directly to `main` — keep them exclusively inside `feat/v5-social-links`.
- Do NOT accept `http://`, `javascript:`, `data:`, or arbitrary unknown social keys.
- Do NOT expose volunteer `social_links` on `/api/v1/public/schedule`, coordinator endpoints, `/api/v1/staff/{id}/profile`, or peer dossiers.
- Do NOT touch `backend/app/domain/`, `backend/app/repositories/port.py`, `backend/app/repositories/in_memory_repo.py`, `backend/app/repositories/sqlite_repo.py`, or `backend/tests/test_m0_contract.py`.
- Do NOT add new pip or npm dependencies.
- Do NOT commit `.agents/`, `qa_verification/`, or `backend/data/event.db`.

## 7. Delivery and Honest Handoff

1. **Pre-handoff checks:**
   - From repo root: `git diff --check`, `git status --short`, `git diff --name-only main...HEAD`, `backend/.venv/bin/python scripts/check_contracts.py`.
   - From `backend/`: `backend/.venv/bin/python -m pytest -v`.
   - From `frontend/`: `npx tsc --noEmit && npm run build`.
2. **Honest reporting:** Paste verbatim command outputs into the PR description table; list any unexecuted check under `NOT RUN` with the reason.
3. **Git / PR handoff:** Commit logical steps (`0 -> 4`) on branch `feat/v5-social-links`, push, and open a PR into `main` marked optional/stretch. **Do not merge your own PR**, even if all checks are green.
