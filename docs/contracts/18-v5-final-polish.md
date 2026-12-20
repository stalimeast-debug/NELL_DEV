# Task 18: V5 Final Polish (Categories, Per-Category Covers, Bee Mascot, Login Centering, Storage Notice, Expanded Starter Training)

> **Hard Guards (read before planning):**
> - **Zero DB schema migrations & zero API/OpenAPI changes:** Do NOT alter any SQLite table schema, HTTP route, request/response field, or `contracts/openapi.snapshot.json`. `scripts/check_contracts.py` must stay `5/5 PASS` without regenerating snapshots.
> - **Responsibility boundary:** Work strictly on branch `feat/v5-final-polish`. Do NOT touch `docs/requirements.md`, `docs/ufd.md`, `docs/api-contract.md`, `docs/backend-contracts.md`, `contracts/`, `scripts/`, `start.py`, `README.md`, `data/`, `backend/app/domain/`, `backend/app/routers/`, `backend/app/repositories/port.py`, `backend/app/repositories/in_memory_repo.py`, `backend/requirements.txt`, `frontend/package*.json`, `frontend/src/app/App.tsx`, `frontend/src/app/routes.tsx`, `frontend/src/shared/auth/`, or `frontend/src/styles/`.
> - **Offline-only & zero new dependencies:** Do NOT install npm or pip packages. All new SVG covers must be local, self-contained (`1200x675`, `< 10 KB` each, zero `<script>`, zero external `href`/`url`).
> - **Nordic Spruce Almanac & sterile check-in hygiene:** Zero emojis anywhere in UI copy, `lucide-react` icons with `strokeWidth={1.75}`, fixed header geometry (`56px` mobile / `64px` desktop), strictly sterile `/checkin*` (NO mascot, NO cookie notice bar, NO snow), and `0px` horizontal overflow at `360px`, `768px`, and `1280px`.
> - **Database & test safety:** Never read, modify, or commit `backend/data/event.db` or `backend/data/uploads/`. Tests must use `:memory:` or `tmp_path` SQLite files.

**Repository:** `NELL_DEV` (`git@github.com:stalimeast-debug/NELL_DEV.git`)
**Baseline:** `main` @ `ad4d2d6` (PR #20 `feat/v4-frontend-ux` and PR #21 `feat/v4-backend-hardening` merged)
**Target Branch:** `feat/v5-final-polish` (required final polish PR before demo freeze)
**Status:** This contract specifies future work; it does not mean the work is implemented or tested.
**Owner / Issue:** Final pre-freeze polish sprint (items #1, #2, #3, #4, #7, #8, #9; excludes stretch items #5 and #6)

Read first: `backend/app/v3_trainings/store.py`, `backend/tests/test_v3_w2_trainings_reminders.py`, `frontend/src/shared/ui/Mascot.tsx`, `frontend/src/shared/ui/AppShell.tsx`, `frontend/src/shared/ui/ThemeContext.tsx`, `frontend/src/shared/ui/OnboardingGuideModal.tsx`, `frontend/src/shared/ui/index.ts`, `frontend/src/features/auth/LoginPage.tsx`, `frontend/src/features/events/EventsCatalogPage.tsx`, `frontend/src/features/events/EventEditorModal.tsx`, `frontend/src/features/events/EventDetailPage.tsx`, `frontend/src/features/trainings/TrainingEditorModal.tsx`, `frontend/src/features/trainings/TrainingsCatalogPage.tsx`.

---

## 1. Responsibility Boundary and Invariants

- **Owned paths (you may edit or create):**
  - **Backend (existing):**
    - `backend/app/v3_trainings/store.py` (expand `STARTER_TRAINING_CONTENT` and add safe idempotent upgrade for unedited legacy starter rows)
    - `backend/tests/test_v3_w2_trainings_reminders.py` (add starter training content & non-overwrite tests)
  - **Frontend (existing):**
    - `frontend/public/mascot/mascot-welcome.jpg` (restore from commit `68e74a4a`)
    - `frontend/public/mascot/mascot-empty.jpg` (restore from commit `68e74a4a`)
    - `frontend/public/mascot/mascot-success.jpg` (restore from commit `68e74a4a`)
    - `frontend/src/shared/ui/Mascot.tsx` (align alt text and tips with bee mascot)
    - `frontend/src/shared/ui/AppShell.tsx` (mount `<CookieNotice />` on non-`/checkin*` routes + footer reopen button)
    - `frontend/src/shared/ui/index.ts` (export `CookieNotice`)
    - `frontend/src/features/auth/LoginPage.tsx` (centered, responsive sign-in card)
    - `frontend/src/features/events/EventsCatalogPage.tsx` (canonical category select/chips + automatic category cover fallback)
    - `frontend/src/features/events/EventEditorModal.tsx` (canonical category select + all 8 cover presets + preview fallback)
    - `frontend/src/features/events/EventDetailPage.tsx` (render resolved category cover fallback)
    - `frontend/src/features/trainings/TrainingEditorModal.tsx` (canonical training category select preserving unknown values)
    - `frontend/src/features/trainings/TrainingsCatalogPage.tsx` (merge canonical training categories into filter dropdown)
  - **New files to create (explicit):**
    - `frontend/public/events/covers/education.svg`
    - `frontend/public/events/covers/charity.svg`
    - `frontend/public/events/covers/sport.svg`
    - `frontend/public/events/covers/general.svg`
    - `frontend/src/shared/constants/categories.ts`
    - `frontend/src/shared/ui/CookieNotice.tsx`
- **Untouched / single-owner paths (decision gate required before any edit):**
  - `docs/requirements.md`, `docs/ufd.md`, `docs/api-contract.md`, `docs/backend-contracts.md`, `docs/contracts/`
  - `contracts/openapi.snapshot.json`, `scripts/check_contracts.py`
  - `backend/app/domain/`, `backend/app/routers/`, `backend/app/repositories/port.py`, `backend/app/repositories/in_memory_repo.py`, `backend/app/v3_events/`, `backend/app/v3_accounts/`, `backend/app/v3_governance/`, `backend/app/v3_maps_profiles/`, `backend/app/v4_email/`
  - `backend/requirements.txt`, `frontend/package.json`, `frontend/package-lock.json`
  - `frontend/src/app/App.tsx`, `frontend/src/app/routes.tsx`, `frontend/src/shared/auth/`, `frontend/src/shared/api/`, `frontend/src/shared/types/`, `frontend/src/styles/`
  - `start.py`, `README.md`, `data/`
- **Code and repo invariants:**
  - All checks pass with explicit working directories: `backend/.venv/bin/python -m pytest -v` (from `backend/`), `backend/.venv/bin/python scripts/check_contracts.py` (from repo root), `npx tsc --noEmit && npm run build` (from `frontend/`).
  - **No hand-typed metrics:** every test count, bundle size, and file size reported at handoff must come verbatim from command output.
  - One source of truth per concern: `frontend/src/shared/constants/categories.ts` owns all canonical event/training category definitions and cover fallback resolution.
  - Commit in small logical steps (one commit per numbered workstream `0 -> 5`).
  - **Frozen stack:** Python 3.10+ / FastAPI / stdlib `sqlite3` / React 18 / Vite 5.4 / TypeScript 5.6 / Tailwind CSS 3.4.

## 2. Goal, Grounding, and Settled Decisions

Apply the 7 low-risk, high-value final polish improvements before freezing `main` for the demo presentation—without touching database schemas or API contracts—so the product presents consistently across desktop, tablet, mobile, and anonymous/demo views.

### Baseline / Verified Facts on `main` (`ad4d2d6`)

- **Mascot assets:** `frontend/public/mascot/mascot-{welcome,empty,success}.jpg` currently hold the winter bumblebee files from commit `720234ef`; the original bee mascot assets are preserved in commit `68e74a4a`.
- **Starter orientation training (`backend/app/v3_trainings/store.py`):** `STARTER_TRAINING_CONTENT` (`trn_orientation_basics`, labeled `"Quick 5-minute introduction"`, `duration_minutes = 5`) currently contains only **2 cards** (`card_1`, `card_2`) and **1 quiz question** (`q_1`).
- **Event categories & covers:** Only 4 SVG covers exist under `frontend/public/events/covers/` (`community.svg`, `conference.svg`, `festival.svg`, `outdoors.svg`). `EventsCatalogPage.tsx` (lines 400–404) and `EventEditorModal.tsx` (lines 383–386) use free-text inputs for `category`, and events without `cover_image_url` render no category-matched cover artwork.
- **Training categories:** `TrainingEditorModal.tsx` (lines 612–617) uses a free-text `<Input>` defaulting to `"orientation"`, while `TrainingsCatalogPage.tsx` builds dropdown options strictly from currently loaded rows.
- **Login card alignment (`frontend/src/features/auth/LoginPage.tsx` line 390):** `<Card variant="operate" padding="lg" className="max-w-md space-y-5">` omits `mx-auto` inside the `max-w-4xl` wrapper, causing the card to stick to the left edge with dead whitespace on the right on desktop viewports.
- **Existing `localStorage` keys across `frontend/src/`:**
  - `nell_m0_token` (`frontend/src/shared/api/client.ts`)
  - `nell_v3_active_event_id` (`frontend/src/shared/api/client.ts`)
  - `nell_v3_active_event_title` (`frontend/src/shared/auth/EventContext.tsx`)
  - `nell_v3_onboarding_dismissed` (`frontend/src/shared/ui/OnboardingGuideModal.tsx`)
  - `nell_almanac_theme_mode` (`frontend/src/shared/ui/ThemeContext.tsx`)

### Settled Decisions (Do Not Re-Research)

- **No backend category enum enforcement:** Backend `events.category` and `trainings.category` remain free-form lowercase-matched strings so existing events, API clients, and `test_v3_w1_events.py` (which uses `"environment"`, `"health"`, `"culture"`, `"sport"`, `"general"`) continue passing without migration or OpenAPI drift.
- **Original bee mascot comes directly from git commit `68e74a4a`:** Do not regenerate or fetch external artwork.
- **Client-side only storage notice:** Because the app sets zero third-party tracking/advertising cookies and stores only essential browser `localStorage` keys, no backend consent table or cookie endpoint is needed.
- **Stretch items excluded from this PR:** Volunteer skills (#5) and social links (#6) live in separate optional contracts (`19` and `20`) and must NOT be touched in `feat/v5-final-polish`.

## 3. Ordered Workstreams

Execute in strict order: `0 -> 1 -> 2 -> 3 -> 4 -> 5`.

### 0. Restore Original Bee Mascot (#9)

- Run from repo root:
  ```bash
  git checkout 68e74a4a -- frontend/public/mascot/mascot-welcome.jpg frontend/public/mascot/mascot-empty.jpg frontend/public/mascot/mascot-success.jpg
  ```
- Inspect `frontend/src/shared/ui/Mascot.tsx`: update `POSE_ALT` and `DEFAULT_TIPS` copy if needed so it accurately describes the restored bee mascot while keeping `mix-blend-multiply`, `size` tokens, interactive tap-tips, and the `NEVER render inside /checkin* routes` invariant intact.
- Confirm `/checkin*` routes render `0` `<Mascot>` elements.

### 1. Expand 5-Minute Starter Orientation Training (#7)

- In `backend/app/v3_trainings/store.py`:
  - Expand `STARTER_TRAINING_CONTENT` (same `schema_version: 1` structure validated by `backend/app/v3_trainings/schemas.py`) from 2 cards / 1 quiz question to **5 cards** (`card_1` through `card_5`) and **6 quiz questions** (`q_1` through `q_6`):
    - Card 1: Before Your Shift (72-hour confirmation, arriving 10 minutes early, releasing shifts early if unavailable)
    - Card 2: Arrival, Check-In & Lateness (finding your post coordinator, QR/name check-in, notifying on late arrival)
    - Card 3: Privacy & Personal Data (zero-PII rule for coordinators/public, never sharing emails, phones, or ages outside authorized operations)
    - Card 4: Safety & Incident Escalation (spotting hazards, pausing unsafe activity, escalating immediately to coordinator/organizer)
    - Card 5: Respect, Charter & Anonymous Feedback (beginner-friendly teamwork, reading the Volunteer Charter, filing anonymous complaints when needed)
    - Quiz (`q_1`–`q_6`): one unambiguous multiple-choice question (3 options each, clear `correct_index`, concise `explanation`) testing each operational area plus shift swap/coverage etiquette.
  - Add an idempotent upgrade inside `V3TrainingsStore._init_schema()` executed strictly when the row `id = 'trn_orientation_basics'` already exists:
    - Parse its `content_json` safely (`try/except (ValueError, TypeError)`).
    - Upgrade `content_json` and `updated_at` **only if** `author_account_id == "acc_demo_admin"`, `status == "published"`, and `isinstance(content.get("quiz"), list) and len(content["quiz"]) <= 1`.
    - Never overwrite rows edited by an admin with `len(quiz) >= 2` or custom authorship.
- In `backend/tests/test_v3_w2_trainings_reminders.py`, add tests confirming:
  - Fresh DB seeds `STARTER_TRAINING_ID` with `len(cards) == 5` and `len(quiz) == 6`, and every quiz question has valid `options` and in-bounds `correct_index`.
  - Opening an existing DB seeded with the legacy 2-card / 1-quiz starter row upgrades it automatically to 5 cards / 6 quiz items.
  - Opening an existing DB where an admin customized `trn_orientation_basics` (`len(quiz) == 2` or different `author_account_id`) preserves the custom content untouched.

### 2. Canonical Event & Training Categories + Per-Category Covers (#1, #2, #4)

- **New file to create:** `frontend/src/shared/constants/categories.ts` exporting:
  - `EVENT_CATEGORIES`: 8 canonical entries (lowercase `value` matching backend normalization, English `label`, local `coverUrl`):
    1. `general` — `"General"` — `"/events/covers/general.svg"`
    2. `festival` — `"Festival"` — `"/events/covers/festival.svg"`
    3. `community` — `"Community"` — `"/events/covers/community.svg"`
    4. `outdoors` — `"Outdoors"` — `"/events/covers/outdoors.svg"`
    5. `conference` — `"Conference"` — `"/events/covers/conference.svg"`
    6. `education` — `"Education"` — `"/events/covers/education.svg"`
    7. `charity` — `"Charity"` — `"/events/covers/charity.svg"`
    8. `sport` — `"Sport"` — `"/events/covers/sport.svg"`
  - `EVENT_COVER_PRESETS`: derived directly from `EVENT_CATEGORIES` (single source of truth).
  - `formatCategoryLabel(raw: string | null | undefined): string` (returns canonical label or title-cased custom value).
  - `resolveEventCoverUrl(coverImageUrl: string | null | undefined, category: string | null | undefined): string` (returns trimmed `coverImageUrl` if non-empty, otherwise looks up normalized `category` in `EVENT_CATEGORIES`, otherwise falls back to `"/events/covers/general.svg"`).
  - `TRAINING_CATEGORIES`: 6 canonical entries (`orientation`, `safety`, `operations`, `inclusion`, `leadership`, `general`).
- **New SVG cover files to create** (matching style/palette of existing `frontend/public/events/covers/*.svg`, `viewBox="0 0 1200 675"`, `< 10 KB` each, zero `<script>`, zero external URLs):
  - `frontend/public/events/covers/education.svg`
  - `frontend/public/events/covers/charity.svg`
  - `frontend/public/events/covers/sport.svg`
  - `frontend/public/events/covers/general.svg`
- **`frontend/src/features/events/EventsCatalogPage.tsx`:**
  - Replace the free-text Category `<TextInput>` with `<SelectField>` populated from `EVENT_CATEGORIES` (plus `"All categories"` option with value `""` and preserving any unexpected loaded event category value).
  - Render compact, wrapping category quick-filter chips (each `min-h-[44px]` on mobile or `min-h-[36px]` inside `sm:` while keeping `>= 44px` hit targets on touch screens) backed by the same `category` state so users can filter in 1 tap.
  - Use `resolveEventCoverUrl(event.cover_image_url, event.category)` for event card cover images so events without uploaded covers display the SVG matched to their category; fall back to `"/events/covers/general.svg"` on image load error before hiding.
- **`frontend/src/features/events/EventEditorModal.tsx`:**
  - Replace local `COVER_PRESETS` with `EVENT_COVER_PRESETS` from `frontend/src/shared/constants/categories.ts` (all 8 presets).
  - Replace free-text Category `<Input>` with `<Select>` backed by `EVENT_CATEGORIES` (default `"general"` for new events; preserve any non-canonical legacy `event.category` as an extra `<option>` so editing does not silently overwrite it).
  - When `coverImageUrl` is empty and no file upload is pending, show the live preview of `resolveEventCoverUrl(null, category)` labeled as `"Default category cover"`.
  - Keep existing `isSafeCoverUrl()` validation accepting `/events/covers/`, `/api/v1/events/{id}/cover(?v=digits)?`, and `https://`.
- **`frontend/src/features/events/EventDetailPage.tsx`:**
  - Use `resolveEventCoverUrl(event.cover_image_url, event.category)` so the detail hero/banner always shows either the custom cover or the category-matched cover SVG.
  - Format `event.category` via `formatCategoryLabel(event.category)`.
- **`frontend/src/features/trainings/TrainingEditorModal.tsx`:**
  - Replace free-text Category `<Input>` with `<Select>` backed by `TRAINING_CATEGORIES` (preserving any unknown JSON-imported category value as an extra `<option>`).
- **`frontend/src/features/trainings/TrainingsCatalogPage.tsx`:**
  - Merge `TRAINING_CATEGORIES` with loaded training categories in `#trainings-category-filter` so every canonical category is always selectable even when the catalog is empty or filtered.

### 3. Centered & Responsive Auth Layout (#3)

- Update `frontend/src/features/auth/LoginPage.tsx`:
  - Center the Sign-In `<Card>` horizontally (`mx-auto w-full max-w-lg`) instead of left-aligned `max-w-md` inside the `max-w-4xl` wrapper.
  - Ensure smooth compact scaling across narrow mobile (`360px`), tablet (`768px`), desktop (`1280px` / `1440px`), and zoomed viewports (`75%–150%`) with zero horizontal overflow:
    - Outer container stays `mx-auto w-full max-w-4xl space-y-6 sm:space-y-8`.
    - Header row (`h1` + bee `<Mascot pose="welcome">`) keeps balanced alignment without squeezing copy on `360px` or stretching past `max-w-4xl`.
    - Demo role cards grid scales `grid-cols-1 sm:grid-cols-2 lg:grid-cols-4` cleanly when `modeResolved && demoEnabled`.
  - Keep every `APP_MODE=demo` and `APP_MODE=clean` guard intact (no demo controls flash before `/system/mode` resolves; zero `/demo-volunteers` requests in clean mode; volunteer selector signs into the chosen volunteer; walk-in modal works).

### 4. Cookies & Local Storage Notice (#8)

- **New file to create:** `frontend/src/shared/ui/CookieNotice.tsx` (exported from `frontend/src/shared/ui/index.ts`):
  - Uses storage key `STORAGE_NOTICE_ACK_KEY = "nell_v5_storage_notice_ack"`.
  - Renders a compact, non-intrusive dismissible bar (border OR shadow, never both; Nordic Spruce tokens) positioned safely above the mobile bottom navigation bar (`bottom-20 lg:bottom-4` inside `fixed inset-x-0 z-[var(--z-header)] px-4 pointer-events-none` with `pointer-events-auto` on the card itself).
  - Copy states concisely in English: *"Essential storage only — zero tracking or advertising cookies."*
  - Two buttons (`min-h-[44px]` touch targets): `"Details"` (opens a `Modal` listing the exact browser `localStorage` keys: `nell_m0_token`, `nell_v3_active_event_id`, `nell_v3_active_event_title`, `nell_v3_onboarding_dismissed`, `nell_almanac_theme_mode`, and `nell_v5_storage_notice_ack` with purpose and retention) and `"Got it"` (sets `localStorage["nell_v5_storage_notice_ack"] = "1"` and dismisses).
  - Accepts controlled `detailsOpen` / `onOpenDetails` / `onCloseDetails` props (or exports a helper trigger) so the footer `"Cookies & Storage"` button can reopen the details modal even after dismissal.
- **`frontend/src/shared/ui/AppShell.tsx`:**
  - Mount `<CookieNotice />` strictly when `!isCheckinRoute` (never visible on `/checkin*`).
  - Add a `"Cookies & Storage"` button (`min-h-[44px] sm:min-h-[36px]`) in the non-`/checkin*` footer next to the existing links.
  - Keep header height (`56px` mobile / `64px` desktop) and navigation geometry unchanged.

### 5. Verification

- Run full backend tests, contract verification, frontend typecheck + production build, static hygiene checks, and live viewport inspection (`360px`, `768px`, `1280px`).

## 4. Targets and Stop-Gates

- **Quantitative targets & non-regression floor:**
  - `scripts/check_contracts.py`: `5/5 PASS` (zero OpenAPI/route/AST/seam drift).
  - `pytest -v`: `100%` pass (non-regression floor: `>= 193` passed existing tests + new starter training tests).
  - `npx tsc --noEmit && npm run build`: `0` TypeScript errors, `0` Vite/CSS warnings.
  - Starter orientation training: `5` cards, `6` quiz questions.
  - Event SVG covers: `8` total files under `frontend/public/events/covers/`, each `< 10 KB`, `0` `<script>` tags, `0` external URLs.
  - Layout: `0px` horizontal overflow at `360px`, `768px`, `1280px` on `/login`, `/events`, `/events/evt_default`, `/trainings`, and `/checkin/T01`.
  - Sterility: `/checkin/T01` has `0` `<canvas>`, `0` mascot images, `0` cookie notice bar, `0` `?` onboarding button.
- **Stop-gates (mandatory):**
  - If any change would require modifying `contracts/openapi.snapshot.json`, SQLite schema tables/columns, or `backend/app/routers/`, **stop immediately and escalate** — do not alter API or DB contracts inside `feat/v5-final-polish`.
  - If `git checkout 68e74a4a -- frontend/public/mascot/...` fails or restored JPEGs render with harsh visible rectangles on `--bg` paper surfaces, stop and report exact screenshots/measurements before editing CSS globally.
  - If any subtask stalls for > 30 minutes, stop and report measured options.

## 5. Verification, Negative Tests, and Evidence

1. **Backend unit & regression tests (from `backend/`, using `backend/.venv/bin/python`):**
   - `backend/.venv/bin/python -m pytest tests/test_v3_w2_trainings_reminders.py -v` (fresh seed 5 cards/6 quiz, legacy row upgrade, admin-customized starter row NOT overwritten, valid quiz scoring).
   - `backend/.venv/bin/python -m pytest -v` (full suite green on isolated `:memory:` / `tmp_path` DBs).
2. **Contract seam check (from repo root):**
   - `backend/.venv/bin/python scripts/check_contracts.py` -> `5/5 PASS`.
3. **Frontend typecheck, build & static hygiene (from `frontend/` and repo root):**
   - `npx tsc --noEmit && npm run build` (CWD `frontend/`) -> `0` errors, `0` CSS/Vite warnings.
   - Verify SVGs contain no `<script>` or `http://`/`https://` external references (CWD repo root):
     `grep -rnE "<script|https?://" frontend/public/events/covers/ || echo "CLEAN"`
   - Verify zero emojis, zero `border-l-` single-sided accents, and zero Tailwind v3.4 opacity suffixes on CSS vars inside modified/created files.
4. **Live browser spot-check (desktop `1280x800`, tablet `768x1024`, mobile `360x740`, isolated temp DB):**
   - `/login`: card centered horizontally; bee mascot renders cleanly with `mix-blend-multiply`; works in both `APP_MODE=demo` and `APP_MODE=clean`.
   - `/events`: category `<Select>` and chips filter accurately; events without custom `cover_image_url` display category-matched SVG covers; `0px` horizontal overflow.
   - `/events/evt_default` & `EventEditorModal`: category dropdown lists all 8 categories (preserving custom legacy categories if present); all 8 cover presets selectable; cover fallback updates live when switching category.
   - `/trainings` & `TrainingEditorModal`: canonical category dropdown works; starter training `"Volunteer Orientation Basics"` displays 5 cards and 6 quiz questions and completes with accurate score.
   - Cookie / Storage Notice: appears on `/events`, `"Details"` modal opens with exact `localStorage` keys, `"Got it"` dismisses and persists across reload, footer `"Cookies & Storage"` reopens modal.
   - `/checkin/T01`: strictly sterile (`0` mascot, `0` cookie notice bar, `0` snow canvas, header `56px` at `360px`, attendance buttons `>= 52px`).

### Verification Evidence (PR Description / Handoff Summary — Script Output Only)

Report actual command output in this exact table:

| Check / Suite | Result | Count / Metric | Evidence Command (CWD) |
| :--- | :--- | :--- | :--- |
| `test_v3_w2_trainings_reminders.py` | | | `backend/.venv/bin/python -m pytest tests/test_v3_w2_trainings_reminders.py -v` (`backend/`) |
| Full backend `pytest` | | | `backend/.venv/bin/python -m pytest -v` (`backend/`) |
| Contract suite | | | `backend/.venv/bin/python scripts/check_contracts.py` (repo root) |
| Frontend `tsc` + `vite build` | | | `npx tsc --noEmit && npm run build` (`frontend/`) |
| SVG & static hygiene greps | | | `grep -rnE "<script\|https?://" frontend/public/events/covers/` (repo root) |
| Live viewport & sterility check | | | Headless browser / manual check on `360px`, `768px`, `1280px` |

## 6. Don't

- Do NOT edit `docs/requirements.md`, `docs/ufd.md`, `docs/api-contract.md`, `docs/backend-contracts.md`, or `contracts/openapi.snapshot.json`.
- Do NOT implement volunteer skills (#5) or social links (#6) in this branch.
- Do NOT add new pip or npm dependencies, external CDN links, fonts, images, or `<script>` tags inside SVGs.
- Do NOT render `<CookieNotice />` or `<Mascot />` on `/checkin*` routes.
- Do NOT alter `frontend/src/shared/auth/`, `frontend/src/shared/api/`, `backend/app/domain/`, `backend/app/routers/`, or `backend/data/event.db`.
- Do NOT commit `.agents/`, `qa_verification/`, or temp DB files.

## 7. Delivery and Honest Handoff

1. **Pre-handoff checks:**
   - From repo root: `git diff --check`, `git status --short`, `git diff --name-only main...HEAD`, `backend/.venv/bin/python scripts/check_contracts.py`.
   - From `backend/`: `backend/.venv/bin/python -m pytest -v`.
   - From `frontend/`: `npx tsc --noEmit && npm run build`.
2. **Honest reporting:** Paste actual command outputs verbatim into the PR description table; list any skipped browser/device check under `NOT RUN` with the exact reason. Never claim a check passed if it was not run.
3. **Git / PR handoff:** Commit logical steps (`0 -> 5`) on branch `feat/v5-final-polish`, push, and open a PR into `main` for orchestrator read-only audit. **Do not merge your own PR**, even if all checks are green.
