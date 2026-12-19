# Task V3-W1-FRONTEND: Event Catalog, Completeness Editor, Active Event Switcher & Admin Accounts Console

> **Hard Guards (read before planning):**
> - **Design-system preservation:** `frontend/src/index.css` and all visual primitives in `frontend/src/shared/ui/` (`Button.tsx`, `Card.tsx`, `Input.tsx`, `Modal.tsx`, `Mascot.tsx`, `MetricCard.tsx`, `StatusBadge.tsx`, `ErrorBanner.tsx`, `EmptyState.tsx`, `LoadingState.tsx`, `PageHeader.tsx`, `ToastProvider.tsx`) are **strictly frozen** — compose all new pages/modals solely from these primitives with zero custom hex colors and zero inline theme overrides. Only minimal structural navigation entries (adding `admin` and `Events` links + compact active-event indicator) are permitted inside `frontend/src/shared/ui/AppShell.tsx`.
> - **Responsibility boundary:** Frontend only (`frontend/src/**`). Do NOT touch `backend/**`, `frontend/package.json`, `frontend/package-lock.json`, `frontend/vite.config.ts`, `frontend/tsconfig.json`, `start.py`, or `docs/**`.
> - **Zero new packages & strict PII barrier:** Install zero new npm packages. Never render `.pii`, `email`, `phone`, `age`, or `is_minor` inside `frontend/src/features/events/`, `checkin/`, or `schedule/`.
> - **No `window.alert/confirm/prompt` or hardcoded hosts:** Use `ErrorBanner`, `ToastProvider`, `Modal`, and `API_BASE = "/api/v1"` exclusively.

**Repository:** `NELL_DEV` (local monorepo, `origin` on GitHub)
**Baseline:** `main @ b7e10e9` (`v2.0-stable`, M1 + M2 backend & frontend merged; `tsc --noEmit` and `npm run build` green)
**Status:** This contract specifies future work; it does not mean the work is implemented or tested.
**Owner / Branch:** Person 3 (Frontend) | `feat/v3-w1-frontend`
**Parallel In-Flight Branches:** `feat/v3-w1-accounts` (Person 1 — Backend A) and `feat/v3-w1-events` (Person 2 — Backend B)

Read first: `docs/api-contract.md` (`## V3 Platform Endpoints` — Wave 1), `docs/requirements.md` (`REQ-V3-01`..`04`), `docs/ufd.md` (`UC-18`..`UC-20`), `frontend/src/shared/types/api.ts`, `frontend/src/shared/api/client.ts`, `frontend/src/shared/api/endpoints.ts`, `frontend/src/shared/auth/AuthContext.tsx`, `frontend/src/app/providers.tsx`, `frontend/src/app/routes.tsx`, `frontend/src/shared/ui/AppShell.tsx`, `frontend/src/features/auth/LoginPage.tsx`, `frontend/src/features/import/ImportPage.tsx`, `frontend/src/features/import/VolunteersDirectory.tsx`.

---

## 1. Responsibility Boundary and Invariants

- **Owned paths (you may edit or create):**
  - `frontend/src/shared/types/api.ts` (strictly additive: widen `Role` to `"admin" | "organizer" | "coordinator" | "volunteer"`, add Wave 1 Event & Account types, optional `account_link_status?: "linked" | "unlinked"` and `account_id?: string | null` on `Volunteer`)
  - `frontend/src/shared/api/client.ts` (strictly additive: active `event_id` store `getActiveEventId()` / `setActiveEventId()` automatically appending `?event_id=` when `activeEventId !== "evt_default"` on event-scoped requests, without breaking existing callers)
  - `frontend/src/shared/api/endpoints.ts` (strictly additive typed wrappers for all 14 Wave 1 endpoints in `docs/api-contract.md`)
  - `frontend/src/shared/auth/AuthContext.tsx` (strictly additive: handle `"admin"` in `homePathForRole` -> `"/admin/accounts"`)
  - `frontend/src/app/providers.tsx` (strictly additive: wrap `<EventProvider>`)
  - `frontend/src/app/routes.tsx` (strictly additive routes: `/events`, `/events/:eventId`, and `/admin/accounts` wrapped in `<RequireRole roles={["admin"]}>`)
  - `frontend/src/shared/ui/AppShell.tsx` (minimal structural nav update ONLY: add `admin` to `NAV_BY_ROLE` / `ROLE_LABELS`, add `Events` link, and render compact active-event pill using existing CSS variables)
  - `frontend/src/features/auth/LoginPage.tsx` (additive `Admin` 1-click demo role button `admin` / `admin123` + type-widening for `Role`)
  - `frontend/src/features/import/ImportPage.tsx` and `frontend/src/features/import/VolunteersDirectory.tsx` (small additive active-event badge + optional `Linked` / `Guest (unlinked)` badge when `account_link_status` is present)
  - **New files to create:**
    - `frontend/src/shared/auth/EventContext.tsx`
    - `frontend/src/features/events/index.ts`
    - `frontend/src/features/events/EventsCatalogPage.tsx`
    - `frontend/src/features/events/EventDetailPage.tsx`
    - `frontend/src/features/events/EventEditorModal.tsx`
    - `frontend/src/features/events/EventStaffModal.tsx`
    - `frontend/src/features/admin/index.ts`
    - `frontend/src/features/admin/AdminAccountsPage.tsx`
    - `frontend/src/features/admin/AccountCrudModal.tsx`
    - `frontend/src/features/admin/AccountsCsvImportModal.tsx`
    - `frontend/src/features/admin/PromoteGuestModal.tsx`
- **Untouched / single-owner paths (decision gate required before any edit):**
  - `backend/**` (owned by `feat/v3-w1-accounts` and `feat/v3-w1-events`)
  - `frontend/src/index.css` (designer-owned theme tokens and `@media print`)
  - `frontend/src/shared/ui/Button.tsx`, `Card.tsx`, `Input.tsx`, `Modal.tsx`, `Mascot.tsx`, `MetricCard.tsx`, `StatusBadge.tsx`, `ErrorBanner.tsx`, `EmptyState.tsx`, `LoadingState.tsx`, `PageHeader.tsx`, `ToastProvider.tsx`
  - `frontend/package.json`, `frontend/package-lock.json`, `frontend/vite.config.ts`, `frontend/tsconfig.json`, `start.py`, `docs/**`
- **Code and repo invariants:**
  - Plain English UI copy; raw CSV/API values rendered verbatim.
  - Use `AvailabilityStatus` literal `"valid"` (never `"parsed"`).
  - All interactive targets `>= 44px` with zero horizontal scroll at `360px` width.
  - All mutating buttons show disabled/loading state while requests are in flight.
  - **No hand-typed metrics:** report verbatim command output only.
  - **Frozen stack:** React 18+, Vite, TypeScript (`strict`), React Router v6, Tailwind CSS, existing `package.json` dependencies only.
  - Commit in small logical steps (one commit per numbered workstream).

## 2. Goal, Grounding, and Settled Decisions

Build the complete V3 Wave 1 frontend experience (`REQ-V3-01`..`04`): a searchable Event Catalog with volunteer enrollment, an Event Detail & Editor console featuring the `missing_fields[]` completeness checklist and staff assignment, an Admin Accounts Console (CRUD, suspension, bulk CSV account import, 1-click guest roster promotion), and seamless active-event switching — all strictly compatible with existing M1/M2 screens on `evt_default`.

### Baseline Snapshot

- `main @ b7e10e9` (`v2.0-stable`): `npx tsc --noEmit` exits `0`, `npm run build` exits `0` (`dist/assets/index-CR8u6ngh.js 552.34 kB`); `Role` currently only has `"organizer" | "coordinator" | "volunteer"`; routes cover `/login`, `/schedule`, `/my-schedule`, `/import`, `/shifts`, `/checkin`, `/checkin/:shiftId`.

### Settled Decisions (Do Not Re-Research)

- **Transparent `evt_default` behavior:** When `activeEventId === "evt_default"`, do not pollute URLs with `?event_id=evt_default`; attach `?event_id=<id>` only when another event is active (skip on `/events*` and `/admin/*` paths).
- **Variant A visibility:** Organizers see the `Linked` / `Guest (unlinked)` pill in `VolunteersDirectory.tsx`, with no button to create platform accounts. Only `admin` sees `/admin/accounts` and the `Promote to account` action.
- **Keep existing client-side extras intact:** Do NOT alter QR Check-in, `PublicSchedulePage` print/CSV export, `QuickSwapModal`, `CsvMergeModal`, or the bee mascot.

## 3. Ordered Workstreams

Execute in strict order: `0 -> 1 -> 2 -> 3`. Commit after each numbered workstream.

### 0. Wave 1 Types, Active-Event Context, Client Helper, Routing & Nav

- Update `frontend/src/shared/types/api.ts`: widen `Role` to include `"admin"`; add `EventStatus`, `EventSummary`, `EventDetail`, `EventCreateRequest`, `EventUpdateRequest`, `EventStaffMember`, `EventStaffPutRequest`, `PlatformAccount`, `AccountCreateRequest`, `AccountUpdateRequest`, `AccountsImportReport`, `PromoteAccountResponse`; add optional `account_id?: string | null` and `account_link_status?: "linked" | "unlinked"` to `Volunteer`.
- Update `frontend/src/shared/api/client.ts`: add module-level `getActiveEventId()` / `setActiveEventId(id)` (persisting only non-PII `event_id` in memory/`localStorage`, defaulting to `"evt_default"`), auto-appending `?event_id=` when non-default on event-scoped requests (not `/admin/*`, `/auth/*`, or `/events` catalog).
- Update `frontend/src/shared/api/endpoints.ts`: add typed wrappers for all 14 Wave 1 endpoints in `docs/api-contract.md`:
  - Accounts (`admin`): `listAccounts`, `createAccount`, `updateAccount`, `importAccountsCsv`, `promoteGuestVolunteer`.
  - Events: `listEvents`, `getEvent`, `createEvent`, `updateEvent`, `deleteEvent`, `approveEvent`, `setEventStaff`, `enrollInEvent`, `unenrollFromEvent`.
- Create `frontend/src/shared/auth/EventContext.tsx` and wrap `<EventProvider>` inside `frontend/src/app/providers.tsx`.
- Update `frontend/src/shared/auth/AuthContext.tsx` (`homePathForRole("admin") -> "/admin/accounts"`).
- Update `frontend/src/app/routes.tsx` with `/events`, `/events/:eventId`, and `/admin/accounts` (`<RequireRole roles={["admin"]}>`).
- Update `frontend/src/shared/ui/AppShell.tsx` (nav items and role label ONLY, reusing existing CSS variables — zero restyling): add `admin` entries (`Accounts`, `Events`, `Schedule`), add `Events` link for `organizer`/`coordinator`/`volunteer`/`public`, and show a compact active-event badge when `activeEventId !== "evt_default"` linking to `/events`.
- Update `frontend/src/features/auth/LoginPage.tsx`: add `Admin` 1-click demo card (`admin` / `admin123`, badge `Governance`) and widen local `navigateAfterLogin` role union to `Role`.
- Verify `npx tsc --noEmit` passes before starting Workstream 1.

### 1. Event Catalog & Search (`frontend/src/features/events/EventsCatalogPage.tsx`)

- **New files:** `frontend/src/features/events/index.ts`, `frontend/src/features/events/EventsCatalogPage.tsx`, `frontend/src/features/events/EventEditorModal.tsx`.
- Search bar (`search`), filters (`location`, `day`, `category`, `beginner_friendly` toggle, `status` filter visible to `admin`/`organizer`).
- Event cards showing title, dates, location, `beginner_friendly` tag, `completeness_percent` bar (staff view), status badge, and actions:
  - **Open Event** (`/events/:eventId`);
  - **Set Active Event** (switches `EventContext` for `organizer`/`coordinator` so `/import`, `/shifts`, `/checkin`, `/schedule` scope to it);
  - **Enroll / Leave** (`volunteer` only, handling `409 ALREADY_ENROLLED` and `409 HAS_CHECKINS` via `ErrorBanner`/`ToastProvider`).
- **Create Event** button (`admin` and `organizer`) opening `EventEditorModal.tsx`.
- Handle `404` gracefully when run standalone before `feat/v3-w1-events` merges (clear non-crashing empty/info state).

### 2. Event Detail, Completeness Checklist & Staff Assignment

- **New files:** `frontend/src/features/events/EventDetailPage.tsx`, `frontend/src/features/events/EventStaffModal.tsx`.
- Show event details, status, `beginner_friendly` badge, venue text address & `assembly_point`, and compact staff summary (zero volunteer PII).
- **Completeness panel (`admin` and assigned `organizer`):** progress bar (`completeness_percent%`) and highlighted list of `missing_fields[]` with plain-English labels (e.g., *Missing assembly point*, *No coordinator assigned*, *Uncovered shifts*) and 1-click **Edit Event** / **Manage Staff** / **Go to Shifts** actions.
- **Admin approval controls:** `Publish`, `Move to Draft`, `Archive` buttons (`POST /api/v1/admin/events/{event_id}/approve`).
- **Safe Delete / Archive modal** calling `DELETE /api/v1/events/{event_id}` (never `window.confirm`).
- `EventStaffModal.tsx`: pick `organizer` / `coordinator` accounts (loaded from `GET /api/v1/admin/accounts`) and optional `post_key`, calling `PUT /api/v1/events/{event_id}/staff`.

### 3. Admin Accounts Console & Roster Link Badges

- **New files:** `frontend/src/features/admin/index.ts`, `frontend/src/features/admin/AdminAccountsPage.tsx`, `frontend/src/features/admin/AccountCrudModal.tsx`, `frontend/src/features/admin/AccountsCsvImportModal.tsx`, `frontend/src/features/admin/PromoteGuestModal.tsx`.
- `AdminAccountsPage.tsx`: search + `role` + `status` filters, KPI counts (Total / Active / Suspended / Organizers), clean mobile-first cards (`>= 44px` buttons, zero horizontal scroll at `360px`).
- `AccountCrudModal.tsx`: create & edit account (`username`, `password`, `role`, `display_name`, optional `email`/`phone`/`bio`), `Suspend` / `Reactivate` confirmation, handling `409 ACCOUNT_EXISTS` and `422 VALIDATION_ERROR`.
- `AccountsCsvImportModal.tsx`: upload CSV to `POST /api/v1/admin/accounts/import` and display `{ created, skipped, conflicts, warnings }` report cleanly (`400 INVALID_CSV` via `ErrorBanner`).
- `PromoteGuestModal.tsx`: enter/pick `event_id` + `volunteer_id` to call `POST /api/v1/admin/events/{event_id}/volunteers/{volunteer_id}/promote-account`, handling `404`/`409 ACCOUNT_EXISTS`.
- Small additive updates to `frontend/src/features/import/ImportPage.tsx` (show active event name/ID badge) and `frontend/src/features/import/VolunteersDirectory.tsx` (render subtle `Linked` or `Guest` status pill strictly when `v.account_link_status` is present).

### Parallel Decoupling

- Build strictly against the JSON contract in `docs/api-contract.md` (`## V3 Platform Endpoints` — Wave 1).
- Do not hardcode fake business success when backend routes return `404`; render an honest `ErrorBanner` / notice stating the V3 Wave 1 backend endpoint is not available yet.
- Do not touch any backend file.

## 4. Targets and Stop-Gates

- **Build & type safety:** `npx tsc --noEmit` exits `0`; `npm run build` exits `0`.
- **Design freeze floor:** `git diff --name-only main...HEAD -- frontend/src/index.css backend/ frontend/package.json frontend/package-lock.json` returns empty output, and zero visual primitive files inside `frontend/src/shared/ui/` (other than `AppShell.tsx`) are modified.
- **PII & hygiene floor:** `0` references to `.pii`, `is_minor`, `localhost:8000`, `127.0.0.1`, `"parsed"`, `window.alert`, `window.confirm`, `window.prompt` in forbidden locations.
- **Stop-gates (mandatory):**
  - If a required UX element seems to require editing `frontend/src/index.css`, another `shared/ui/` primitive, or `backend/**`, stop at a decision gate with the exact minimal diff.
  - If any Wave 1 endpoint shape in `docs/api-contract.md` is ambiguous, stop and ask instead of inventing undocumented fields.
  - If any subtask stalls > 30 minutes, stop and escalate with measured options.

## 5. Verification, Negative Tests, and Evidence

Run frontend checks from CWD `frontend/`, backend sanity from `backend/`, and boundary checks from repo root:

1. Typecheck & build (`frontend/`): `npx tsc --noEmit` and `npm run build`.
2. Boundary & static grep (repo root):
   - `git diff --check`
   - `git diff --name-only main...HEAD -- backend/ frontend/src/index.css frontend/package.json frontend/package-lock.json` (must be empty)
   - `git diff --name-only main...HEAD -- frontend/src/shared/ui/` (must be empty or ONLY `frontend/src/shared/ui/AppShell.tsx`)
   - Confirm `0` occurrences of `.pii` or `is_minor` in `frontend/src/features/events/`, `frontend/src/features/checkin/`, `frontend/src/features/schedule/`.
   - Confirm `0` occurrences of `window.alert`, `window.confirm`, `window.prompt`, `localhost:8000`, `127.0.0.1`, `"parsed"` in `frontend/src/`.
3. Backend non-regression (`backend/`): `.venv/bin/python -m pytest -q`.
4. Live smoke check (after `feat/v3-w1-accounts` and `feat/v3-w1-events` are available, or note under `NOT RUN` with exact reason if executed standalone): test `/login` (`Admin`), `/admin/accounts` (CRUD + suspend + CSV import), `/events` (search + `beginner_friendly` + enroll), `/events/:eventId` (`missing_fields[]` + approve + staff), and zero horizontal scroll at `360px`.

### Verification Evidence (PR Description / Handoff Summary — Script Output Only)

| Check | Result | Count / Metric | Evidence Command (CWD) |
| :--- | :--- | :--- | :--- |
| Typecheck | | | `npx tsc --noEmit` (`frontend/`) |
| Production build | | | `npm run build` (`frontend/`) |
| Design & backend freeze | | | `git diff --name-only main...HEAD -- backend/ frontend/src/index.css frontend/package.json` (repo root) |
| Static PII / anti-pattern grep | | | grep checks (repo root) |
| Live `360px` / `1280px` smoke check | | | Browser verification or `NOT RUN` with reason |

### Cross-Team Handoff Note

Include a short PR note listing:
- Exact route paths added (`/events`, `/events/:eventId`, `/admin/accounts`);
- Any minor request/response field mismatch noticed while wiring against `docs/api-contract.md`;
- Confirmation that `evt_default` remains default with zero impact on existing M1/M2 workflows.

## 6. Don't

- Do NOT modify `backend/**`, `frontend/src/index.css`, `frontend/package.json`, `frontend/package-lock.json`, `frontend/vite.config.ts`, `frontend/tsconfig.json`, `start.py`, or `docs/**`.
- Do NOT restyle any `frontend/src/shared/ui/` primitive besides adding navigation items in `AppShell.tsx`.
- Do NOT add custom hex colors, gradients, or hardcoded Tailwind palette classes inside `frontend/src/features/`.
- Do NOT render volunteer PII or `is_minor` in `features/events/`, `features/checkin/`, or `features/schedule/`.
- Do NOT report unexecuted live browser flows as passed; mark them `NOT RUN`.

## 7. Delivery and Honest Handoff

1. **Pre-handoff checks:** `git diff --check` and `git status --short` (repo root), `npx tsc --noEmit` and `npm run build` (`frontend/`).
2. **Honest reporting:** Paste verbatim command outputs into the verification table; list any unexecuted check under `NOT RUN`.
3. **Git / PR handoff:** Commit workstreams `0 -> 1 -> 2 -> 3` to `feat/v3-w1-frontend`, push to `origin/feat/v3-w1-frontend`, and open a PR into `main`. **Do not merge your own PR**, even if all checks are green.
