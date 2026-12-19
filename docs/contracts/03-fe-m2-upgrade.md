# Task M2-FE-UPGRADE: Design-Safe Frontend Integration for M2 Organizer and Live APIs

> **Hard Guards (read before planning):**
> - **Design Non-Interference Protocol (strictly frozen theme layer):** `frontend/src/index.css` and all visual styles, color tokens, typography, spacing, and layout CSS inside `frontend/src/shared/ui/` (`AppShell.tsx`, `ErrorBanner.tsx`, `LoadingState.tsx`, `PageHeader.tsx`, `StatusBadge.tsx`, and any UI primitives added during `feat/frontend`) belong exclusively to the human designer. Do NOT edit `frontend/src/index.css` or restyle `frontend/src/shared/ui/`. Compose every new M2 modal, tab, drawer, and banner strictly from existing `shared/ui/` primitives with zero custom hex colors, zero inline theme overrides, and zero new palette classes.
> - **Prerequisite gate:** All 3 prerequisites (`feat/m2-be-organizer`, `feat/m2-be-live`, and `feat/frontend`) are **merged on `main` (`16dc70f`)**. Branch `feat/m2-fe-upgrade` directly from latest `main`.
> - **Responsibility boundary:** You own `frontend/src/shared/types/api.ts`, `frontend/src/shared/api/endpoints.ts`, minimal additive helpers in `frontend/src/shared/api/client.ts` (`"PATCH"` method + `apiRequestBlob`) and `frontend/src/shared/auth/AuthContext.tsx` (`applySession` + `clearLocalSession`), and feature modules inside `frontend/src/features/` (`auth`, `import`, `shifts`, `checkin`, `schedule`). Do NOT touch `backend/**`, `frontend/src/index.css`, `frontend/src/shared/ui/` styling, `frontend/vite.config.ts`, `frontend/tsconfig.json`, `frontend/package.json`, `start.py`, or `docs/**`.
> - **Zero new packages and strict PII barrier:** Install zero new npm packages. Never read or render `.pii`, `email`, `phone`, `age`, or `is_minor` inside `frontend/src/features/checkin/`, `frontend/src/features/schedule/`, QR badges, or notification drawers.

**Repository:** `NELL_DEV` (local monorepo, `origin` on GitHub)
**Baseline:** Post-merge `main` containing `feat/frontend` (MVP + design), `feat/m2-be-organizer`, and `feat/m2-be-live` (branched from `main` only after all three merges)
**Status:** This contract specifies future work; it does not mean the work is implemented or tested.
**Target Branch:** `feat/m2-fe-upgrade`
**Parallel In-Flight Branch:** Optional human designer branch `style/design-polish` (edits only `frontend/src/index.css` and `frontend/src/shared/ui/` — zero overlap with this contract)

Read first: `docs/api-contract.md` (including `## M2 Organizer Endpoints` and `## M2 Live Endpoints`), `docs/requirements.md`, `docs/ufd.md`, `frontend/package.json`, `frontend/src/shared/types/api.ts`, `frontend/src/shared/api/endpoints.ts`, `frontend/src/app/routes.tsx`, and the existing files inside `frontend/src/features/`.

---

## 1. Responsibility Boundary and Invariants

- **Owned paths (you may edit or create additive components/hooks):**
  - `frontend/src/shared/types/api.ts` (additive TypeScript types mirroring merged M2 API contract)
  - `frontend/src/shared/api/client.ts` (strictly additive: allow `"PATCH"` in `RequestOptions["method"]` and add an authenticated `apiRequestBlob` helper for `GET /api/v1/export/timesheet.csv` while keeping `apiRequest`, `API_BASE`, `ApiError`, and token helpers backward compatible)
  - `frontend/src/shared/api/endpoints.ts` (additive typed fetch wrappers; keep all existing M0/M1 functions intact)
  - `frontend/src/shared/auth/AuthContext.tsx` (strictly additive: expose `applySession(token: string, user: User): void` for `POST /api/v1/auth/volunteer-login` and `POST /api/v1/volunteers/apply`, plus `clearLocalSession(): void` after `DELETE /api/v1/volunteer/me/application`, without changing existing `login`, `logout`, or `homePathForRole`)
  - `frontend/src/features/auth/` (Claimable Profile login, dynamic demo volunteer picker, walk-in application modal)
  - `frontend/src/features/import/` (`Action Required` queue, shift/volunteer CRUD modals, `< 18` badge for organizer only, manual merge modal, two-step `Preview -> Resolve -> Apply` CSV merge modal, stats overview panel, `timesheet.csv` download, confirmed event reset modal)
  - `frontend/src/features/shifts/` (upgrade `QuickSwapModal` to atomic `POST /api/v1/shifts/{id}/swap`, `active_count` / `is_understaffed_live` banner, frozen check-in notice on `Auto-Assign`)
  - `frontend/src/features/checkin/` (reset-to-`pending` button, coordinator Quick Swap via PII-free `swap-candidates`, `active_count` warning, 20-second polling + manual Refresh + `404`/`409` auto-reload)
  - `frontend/src/features/schedule/` (open shifts self-signup, shift self-release, availability editor, withdraw application, 20-second polling + `active_count` on `PublicSchedulePage`, notifications drawer/panel)
- **Untouched / single-owner paths (decision gate required before any edit):**
  - `frontend/src/index.css` (designer-owned theme tokens and `@media print`)
  - `frontend/src/shared/ui/` (designer-owned visual primitives — reuse only, do not restyle)
  - `frontend/src/app/routes.tsx`, `frontend/vite.config.ts`, `frontend/tsconfig.json`, `frontend/package.json`
  - `backend/**`, `start.py`, `README.md`, `docs/**`
- **Code and repo invariants:**
  - All UI copy in plain English; raw CSV/API values (`Sâmbătă`, `Înregistrare`, volunteer names, `availability_raw`, `notes`) rendered verbatim.
  - Use `AvailabilityStatus` literal `"valid"` (never `"parsed"`).
  - Never use `window.alert`, `window.confirm`, `window.prompt`, or hardcoded `http://localhost:8000` / `127.0.0.1` URLs.
  - Every mutating button disables itself while its request is in flight (`pending` state) to prevent double submissions.
  - Interactive touch targets stay `>= 44px` with zero horizontal scroll at `360px` width.
  - **No hand-typed metrics:** every test count and command outcome in the handoff report must come verbatim from command output.
  - **Frozen stack:** React 18+, Vite, TypeScript (`strict`), React Router v6, Tailwind CSS, existing `frontend/package.json` dependencies only.
  - Commit in small logical steps (one commit per numbered workstream).

## 2. Goal, Grounding, and Settled Decisions

Wire the finished M2 backend capabilities (`feat/m2-be-organizer` and `feat/m2-be-live`) into the merged `feat/frontend` application without altering a single CSS token or UI primitive owned by the human designer. Every new screen/modal behaves cleanly on `360px` mobile screens, reloads automatically on `404`/`409` concurrency conflicts, and preserves strict client-side and server-side PII separation.

### Baseline Snapshot

- **Verified baseline on `main` (`16dc70f`):** `feat/m2-be-organizer` (PR #3), `feat/m2-be-live` (PR #4), and `feat/frontend` (PR #5, including client-side QR Check-in, client-side `schedule.csv` export/print, `QuickSwapModal`, `ToastProvider`, bee mascot, and designer theme) are all merged into `main` (`70 passed` backend pytest with real CSVs, `tsc --noEmit` and `vite build` green).
- **Verified `AppShell.tsx` note:** `AppShell.tsx` does **not** expose a `headerActions` slot, so mount the Notifications drawer trigger inside `PageHeader` actions in the feature pages without touching `frontend/src/shared/ui/`.
- **M0/M1 frontend behaviors upgraded by this contract:**
  1. `QuickSwapModal` replaces 2-step `DELETE + POST` rollback logic with atomic `POST /api/v1/shifts/{id}/swap`.
  2. Volunteer demo login stops assuming hardcoded `v_001` exists after real CSV import.
  3. Live staffing (`active_count` / `is_understaffed_live`), polling, and self-service flows connect to real SQLite-backed endpoints.

### Settled Decisions (Do Not Re-Research)

- **Keep existing client-side QR Check-in and `PublicSchedulePage` print/CSV export:** Only wire new backend endpoints; do not rip out or duplicate working client-side QR generation/scanning or print views.
- **Do NOT edit `AppShell.tsx` unless it already exposes an optional header slot:** If `AppShell.tsx` exposes a slot (for example `headerActions`), pass the notifications trigger there; otherwise render the notifications button inside `PageHeader` actions inside the feature pages so `frontend/src/shared/ui/` remains 100% untouched.
- **Strict design-layer freeze:** If a visual enhancement feels tempting (colors, shadows, fonts, borders), stop and use the existing `shared/ui/` primitive as-is.

## 3. Ordered Workstreams

Execute in strict order: `0 -> 1 -> 2 -> 3 -> 4 -> 5`. Commit after each numbered workstream.

### 0. API Client, Session Helpers, Types, and Endpoint Sync

- Inspect merged `docs/api-contract.md` (`## M2 Organizer Endpoints` and `## M2 Live Endpoints`).
- Update `frontend/src/shared/api/client.ts` additively: add `"PATCH"` to `RequestOptions["method"]` and add an authenticated `apiRequestBlob` helper for downloading `GET /api/v1/export/timesheet.csv` (preserving `API_BASE`, `ApiError`, `apiRequest`, and token helpers unchanged).
- Update `frontend/src/shared/auth/AuthContext.tsx` additively: expose `applySession(token: string, user: User): void` (for `volunteer-login` and walk-in `apply`) and `clearLocalSession(): void` (for post-withdrawal cleanup after `DELETE /api/v1/volunteer/me/application`), leaving `login`, `logout`, and `homePathForRole` intact.
- Add exact additive TypeScript interfaces to `frontend/src/shared/types/api.ts` (including optional `absent_count`, `active_count`, `is_understaffed_live`, optional `is_minor`, CRUD payloads, preview/apply payloads, swap payloads, open shifts, notifications, and event log types).
- Add typed wrapper functions to `frontend/src/shared/api/endpoints.ts` using existing `apiRequest` (and `apiRequestBlob` for `timesheet.csv`).
- Verify `npx tsc --noEmit` from `frontend/` passes before starting Workstream 1.

### 1. Auth: Claimable Profile and Walk-in Application (`frontend/src/features/auth/`)

- Add volunteer contact login tab/panel calling `POST /api/v1/auth/volunteer-login` with uniform error display via existing `ErrorBanner` (do not leak whether an email exists).
- Load dynamic demo volunteer options from `GET /api/v1/auth/demo-volunteers` instead of assuming hardcoded `"v_001"`.
- Add Walk-in Volunteer Application modal/drawer (`POST /api/v1/volunteers/apply`) collecting `full_name`, optional `email`/`phone`/`age`, `preferred_post`, and availability (`availability_raw` or slot picker). On `201`, sign in with the returned session token and display whether an existing profile was claimed (`claimed_existing`).

### 2. Organizer Console: Action Required, CRUD, Merge Preview, Stats, Export, and Reset (`frontend/src/features/import/`)

- Add `Action Required` tab filtering `unknown` / `empty` / `out_of_event` volunteers with an inline slot editor calling `PATCH /api/v1/volunteers/{id}` (2-click promotion to `valid`).
- Add Shift and Volunteer Create/Edit/Delete modals (`POST/PATCH/DELETE`):
  - On `409 SHIFT_UPDATE_CONFLICT` or `409 ACTIVE_SHIFT_CONFLICT`, show the returned conflicting IDs with explicit Cancel vs Confirm Unassign (`force_unassign_conflicting=true`).
  - On `409 HAS_CHECKINS`, show clear explanation with explicit Archive option (`archive_if_checked_in=true`).
  - Render `< 18` minor badge strictly when `volunteer.is_minor === true` (present only in `organizer` responses).
- Add Manual Merge modal calling `POST /api/v1/volunteers/merge` (handling `409 MERGE_OVERLAP_CONFLICT`).
- Add two-step CSV `merge` modal (`Preview -> Resolve -> Apply`):
  - Choose `replace` or `merge` mode; call `preview` endpoints first.
  - Render per-conflict selectors (`skip`, `overwrite`, `merge_fields`, `create_new`) and un-merge toggles for `merged_groups`.
  - On `409 STALE_PREVIEW`, reload the fresh preview and notify the organizer via toast/banner.
- Add Organizer Stats summary panel (`GET /api/v1/stats/overview`), `Export Timesheet CSV` button (`GET /api/v1/export/timesheet.csv`, authenticated fetch + Blob download, `organizer` only), and confirmed `Reset Event` modal (`POST /api/v1/event/reset` with explicit confirmation checkbox).

### 3. Shifts: Atomic Quick Swap and Live Staffing (`frontend/src/features/shifts/`)

- Update existing `QuickSwapModal` to call `GET /api/v1/shifts/{id}/swap-candidates` and atomic `POST /api/v1/shifts/{id}/swap` (remove client-side `DELETE + POST` fallback logic).
- Show `active_count` / `is_understaffed_live` warning banner on shift cards and page summary whenever `absent` volunteers drop live staffing below `min_volunteers`.
- In the `Auto-Assign (reset_existing: true)` confirmation modal, explicitly state that checked-in assignments (`present`/`late`/`absent`) stay frozen.

### 4. Coordinator Check-in: Reset, PII-Free Swap, Live Warning, and Polling (`frontend/src/features/checkin/`)

- Preserve the existing `Reset` action in `CheckinDetailPage.tsx` (sets `checkin_status: "pending"` via existing `PUT .../checkin`; already implemented in `feat/frontend` — do not duplicate it).
- Add `Swap` action on assigned rows (especially `absent` or understaffed shifts) reusing the PII-free `GET /api/v1/shifts/{id}/swap-candidates` and `POST /api/v1/shifts/{id}/swap` flow. Zero `.pii` references inside `frontend/src/features/checkin/`.
- Display `active_count` / `is_understaffed_live` warning when live staffing drops below `min_volunteers`.
- Add 20-second polling (`setInterval`, paused when `document.hidden === true`, cleaned up on unmount) plus a manual `Refresh` button. On `404` or `409` during check-in or swap, automatically reload the shift and show a plain-English toast/banner explaining the update.

### 5. Volunteer Self-Service, Public Live View, and Notifications (`frontend/src/features/schedule/`)

- In `MySchedulePage`:
  - Add `Open Shifts` section (`GET /api/v1/volunteer/open-shifts`) with 1-tap `Sign up` (`POST /api/v1/volunteer/shifts/{id}/signup`); handle `409 SHIFT_FULL` by reloading open shifts and showing a plain-English message.
  - Add `Drop / Request Swap` action (`POST /api/v1/volunteer/shifts/{id}/drop` with optional reason), disabled when `checkin_status !== "pending"` (handle `409 CHECKIN_LOCKED`).
  - Add `My Availability` editor (`PUT /api/v1/volunteer/me/availability`) displaying conflicting `shift_ids` on `409 ACTIVE_SHIFT_CONFLICT`.
  - Add confirmed `Withdraw Application` action (`DELETE /api/v1/volunteer/me/application`), handling `409 HAS_CHECKINS` cleanly and logging out on success.
- In `PublicSchedulePage`: display `active_count` / `is_understaffed_live` indicator and add 20-second visibility-aware polling + manual `Refresh` button.
- Create additive Notifications drawer component (`GET /api/v1/notifications`, `POST /api/v1/notifications/{id}/read`, `POST /api/v1/notifications/read-all`) mounted inside `PageHeader` actions (or existing `AppShell` slot if already present) without modifying `frontend/src/shared/ui/`. For `organizer`, include a read-only `Event Log` tab (`GET /api/v1/events/log`).

## 4. Targets and Stop-Gates

- **Build & type safety:** `npx tsc --noEmit` exits `0` with zero errors; `npm run build` exits `0` cleanly.
- **Design freeze floor:** `git diff --name-only main...HEAD -- frontend/src/index.css frontend/src/shared/ui/` returns empty output.
- **PII & hygiene floor:** `0` references to `.pii`, `is_minor`, `localhost:8000`, `127.0.0.1`, `"parsed"`, `window.alert`, `window.confirm`, `window.prompt` in the forbidden locations.
- **Stop-gates (mandatory):**
  - If any of the 3 prerequisite branches (`feat/frontend`, `feat/m2-be-organizer`, `feat/m2-be-live`) is not merged into `main`, stop before writing code.
  - If a required UX flow appears impossible without modifying `frontend/src/index.css`, `frontend/src/shared/ui/`, or `backend/**`, stop at a decision gate with the exact minimal diff and ask the designer/lead first.
  - If any subtask stalls for more than 30 minutes, stop and present measured options.

## 5. Verification, Negative Tests, and Evidence

Run frontend checks from working directory `frontend/`, backend regression from `backend/`, and git checks from repo root:

1. **Typecheck & production build (`frontend/`):** `npx tsc --noEmit` and `npm run build`.
2. **Design & security boundary checks (repo root):**
   - `git diff --name-only main...HEAD -- frontend/src/index.css frontend/src/shared/ui/ backend/ frontend/package.json` must be empty.
   - Static grep confirms `0` occurrences of `.pii` or `is_minor` in `frontend/src/features/checkin/` and `frontend/src/features/schedule/`.
   - Static grep confirms `0` occurrences of `localhost:8000`, `127.0.0.1`, `"parsed"`, `window.alert`, `window.confirm`, `window.prompt` in `frontend/src/`.
3. **Backend non-regression (`backend/`):** `.venv/bin/python -m pytest -v` (all existing M1 + M2 suites remain green).
4. **Manual mobile & desktop E2E smoke check (at `360px` and `1280px` against live server started via `python3 start.py`):**
   - Zero console errors and zero horizontal scroll at `360px` on `/login`, `/import`, `/shifts`, `/checkin`, `/checkin/T01`, `/schedule`, `/my-schedule`.
   - **Organizer path:** edit shift conflict (`409` dialog), resolve 1 `Action Required` row, preview/apply a `merge` CSV (cancel once, then apply), view stats, download `timesheet.csv`, verify `< 18` badge appears only for `organizer`.
   - **Coordinator path:** mark volunteer `absent`, observe `is_understaffed_live` alert, run atomic Quick Swap via `swap-candidates` (confirm DevTools network JSON contains zero `pii`/`email`/`phone`/`age`), reset a row to `pending`, confirm 20-second polling refreshes state.
   - **Volunteer / Public path:** claim/walk-in apply -> sign up for an open shift -> verify `409 ACTIVE_SHIFT_CONFLICT` when trying to remove that shift's availability slot -> drop shift -> check notification drawer -> confirm `/schedule` renders updated `active_count` with zero PII.

### Verification Evidence (PR Description / Handoff Summary — Script Output Only)

| Check | Result | Count / Metric | Evidence Command (CWD) |
| :--- | :--- | :--- | :--- |
| Typecheck | Pass/Fail | verbatim output | `npx tsc --noEmit` (`frontend/`) |
| Production build | Pass/Fail | verbatim output | `npm run build` (`frontend/`) |
| Design & backend freeze | Pass/Fail | empty output expected | `git diff --name-only main...HEAD -- frontend/src/index.css frontend/src/shared/ui/ backend/ frontend/package.json` (repo root) |
| Backend regression | Pass/Fail | verbatim pytest summary | `.venv/bin/python -m pytest -v` (`backend/`) |
| Mobile `360px` & E2E flows | Pass/Fail | routes verified | Manual browser smoke check |

## 6. Don't

- Do NOT modify `frontend/src/index.css`, `frontend/src/shared/ui/` styling, `backend/**`, `frontend/package.json`, `frontend/vite.config.ts`, `frontend/tsconfig.json`, `start.py`, or `docs/**`.
- Do NOT introduce custom hex colors, gradients, or hardcoded Tailwind palette overrides inside `frontend/src/features/`.
- Do NOT use `window.alert`, `window.confirm`, `window.prompt`, or `localStorage` for PII storage.
- Do NOT touch or regress client-side QR Check-in or `PublicSchedulePage` print/CSV export built in `feat/frontend`.
- Do NOT report manual browser flows as passed unless actually executed; mark skipped checks under `NOT RUN`.

## 7. Delivery and Honest Handoff

1. **Pre-handoff checks:**
   - From repo root: `git diff --check` and `git status --short`.
   - From `frontend/`: `npx tsc --noEmit` and `npm run build`.
   - From `backend/`: `.venv/bin/python -m pytest -v`.
2. **Honest reporting:** Paste verbatim command outputs into the verification table and list any unexecuted browser/manual checks under `NOT RUN` with the exact reason.
3. **Git / PR handoff:** Commit logical workstreams (`0 -> 1 -> 2 -> 3 -> 4 -> 5`) to `feat/m2-fe-upgrade`, push to `origin/feat/m2-fe-upgrade`, and open a PR into `main` with screenshots or route verification notes. **Do not merge your own PR**, even if all checks are green.
