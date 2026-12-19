# Task V3-W2-FRONTEND: Charter & Complaints, Dossier & Certificate, Trainings Player & Moderation, 72h Confirmation & Notification Filters

> **Hard Guards (read before planning):**
> - **Design-system preservation:** `frontend/src/index.css` and all visual primitives in `frontend/src/shared/ui/` (`Button.tsx`, `Card.tsx`, `Input.tsx`, `Modal.tsx`, `Mascot.tsx`, `MetricCard.tsx`, `StatusBadge.tsx`, `ErrorBanner.tsx`, `EmptyState.tsx`, `LoadingState.tsx`, `PageHeader.tsx`, `ToastProvider.tsx`) are **strictly frozen** — compose all new screens solely from these primitives with zero custom hex colors and zero inline theme overrides. Only minimal structural navigation updates inside `frontend/src/shared/ui/AppShell.tsx` are permitted (keep mobile bottom nav `<= 5` tabs with `>= 44px` touch targets and zero horizontal scroll at `360px`).
> - **Responsibility boundary:** Frontend only (`frontend/src/**`). Do NOT edit `backend/**`, `frontend/package.json`, `frontend/package-lock.json`, `frontend/vite.config.ts`, `frontend/tsconfig.json`, `start.py`, or `docs/**`.
> - **Zero new packages & strict PII barrier:** Install zero new npm packages. Never render `.pii`, `email`, `phone`, `age`, or `is_minor` in governance, trainings, peer dossier, certificate, or notifications UI; render organizer-only dossier PII strictly when `dossier.scope === "organizer"` and `dossier.organizer_event_context?.pii` is present.
> - **No `window.alert/confirm/prompt` or hardcoded hosts:** Use `ErrorBanner`, `ToastProvider`, `Modal`, and `API_BASE = "/api/v1"` exclusively.

**Repository:** `NELL_DEV` (local monorepo, `origin` on GitHub)
**Baseline:** `main @ da809e0` (V3 Wave 1 merged + null-handling fix; `86 passed, 1 warning` backend pytest; frontend `tsc --noEmit` & `npm run build` green)
**Status:** This contract specifies future work; it does not mean the work is implemented or tested.
**Owner / Branch:** Person 3 (Frontend) | `feat/v3-w2-frontend`
**Parallel In-Flight Branches:** `feat/v3-w2-governance` (Person 1 — Backend A) and `feat/v3-w2-trainings-reminders` (Person 2 — Backend B)

Read first: `docs/api-contract.md` (`## V3 Platform Endpoints` — Wave 2 + Conventions), `docs/backend-contracts.md` (Section 2.3 Rules 5–6), `docs/requirements.md` (`REQ-V3-05`..`08`), `docs/ufd.md` (`UC-21`..`24`), `frontend/src/shared/types/api.ts`, `frontend/src/shared/api/client.ts`, `frontend/src/shared/api/endpoints.ts`, `frontend/src/app/routes.tsx`, `frontend/src/shared/ui/AppShell.tsx`, `frontend/src/features/schedule/NotificationsDrawer.tsx`, `frontend/src/features/schedule/MySchedulePage.tsx`, `frontend/src/features/shifts/ShiftCard.tsx`, `frontend/src/features/shifts/ShiftsPage.tsx`, `frontend/src/features/import/VolunteersDirectory.tsx`.

---

## 1. Responsibility Boundary and Invariants

- **Owned paths (you may edit or create):**
  - `frontend/src/shared/types/api.ts` (strictly additive Wave 2 types + optional `confirmation_status`/`confirmed_at` on `Assignment` and volunteer schedule shift items + optional `event_id`/`category`/`shift_id` on `NotificationItem`)
  - `frontend/src/shared/api/client.ts` (strictly additive: update `shouldAttachEventId(path)` to exempt global Wave 2/3 prefixes `/charter`, `/complaints`, `/trainings`, `/staff/`, `/community/`, `/volunteer/me/certificate`)
  - `frontend/src/shared/api/endpoints.ts` (strictly additive typed wrappers for all 16 Wave 2 endpoint calls + optional `event_id` and `category` params on `listNotifications`)
  - `frontend/src/app/routes.tsx` (strictly additive routes: `/charter`, `/complaints`, `/admin/complaints`, `/dossier/:volunteerId`, `/certificate`, `/trainings`, `/trainings/:trainingId`)
  - `frontend/src/shared/ui/AppShell.tsx` (minimal structural navigation update ONLY, keeping mobile bottom nav `<= 5` tabs and reusing existing CSS variables)
  - `frontend/src/features/schedule/NotificationsDrawer.tsx` (additive `category` filter, active-event toggle, and category badge on notification cards)
  - `frontend/src/features/schedule/MySchedulePage.tsx` (additive 72h confirmation badge, `Confirm` / `Can't make it` buttons, and quick links to `/dossier/me` and `/certificate`)
  - `frontend/src/features/shifts/ShiftCard.tsx` and `frontend/src/features/shifts/ShiftsPage.tsx` (additive confirmation status pill per assigned volunteer, highlight `declined` assignments, and `Send 72h / 24h Reminder` modal with PII-free `mailto_digest` copy action)
  - `frontend/src/features/import/VolunteersDirectory.tsx` (additive compact `Dossier` link to `/dossier/${v.id}` on volunteer rows)
  - **New files to create:**
    - `frontend/src/features/governance/index.ts`
    - `frontend/src/features/governance/CharterPage.tsx`
    - `frontend/src/features/governance/ComplaintsPage.tsx`
    - `frontend/src/features/governance/DossierPage.tsx`
    - `frontend/src/features/governance/CertificatePage.tsx`
    - `frontend/src/features/trainings/index.ts`
    - `frontend/src/features/trainings/TrainingsCatalogPage.tsx`
    - `frontend/src/features/trainings/TrainingPlayerPage.tsx`
    - `frontend/src/features/trainings/TrainingEditorModal.tsx`
- **Untouched / single-owner paths (decision gate required before any edit):**
  - `backend/**` (owned by `feat/v3-w2-governance` and `feat/v3-w2-trainings-reminders`)
  - `frontend/src/index.css` (designer-owned theme tokens and `@media print`)
  - `frontend/src/shared/ui/Button.tsx`, `Card.tsx`, `Input.tsx`, `Modal.tsx`, `Mascot.tsx`, `MetricCard.tsx`, `StatusBadge.tsx`, `ErrorBanner.tsx`, `EmptyState.tsx`, `LoadingState.tsx`, `PageHeader.tsx`, `ToastProvider.tsx`
  - `frontend/package.json`, `frontend/package-lock.json`, `frontend/vite.config.ts`, `frontend/tsconfig.json`, `start.py`, `docs/**`
- **Code and repo invariants:**
  - Plain English UI copy; raw API values rendered verbatim.
  - Use `AvailabilityStatus` literal `"valid"` (never `"parsed"`).
  - All interactive targets `>= 44px` with zero horizontal scroll at `360px` width.
  - All mutating buttons show disabled/loading state while requests are in flight.
  - Send `null` (or omit) cleanly for blank optional strings per Rule 6 of `docs/backend-contracts.md`.
  - **No hand-typed metrics:** report verbatim command output only.
  - **Frozen stack:** React 18+, Vite, TypeScript (`strict`), React Router v6, Tailwind CSS, existing `package.json` dependencies only.
  - Commit in small logical steps (one commit per numbered workstream).

## 2. Goal, Grounding, and Settled Decisions

Build the complete V3 Wave 2 frontend experience (`REQ-V3-05`..`08`): Platform Charter & Anonymous Complaints (with `admin` moderation queue), Cross-Event Volunteer Dossier & printable Hours Certificate, Voluntary Anonymous Trainings (catalog, player, quiz, explicit badge opt-in, authoring & AI JSON import, `admin` review), 72h/24h shift reminders with PII-free `mailto_digest` copy, volunteer confirmation controls, and notification category/event filters — all preserving existing M1/M2/V3-W1 workflows and frozen design primitives.

### Baseline Snapshot

- `main @ da809e0`: `npx tsc --noEmit` and `npm run build` pass cleanly; `frontend/src/shared/api/client.ts` exempts `/admin*`, `/auth*`, and `/events*` (except `/events/log`) in `shouldAttachEventId(path)`.
- Routes live in `frontend/src/app/routes.tsx` (root shell component in `frontend/src/app/App.tsx`).

### Settled Decisions (Do Not Re-Research)

- **Global route prefix exemptions (`client.ts`):** Do NOT attach `?event_id=` to `/charter`, `/complaints`, `/complaints/*`, `/trainings`, `/trainings/*`, `/staff/*`, `/community/*`, or `/volunteer/me/certificate`. Continue attaching `?event_id=` when non-default to event-scoped calls including `/volunteers/*/dossier`, `/shifts/*/reminders`, `/volunteer/shifts/*/confirm`, and `/notifications`.
- **Complaint targets endpoint:** Load complaint recipients strictly from `GET /api/v1/complaints/targets` — never call `admin`-only `/api/v1/admin/accounts` from complaint forms.
- **Anonymous opt-in badge default:** In `TrainingPlayerPage.tsx`, the `Show badge on my dossier` toggle MUST default to `false` (strictly reflecting `caller_show_badge` once completed).
- **Neutral dossier presentation:** Never display star ratings, leaderboards, or negative scoring in `DossierPage.tsx`; display neutral `newcomer` / `active` / `mentor` tier badges only.

## 3. Ordered Workstreams

Execute in strict order: `0 -> 1 -> 2 -> 3`. Commit after each numbered workstream.

### 0. Wave 2 Types, Client Exemptions, Endpoints, Routing & Minimal Nav

- Update `frontend/src/shared/types/api.ts`: add `CharterDocument`, `ComplaintCategory`, `ComplaintStatus`, `ComplaintTargetRole`, `ComplaintTarget`, `ComplaintItem`, `ComplaintCreateRequest`, `ComplaintCreateResponse`, `ComplaintUpdateRequest`, `PeerDossier`, `OrganizerEventContext`, `VolunteerDossier`, `VolunteerCertificate`, `TrainingStatus`, `TrainingCard`, `TrainingQuizQuestion`, `TrainingContent`, `TrainingSummary`, `TrainingDetail`, `TrainingCreateRequest`, `TrainingUpdateRequest`, `TrainingReviewRequest`, `TrainingCompleteRequest`, `TrainingCompleteResponse`, `ConfirmationStatus`, `ReminderKind`, `ShiftReminderResponse`, `ShiftConfirmResponse`, `NotificationCategory`. Add optional `confirmation_status?: ConfirmationStatus` and `confirmed_at?: string | null` to `Assignment` and volunteer schedule shift items. Add optional `event_id?: string`, `category?: NotificationCategory`, and `shift_id?: string | null` to `NotificationItem`.
- Update `frontend/src/shared/api/client.ts`: add `/charter`, `/complaints`, `/trainings`, `/staff/`, `/community/`, and `/volunteer/me/certificate` exemptions to `shouldAttachEventId(path)`.
- Update `frontend/src/shared/api/endpoints.ts`: add typed wrappers matching `docs/api-contract.md`:
  - Governance: `getCharter`, `updateCharter`, `listComplaintTargets`, `submitComplaint`, `listAdminComplaints`, `updateAdminComplaint`, `getVolunteerDossier`, `getMyCertificate`.
  - Trainings: `listTrainings`, `getTraining`, `createTraining`, `updateTraining`, `reviewTraining`, `completeTraining`.
  - Reminders/Confirmation: `sendShiftReminders`, `confirmVolunteerShift`.
  - Extend `listNotifications` params with optional `event_id?: string` and `category?: NotificationCategory`.
- Update `frontend/src/app/routes.tsx`: add `/charter` (public/auth), `/complaints` (authenticated), `/admin/complaints` (`<RequireRole roles={["admin"]}>`), `/dossier/:volunteerId` (authenticated, supporting `/dossier/me`), `/certificate` (`<RequireRole roles={["volunteer"]}>`), `/trainings` (public/auth), and `/trainings/:trainingId` (public/auth).
- Update `frontend/src/shared/ui/AppShell.tsx` (navigation entries ONLY, zero restyling): keep mobile bottom bar `<= 5` tabs per role (`admin`: Accounts, Events, Trainings, Charter, Schedule; `volunteer`: Events, My Shifts, Trainings, Charter, Schedule; `coordinator`: Events, Check-in, Trainings, Charter, Schedule; `public`: Events, Trainings, Charter, Schedule, Sign In; `organizer`: keep 5 mobile core tabs Events, Import, Shifts, Check-in, Schedule, and expose Trainings + Charter in desktop top nav plus compact secondary header links on mobile so `360px` never overflows).
- Verify `npx tsc --noEmit` exits `0` before Workstream 1.

### 1. Governance, Anonymous Complaints, Dossier & Certificate

- **New files:** `frontend/src/features/governance/index.ts`, `frontend/src/features/governance/CharterPage.tsx`, `frontend/src/features/governance/ComplaintsPage.tsx`, `frontend/src/features/governance/DossierPage.tsx`, `frontend/src/features/governance/CertificatePage.tsx`.
- `CharterPage.tsx`: loads `GET /api/v1/charter`, renders Markdown cleanly as readable sections with version badge and updated timestamp; shows `Edit Charter` modal for `admin` (`PUT /api/v1/admin/charter`); links prominently to `/complaints` (and `/admin/complaints` for `admin`).
- `ComplaintsPage.tsx`: anonymous submission form loading targets via `GET /api/v1/complaints/targets`, with clear notice that complaints targeting `admin` are `organizer`-only and append-only; handles `403 FORBIDDEN`, `404 ACCOUNT_NOT_FOUND`, and `422 VALIDATION_ERROR` via `ErrorBanner`. When role is `admin` (on `/admin/complaints` or moderation tab), shows moderation queue (`GET /api/v1/admin/complaints`) with status/role filters and status/note update (`PATCH /api/v1/admin/complaints/{id}`), surfacing `403 SELF_MODERATION_FORBIDDEN` explicitly.
- `DossierPage.tsx`: loads `GET /api/v1/volunteers/:volunteerId/dossier` (supporting `"me"`). Renders neutral `newcomer` / `active` / `mentor` tier pill, `total_verified_hours`, `events_count`, `completed_shifts_count`, and opted-in training badges. Renders `organizer_event_context` (notes, preferred post, shifts in event, and optional `pii`) **strictly** when `scope === "organizer"`.
- `CertificatePage.tsx`: loads `GET /api/v1/volunteer/me/certificate` and renders a clean print-friendly verified hours certificate reusing existing `@media print` / `.no-print` rules plus `Print / Save PDF` (`window.print()`). Zero third-party PII.
- Update `frontend/src/features/import/VolunteersDirectory.tsx`: add compact `Dossier` link (`/dossier/${v.id}`) on each volunteer row without changing existing Linked/Guest badges or PII guards.

### 2. Voluntary Anonymous Trainings & AI JSON Import

- **New files:** `frontend/src/features/trainings/index.ts`, `frontend/src/features/trainings/TrainingsCatalogPage.tsx`, `frontend/src/features/trainings/TrainingPlayerPage.tsx`, `frontend/src/features/trainings/TrainingEditorModal.tsx`.
- `TrainingsCatalogPage.tsx`: search + category filter (+ status filter for `admin`/`organizer`), cards displaying title, duration, category, `completion_count`, `Completed` / `Badge visible` pills, and status badge (`pending_approval` / `draft` / `rejected`). Exposes `Create Training` for `admin`/`organizer` and `Pending Review` filter for `admin`.
- `TrainingPlayerPage.tsx`: step-by-step card reader (`Previous` / `Next` `>= 44px` buttons), optional interactive quiz with immediate score feedback after submit, explicit opt-in `Show badge on my dossier` toggle defaulting to `false` (calling `POST /api/v1/trainings/{id}/complete`), plus `Edit` button for `admin`/authoring `organizer` and `Approve` / `Reject` moderation panel (`review_note`) for `admin` when `status === "pending_approval"`.
- `TrainingEditorModal.tsx`: form editor for metadata + cards/quiz, plus an `Import AI JSON` tab (paste or upload `.json` file) with client-side `schema_version: 1` structure preview and clear rendering of `422 INVALID_TRAINING_SCHEMA` error details.

### 3. 72h/24h Reminders, Volunteer Confirmation & Notification Filters

- Update `frontend/src/features/schedule/NotificationsDrawer.tsx`: add `category` select (`All`, `shift`, `confirmation`, `staffing_alert`, `swap`, `training`, `governance`, `system`), `Active event only` toggle passing `event_id` when enabled, and compact category badge per notification card.
- Update `frontend/src/features/schedule/MySchedulePage.tsx`: render `confirmation_status` badge (`Unconfirmed` / `Confirmed` / `Declined`) per shift, large `>= 44px` `Confirm` and `Can't make it` buttons calling `confirmVolunteerShift` (disabled when `checkin_status !== "pending"` with clear lock notice; surfaces `409 CONFIRMATION_LOCKED`), plus quick links to `/dossier/me` and `/certificate`.
- Update `frontend/src/features/shifts/ShiftCard.tsx` and `frontend/src/features/shifts/ShiftsPage.tsx`: render compact confirmation status pill per assigned volunteer on `ShiftCard` (highlighting `declined` rows so organizer can swap immediately), and add a `Send Reminder` button/modal calling `sendShiftReminders` (`confirmation_72h` or `reminder_24h`) and displaying the PII-free `mailto_digest` (`subject`, `body`, `recipients_count`) with 1-click `Copy Text` button and `Open Mail Client` (`mailto:`) link.

### Parallel Decoupling

- Build strictly against `docs/api-contract.md` (`## V3 Platform Endpoints` — Wave 2).
- When running standalone before `feat/v3-w2-governance` or `feat/v3-w2-trainings-reminders` merges, surface backend `404` responses honestly via `ErrorBanner` instead of faking data.
- Do not touch any backend file.

## 4. Targets and Stop-Gates

- **Build & type safety:** `npx tsc --noEmit` exits `0`; `npm run build` exits `0`.
- **Design & backend freeze floor:** `git diff --name-only main...HEAD -- backend/ frontend/src/index.css frontend/package.json frontend/package-lock.json` returns empty output, and `git diff --name-only main...HEAD -- frontend/src/shared/ui/` returns empty output or ONLY `frontend/src/shared/ui/AppShell.tsx`.
- **PII & hygiene floor:** `0` references to `.pii` or `is_minor` in `frontend/src/features/trainings/`, `frontend/src/features/schedule/`, `frontend/src/features/governance/CharterPage.tsx`, `frontend/src/features/governance/ComplaintsPage.tsx`, and `frontend/src/features/governance/CertificatePage.tsx`; `0` occurrences of `window.alert`, `window.confirm`, `window.prompt`, `localhost:8000`, `127.0.0.1`, or `"parsed"` in `frontend/src/`.
- **Stop-gates (mandatory):**
  - If a required UX flow appears to require editing `frontend/src/index.css`, another `shared/ui/` primitive, or `backend/**`, stop and escalate with the exact minimal diff.
  - If any Wave 2 endpoint shape in `docs/api-contract.md` is ambiguous, stop and ask instead of inventing undocumented fields.
  - If any subtask stalls > 30 minutes, stop and escalate with measured options.

## 5. Verification, Negative Tests, and Evidence

Run frontend checks from CWD `frontend/` and boundary checks from repo root:

1. Typecheck & production build (`frontend/`): `npx tsc --noEmit` and `npm run build`.
2. Boundary & static checks (repo root):
   - `git diff --check`
   - `git diff --name-only main...HEAD -- backend/ frontend/src/index.css frontend/package.json frontend/package-lock.json` (must be empty)
   - `git diff --name-only main...HEAD -- frontend/src/shared/ui/` (must be empty or ONLY `frontend/src/shared/ui/AppShell.tsx`)
   - Confirm `0` occurrences of `window.alert`, `window.confirm`, `window.prompt`, `localhost:8000`, `127.0.0.1`, `"parsed"` in `frontend/src/`.
3. Live smoke check (after backend Wave 2 PRs merge, or explicitly marked `NOT RUN` with reason if run standalone): verify `/charter`, `/complaints`, `/admin/complaints`, `/dossier/me`, `/certificate`, `/trainings`, `/trainings/:id`, `/my-schedule` confirmation buttons, `/shifts` reminder digest modal, and `NotificationsDrawer` category filter at `360px` and `1280px` with zero horizontal scroll.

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
- Exact route paths added (`/charter`, `/complaints`, `/admin/complaints`, `/dossier/:volunteerId`, `/certificate`, `/trainings`, `/trainings/:trainingId`);
- Confirmation that `shouldAttachEventId` exempts all global Wave 2/3 prefixes;
- Any minor request/response field mismatch noticed while wiring against `docs/api-contract.md`.

## 6. Don't

- Do NOT modify `backend/**`, `frontend/src/index.css`, `frontend/package.json`, `frontend/package-lock.json`, `frontend/vite.config.ts`, `frontend/tsconfig.json`, `start.py`, or `docs/**`.
- Do NOT restyle any `frontend/src/shared/ui/` primitive besides minimal navigation updates in `AppShell.tsx`.
- Do NOT add custom hex colors, gradients, or hardcoded Tailwind palette classes inside `frontend/src/features/`.
- Do NOT call `/api/v1/admin/accounts` from `ComplaintsPage.tsx` (use `/api/v1/complaints/targets`).
- Do NOT render unexecuted live browser flows as passed; mark them `NOT RUN`.

## 7. Delivery and Honest Handoff

1. **Pre-handoff checks:** `git diff --check` and `git status --short` (repo root), `npx tsc --noEmit` and `npm run build` (`frontend/`).
2. **Honest reporting:** Paste verbatim command outputs into the verification table; list any unexecuted check under `NOT RUN`.
3. **Git / PR handoff:** Commit workstreams `0 -> 1 -> 2 -> 3` to `feat/v3-w2-frontend`, push to `origin/feat/v3-w2-frontend`, and open a PR into `main`. **Do not merge your own PR**, even if all checks are green.
