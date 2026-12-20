# Task 19 (Stretch): Volunteer Professional Skills & Organizer Skill Search

> **Hard Guards (read before planning):**
> - **Branch-isolated non-executable docs rule:** This is an **optional stretch branch** (`feat/v5-volunteer-skills`). ALL required updates to `docs/requirements.md`, `docs/ufd.md`, `docs/api-contract.md`, `docs/backend-contracts.md`, and `contracts/openapi.snapshot.json` MUST stay strictly inside branch `feat/v5-volunteer-skills` in the same PR. **Do NOT commit these doc/OpenAPI changes to `main`** before PR review and merge, so `main` stays completely clean if this feature misses the demo freeze.
> - **Privacy & anti-elitism invariant:** Skills are non-PII operational tags (e.g., `first_aid`, `translation`, `it_support`). NEVER expose `email`, `phone`, `age`, or `pii` through skill catalog/update endpoints or `?skill=` search. Keep neutral experience tiers (`newcomer`, `active`, `mentor`) with zero star ratings or leaderboards.
> - **Frozen M0 contract guard:** Do NOT edit `backend/app/domain/`, `backend/app/repositories/port.py`, `backend/app/repositories/in_memory_repo.py`, `backend/tests/test_m0_contract.py`, `backend/tests/test_m02_architecture.py`, `backend/requirements.txt`, or `frontend/package*.json`.
> - **Database & test safety:** Never read, modify, or commit `backend/data/event.db` or `backend/data/uploads/`. Automated tests must use `:memory:` or `tmp_path` SQLite files.

**Repository:** `NELL_DEV` (`git@github.com:stalimeast-debug/NELL_DEV.git`)
**Baseline:** `main` @ `ad4d2d6` (branch from latest `main`; if `feat/v5-final-polish` merges first, rebase cleanly before opening the PR)
**Target Branch:** `feat/v5-volunteer-skills` (optional stretch; independent of Contract 20 `feat/v5-social-links`)
**Status:** This contract specifies future stretch work; it does not mean the work is implemented or tested.
**Owner / Issue:** Stretch item #5 — volunteer self-declared professional skills + organizer/coordinator skill search

Read first: `backend/app/v3_governance/store.py`, `backend/app/v3_governance/schemas.py`, `backend/app/v3_governance/service.py`, `backend/app/routers/v3_governance.py`, `backend/app/routers/volunteers.py`, `frontend/src/shared/types/api.ts`, `frontend/src/shared/api/endpoints.ts`, `frontend/src/features/schedule/MySchedulePage.tsx`, `frontend/src/features/import/VolunteersDirectory.tsx`, `frontend/src/features/governance/DossierPage.tsx`, `docs/requirements.md`, `docs/ufd.md`, `docs/api-contract.md`, `docs/backend-contracts.md`, `scripts/check_contracts.py`.

---

## 1. Responsibility Boundary and Invariants

- **Owned paths (you may edit or create inside `feat/v5-volunteer-skills`):**
  - **Backend (existing):**
    - `backend/app/v3_governance/store.py` (add `volunteer_skills` table + index + CRUD/filter helpers)
    - `backend/app/v3_governance/schemas.py` (add `VolunteerSkillsUpdateRequest`)
    - `backend/app/v3_governance/service.py` (canonical skills catalog, normalization, self-edit, dossier/list/detail enrichment, `?skill=` filtering)
    - `backend/app/routers/v3_governance.py` (add `GET /skills/catalog` and `PUT /volunteer/me/skills`)
    - `backend/app/routers/volunteers.py` (accept optional `?skill=` query param on `GET /volunteers`)
  - **Backend new file to create (explicit):**
    - `backend/tests/test_v5_volunteer_skills.py`
  - **Frontend (existing):**
    - `frontend/src/shared/types/api.ts` (add `SkillCatalogItem`, `VolunteerSkillsResponse`, optional `skills?: string[]` on volunteer/dossier types)
    - `frontend/src/shared/api/endpoints.ts` (add `getSkillsCatalog`, `updateMySkills`, optional `skill` filter param in `listVolunteers`)
    - `frontend/src/features/schedule/MySchedulePage.tsx` (add "My Skills" editor card)
    - `frontend/src/features/import/VolunteersDirectory.tsx` (add Skill filter dropdown/input and render skill badges)
    - `frontend/src/features/governance/DossierPage.tsx` (render volunteer `skills` badges)
  - **Branch-local docs & contract snapshot (updated ONLY in this branch/PR):**
    - `docs/requirements.md`
    - `docs/ufd.md`
    - `docs/api-contract.md`
    - `docs/backend-contracts.md`
    - `contracts/openapi.snapshot.json` (regenerated via `backend/.venv/bin/python scripts/check_contracts.py --update-snapshot`)
- **Untouched / single-owner paths (decision gate required before any edit):**
  - `backend/app/domain/`, `backend/app/repositories/port.py`, `backend/app/repositories/in_memory_repo.py`, `backend/app/repositories/sqlite_repo.py`
  - `backend/app/services/`, `backend/app/v3_events/`, `backend/app/v3_accounts/`, `backend/app/v3_maps_profiles/`, `backend/app/v3_trainings/`, `backend/app/v4_email/`
  - `backend/tests/test_m0_contract.py`, `backend/tests/test_m02_architecture.py`
  - `backend/requirements.txt`, `frontend/package.json`, `frontend/package-lock.json`
  - `frontend/src/features/events/`, `frontend/src/features/auth/`, `frontend/src/features/checkin/`, `frontend/src/features/staff/`, `frontend/src/features/admin/`, `frontend/src/features/trainings/`
  - `frontend/src/styles/`, `frontend/src/app/App.tsx`, `frontend/src/app/routes.tsx`, `start.py`, `README.md`, `data/`, `scripts/`
- **Code and repo invariants:**
  - `backend/app/v3_governance/{schemas,service,store}.py` must remain pure Python stdlib + domain/repo helpers (zero FastAPI/Starlette imports).
  - `backend/app/routers/volunteers.py` and `backend/app/routers/v3_governance.py` must have zero `app.repositories` imports.
  - `scripts/check_contracts.py` passes `5/5 PASS` after regenerating `contracts/openapi.snapshot.json` in this branch.
  - All checks pass with explicit working directories: `backend/.venv/bin/python -m pytest -v` (from `backend/`), `npx tsc --noEmit && npm run build` (from `frontend/`).
  - **No hand-typed metrics:** every test count and timing comes verbatim from command output.
  - Commit in small logical steps (`0 -> 3`), one commit per numbered workstream.
  - **Frozen stack:** Python 3.10+ / FastAPI / stdlib `sqlite3` / React 18 / Vite 5.4 / TypeScript 5.6 / Tailwind CSS 3.4.

### Parallel Decoupling

- This branch is fully independent of Contract 18 (`feat/v5-final-polish`) and Contract 20 (`feat/v5-social-links`) on backend logic.
- Both Contracts 19 and 20 touch `backend/app/v3_governance/{store,schemas,service}.py`, `backend/app/routers/v3_governance.py`, `frontend/src/shared/types/api.ts`, `frontend/src/shared/api/endpoints.ts`, `frontend/src/features/schedule/MySchedulePage.tsx`, `frontend/src/features/governance/DossierPage.tsx`, and the branch-local docs/OpenAPI snapshot. Keep edits cleanly scoped in dedicated sections/functions so merging both branches later is a trivial additive resolution.

## 2. Goal, Grounding, and Settled Decisions

Enable volunteers to declare up to 10 operational skills (from a canonical catalog or normalized custom tags) on their profile, expose those skills as neutral non-PII badges on volunteer dossiers, and let organizers/coordinators filter the event volunteer roster by `?skill=` so roles like First Aid, Translation, or IT Support are easy to staff without leaking personal contact data.

### Baseline / Verified Facts on `main` (`ad4d2d6`)

- `backend/app/v3_governance/service.py` already provides:
  - `get_volunteer_dossier(...)` (line 325)
  - `enrich_volunteers_payload(self, payload: dict[str, Any]) -> dict[str, Any]` (line 573)
  - `enrich_volunteer_detail(self, payload: dict[str, Any]) -> dict[str, Any]` (line 588)
- `backend/app/routers/volunteers.py` routes `GET /api/v1/volunteers` through `schedule_view.list_volunteers(...)` followed by `governance.enrich_volunteers_payload(payload)`, and `GET /api/v1/volunteers/{volunteer_id}` through `governance.enrich_volunteer_detail(payload)`.
- Neither the database nor any endpoint currently stores volunteer professional skills or supports `?skill=` filtering.

### Settled Decisions (Do Not Re-Research)

- **Separate SQLite table (`volunteer_skills`) in `V3GovernanceStore`:** Keyed by `(volunteer_id, skill_key)` with no edit to `StoragePort`, `InMemoryRepository`, or `SQLiteRepository` core tables. This keeps all M0 architecture invariants intact and supports both linked and unlinked volunteer records.
- **No skill ratings, scores, or endorsements:** To preserve anti-elitism rules, skills are flat strings without proficiency stars or rankings.
- **Branch-isolated docs:** `docs/requirements.md`, `docs/ufd.md`, `docs/api-contract.md`, `docs/backend-contracts.md`, and `contracts/openapi.snapshot.json` are updated strictly in this branch so `main` carries zero unused specs if this branch is deferred.

## 3. Ordered Workstreams

Execute in strict order: `0 -> 1 -> 2 -> 3`.

### 0. Backend Storage, Catalog, Validation & Endpoints

- **Schema in `backend/app/v3_governance/store.py` (idempotent inside `_init_schema()`):**
  ```sql
  CREATE TABLE IF NOT EXISTS volunteer_skills (
      volunteer_id TEXT NOT NULL,
      skill_key TEXT NOT NULL,
      label TEXT NOT NULL,
      updated_at TEXT NOT NULL,
      PRIMARY KEY (volunteer_id, skill_key)
  );
  CREATE INDEX IF NOT EXISTS idx_volunteer_skills_key
      ON volunteer_skills(skill_key);
  ```
  Add store methods using `self.lock` / `self.transaction()`:
  - `replace_volunteer_skills_in_tx(volunteer_id: str, skills: list[tuple[str, str]], updated_at: str) -> None`
  - `get_volunteer_skills_map(volunteer_ids: list[str]) -> dict[str, list[str]]` (sorted by `label ASC`, deduplicated)
  - `get_volunteer_skills(volunteer_id: str) -> list[str]`
- **Canonical skills catalog in `backend/app/v3_governance/service.py`:**
  Define `SKILLS_CATALOG` with 10 entries:
  - `first_aid` (`"First Aid"`, group `"Safety"`)
  - `translation` (`"Translation"`, group `"Communication"`)
  - `it_support` (`"IT Support"`, group `"Technical"`)
  - `photography` (`"Photography"`, group `"Media"`)
  - `logistics` (`"Logistics"`, group `"Operations"`)
  - `hospitality` (`"Hospitality"`, group `"Guest Care"`)
  - `driving` (`"Driving"`, group `"Transport"`)
  - `accessibility_support` (`"Accessibility Support"`, group `"Inclusion"`)
  - `crowd_guidance` (`"Crowd Guidance"`, group `"Operations"`)
  - `sound_stage` (`"Sound & Stage"`, group `"Technical"`)
- **Normalization & bounds:**
  - `normalize_skill_key(raw: str) -> str`: strip, lowercase, remove Unicode combining diacritics (including Romanian `ș/ş -> s`, `ț/ţ -> t`, `ă/â -> a`, `î -> i`), collapse whitespace/punctuation to `_`, strip leading/trailing `_`.
  - Max `10` distinct skills per volunteer.
  - Each skill label length: `2..40` characters after trimming; reject blank, control chars, or `len > 40` with `422 VALIDATION_ERROR`.
  - Deduplicate by `skill_key`, preserving first label (or canonical catalog label if `skill_key` matches `SKILLS_CATALOG`).
- **New request schema in `backend/app/v3_governance/schemas.py`:**
  - `VolunteerSkillsUpdateRequest(BaseModel)`: `skills: list[str]`.
- **New endpoints in `backend/app/routers/v3_governance.py`:**
  - `GET /api/v1/skills/catalog` (public or authenticated — no auth required): returns `{ "items": [{ "key": str, "label": str, "group": str }] }`.
  - `PUT /api/v1/volunteer/me/skills` (`volunteer` role only via `require_v3_roles("volunteer")`): resolves caller's volunteer row in active event (`404 NOT_FOUND` if missing), replaces skills transactionally, returns `{ "volunteer_id": str, "skills": list[str] }`. Returns `403 FORBIDDEN` for `admin`, `organizer`, `coordinator`, and `401 UNAUTHORIZED` when unauthenticated. Returns `422 VALIDATION_ERROR` on `> 10` skills or invalid length/characters.
- **Extend existing volunteer & dossier endpoints:**
  - `backend/app/routers/volunteers.py` (`GET /api/v1/volunteers`): add optional `skill: Optional[str] = Query(default=None)` and pass it into `governance.enrich_volunteers_payload(payload, skill_filter=skill)`.
  - `V3GovernanceService.enrich_volunteers_payload(self, payload: dict[str, Any], *, skill_filter: Optional[str] = None) -> dict[str, Any]`:
    - Attach `skills: list[str]` (empty list `[]` if none) to every item.
    - When `skill_filter` is non-empty after normalization: filter `items` strictly by exact normalized key or label match (SQL/wildcard-safe — `"%"` or `"_"` yields `total == 0, items == []`), and update `payload["total"] = len(filtered_items)`.
    - Do NOT modify or add any PII fields.
  - `V3GovernanceService.enrich_volunteer_detail(self, payload: dict[str, Any]) -> dict[str, Any]`: attach `skills: list[str]`.
  - `V3GovernanceService.get_volunteer_dossier(...)`: attach `skills: list[str]` (aggregated across linked volunteer rows for the account, sorted, deduplicated) across `self`, `organizer`, `admin`, and `peer` scopes (skills are non-PII).

### 1. Frontend Types, API Client & UI Integration

- **`frontend/src/shared/types/api.ts`:**
  - Add `SkillCatalogItem` (`key`, `label`, `group`), `SkillsCatalogResponse` (`items`), `VolunteerSkillsResponse` (`volunteer_id`, `skills`).
  - Add optional `skills?: string[]` to `VolunteerSummary`, `VolunteerDetail`, and `VolunteerDossier`.
- **`frontend/src/shared/api/endpoints.ts`:**
  - Add `getSkillsCatalog()` (`GET /api/v1/skills/catalog`).
  - Add `updateMySkills(skills: string[])` (`PUT /api/v1/volunteer/me/skills`).
  - Add optional `skill?: string` query param to `listVolunteers(...)`.
- **`frontend/src/features/schedule/MySchedulePage.tsx`:**
  - Add a compact `"My Skills"` card (Nordic Spruce `Card variant="operate"`, zero emojis, zero nested cards): load catalog + current volunteer skills, toggle preset chips (`min-h-[44px]` touch target on mobile), allow adding custom skill tag (`2–40` chars, counter `X / 10`), and save via `updateMySkills`. Show inline validation/error via `ErrorBanner` and success toast.
- **`frontend/src/features/import/VolunteersDirectory.tsx`:**
  - Add a `"Skill"` filter (`<SelectField>` listing `All skills` + `SKILLS_CATALOG` items + custom typed filter fallback or clean search input) wired to `listVolunteers({ ..., skill })`.
  - Render up to 4 skill badges per volunteer row/card (plus `+N` overflow badge if more than 4).
- **`frontend/src/features/governance/DossierPage.tsx`:**
  - Render the volunteer's `skills` badges inside the profile summary section when `dossier.skills && dossier.skills.length > 0` (neutral styling, zero ratings or stars).
- Preserve sterile `/checkin*` (zero changes), `0px` horizontal overflow at `360px`, `768px`, and `1280px`, and `lucide-react` `strokeWidth={1.75}`.

### 2. Branch-Local Docs, UFD & Contract Sync (NEVER push to `main` outside this PR)

Update strictly inside branch `feat/v5-volunteer-skills`:
- **`docs/requirements.md`:** Add `FR-V5-SKILLS-01` (catalog & self-management, max 10, normalization), `FR-V5-SKILLS-02` (organizer/coordinator `?skill=` filter & dossier badges), and `NFR-V5-SKILLS-01` (non-PII, anti-elitism, zero ratings).
- **`docs/ufd.md`:** Add the Volunteer Skills & Organizer Skill Search user flow (including branches for invalid skill length, >10 limit, empty filter match, and `403` for non-volunteer edit attempts).
- **`docs/api-contract.md`:** Document `GET /api/v1/skills/catalog`, `PUT /api/v1/volunteer/me/skills`, optional `?skill=` query param on `GET /api/v1/volunteers`, and `skills: string[]` field on volunteer/dossier payloads.
- **`docs/backend-contracts.md`:** Document `volunteer_skills` table in `V3GovernanceStore`, `SKILLS_CATALOG`, `normalize_skill_key`, and updated `V3GovernanceService` signatures.
- **OpenAPI snapshot:** Run from repo root:
  ```bash
  backend/.venv/bin/python scripts/check_contracts.py --update-snapshot
  backend/.venv/bin/python scripts/check_contracts.py
  ```
  Confirm `5/5 PASS`.

### 3. Tests (`backend/tests/test_v5_volunteer_skills.py`)

- **New file to create:** `backend/tests/test_v5_volunteer_skills.py` covering:
  1. `GET /api/v1/skills/catalog` returns 10 canonical items without requiring auth.
  2. `PUT /api/v1/volunteer/me/skills` saves preset + Romanian-diacritic custom skills, normalizes/deduplicates, returns sorted list, persists across SQLite repository close/reopen.
  3. `GET /api/v1/volunteers?skill=first_aid` and `?skill=First%20Aid` match accurately and set `total` to filtered count.
  4. `GET /api/v1/volunteers/{id}` and `GET /api/v1/volunteers/{id}/dossier` expose `skills: string[]` across allowed scopes without leaking PII.
  5. **Negative & security tests:**
     - Unauthenticated `PUT /api/v1/volunteer/me/skills` -> `401`.
     - `organizer`, `coordinator`, `admin` calling `PUT /api/v1/volunteer/me/skills` -> `403`.
     - `11` skills, empty label `""`, single-char `"a"`, or `41`-char label -> `422 VALIDATION_ERROR`.
     - `GET /api/v1/volunteers?skill=%` and `?skill=_` return `total == 0, items == []` (no wildcard bypass).
     - Coordinator response on `GET /api/v1/volunteers?skill=first_aid` physically omits `"pii"` key and contains no email/phone.

## 4. Targets and Stop-Gates

- **Quantitative targets & non-regression floor:**
  - `scripts/check_contracts.py`: `5/5 PASS` inside `feat/v5-volunteer-skills`.
  - `pytest -v`: `100%` pass (all existing suites + `test_v5_volunteer_skills.py`).
  - `npx tsc --noEmit && npm run build`: `0` errors, `0` warnings.
  - PII leak count: `0` across coordinator/volunteer/peer/public responses.
- **Stop-gates (mandatory):**
  - If adding `?skill=` filtering changes `total` semantics in any existing `test_m0_contract.py` or `test_m02_architecture.py` assertion when `skill` is omitted, **stop and report** before altering frozen tests.
  - If any branch-local doc change conflicts with frozen M0 invariants (`domain/`, `StoragePort`, `InMemoryRepository`), **stop at a decision gate**.
  - If any subtask stalls for > 30 minutes, stop and escalate with measured options.

## 5. Verification, Negative Tests, and Evidence

1. **Targeted & full backend tests (from `backend/`):**
   - `backend/.venv/bin/python -m pytest tests/test_v5_volunteer_skills.py -v`
   - `backend/.venv/bin/python -m pytest -v`
2. **Contract conformance (from repo root):**
   - `backend/.venv/bin/python scripts/check_contracts.py` -> `5/5 PASS`
3. **Frontend typecheck & build (from `frontend/`):**
   - `npx tsc --noEmit && npm run build` -> `0` errors, `0` warnings
4. **Live smoke check (isolated temp DB):**
   - Sign in as demo volunteer -> save 3 skills on `/my-schedule` -> reload -> verify persistence.
   - Sign in as organizer -> filter `/import` Volunteers Directory by skill -> verify matching row + skill badge + dossier badge.
   - Sign in as coordinator -> confirm `GET /api/v1/volunteers?skill=...` omits `"pii"`.

### Verification Evidence (PR Description / Handoff Summary — Script Output Only)

| Check / Suite | Result | Count / Metric | Evidence Command (CWD) |
| :--- | :--- | :--- | :--- |
| `test_v5_volunteer_skills.py` | | | `backend/.venv/bin/python -m pytest tests/test_v5_volunteer_skills.py -v` (`backend/`) |
| Full backend `pytest` | | | `backend/.venv/bin/python -m pytest -v` (`backend/`) |
| Contract suite (`5/5`) | | | `backend/.venv/bin/python scripts/check_contracts.py` (repo root) |
| Frontend `tsc` + `vite build` | | | `npx tsc --noEmit && npm run build` (`frontend/`) |
| Branch docs & OpenAPI diff check | | | `git diff --stat main...HEAD -- docs/ contracts/` (repo root) |

## 6. Don't

- Do NOT push `docs/requirements.md`, `docs/ufd.md`, `docs/api-contract.md`, `docs/backend-contracts.md`, or `contracts/openapi.snapshot.json` edits directly to `main` — keep them exclusively inside `feat/v5-volunteer-skills`.
- Do NOT add proficiency stars, skill scores, rankings, or endorsements.
- Do NOT touch `backend/app/domain/`, `backend/app/repositories/port.py`, `backend/app/repositories/in_memory_repo.py`, `backend/app/repositories/sqlite_repo.py`, or `backend/tests/test_m0_contract.py`.
- Do NOT add new pip or npm dependencies.
- Do NOT leak PII through `?skill=` queries or volunteer dossier endpoints.
- Do NOT commit `.agents/`, `qa_verification/`, or `backend/data/event.db`.

## 7. Delivery and Honest Handoff

1. **Pre-handoff checks:**
   - From repo root: `git diff --check`, `git status --short`, `git diff --name-only main...HEAD`, `backend/.venv/bin/python scripts/check_contracts.py`.
   - From `backend/`: `backend/.venv/bin/python -m pytest -v`.
   - From `frontend/`: `npx tsc --noEmit && npm run build`.
2. **Honest reporting:** Paste verbatim command outputs into the PR description table; list any unexecuted check under `NOT RUN` with the reason.
3. **Git / PR handoff:** Commit logical steps (`0 -> 3`) on branch `feat/v5-volunteer-skills`, push, and open a PR into `main` marked optional/stretch. **Do not merge your own PR**, even if all checks are green.
