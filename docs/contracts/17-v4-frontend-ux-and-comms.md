# Task 17: V4 Frontend UX, Snow Toggle, Public Privacy, Modal Stability, Covers, and Email Outbox

> **Hard Guards (read before planning):**
> - **Responsibility boundary:** You own ONLY the frontend implementation listed in Section 1 on branch `feat/v4-frontend-ux` branched from `origin/main @ 858e00c`. Do NOT touch `backend/`, `contracts/`, `scripts/`, `docs/`, `data/`, `start.py`, `README.md`, `frontend/package.json`, `frontend/package-lock.json`, `frontend/src/app/routes.tsx`, `frontend/src/app/App.tsx`, or `frontend/src/shared/auth/`.
> - **Zero new packages & strict design-system invariants:** Use existing React 18, TypeScript 5.6, Vite 5.4, Tailwind CSS 3.4, and `lucide-react` (`strokeWidth={1.75}`). Preserve all `Nordic Spruce Almanac` rules: single elevation (never border + shadow together), `0` legacy CSS vars, `0` `border-l-`/`accent=` stripes, `0` Tailwind `var(--...)]/[0-9]` opacity suffixes, `0` raw Tailwind palette classes (`slate-*`/`gray-*`/`blue-*`), `0` emojis, `text-[length:var(--text-h1)]`/`--text-display` typography, `APP_MODE=clean` zero-flash, and sterile `/checkin*` (zero snow, zero hero, zero mascot, zero `?` guide button).
> - **Database and server safety:** Never touch `backend/data/event.db`. Use isolated temp SQLite (`VOLUNTEER_DB_PATH=/tmp/nell_v4_fe_check.db`) for live browser verification and remove it afterward. Do not kill existing user processes on ports `8000` or `5173`.
> - **Merge order:** Parallel with Contract 16 (`feat/v4-backend-hardening`). **PR 16 merges FIRST**, then rebase `feat/v4-frontend-ux` onto updated `main` and verify `backend/.venv/bin/python scripts/check_contracts.py` reports `5/5 PASS`.

**Repository:** `NELL_DEV` (`git@github.com:stalimeast-debug/NELL_DEV.git`)
**Baseline:** `origin/main @ 858e00c` (PR #19 `feat/nordic-spruce-design` merged; `frontend/src/shared/ui/Modal.tsx` and `frontend/src/shared/ui/Drawer.tsx` focus fix `d61ce76` included)
**Status:** This contract specifies future work; it does not mean the work is implemented or tested.
**Owner / Branch:** Frontend Owner | `feat/v4-frontend-ux` (parallel with Contract 16 `feat/v4-backend-hardening` — zero file overlap)

Read first: `docs/requirements.md` (section 8, `V4-R1`..`V4-R9`), `docs/ufd.md` (section 7, `UC-29`..`UC-32`), `docs/contracts/16-v4-backend-hardening-and-comms.md` (exact backend API seam), `frontend/src/shared/types/api.ts`, `frontend/src/shared/api/endpoints.ts`, `frontend/src/shared/ui/ThemeContext.tsx`, `frontend/src/shared/ui/WinterGarlandHero.tsx`, `frontend/src/shared/ui/AppShell.tsx`, `frontend/src/shared/ui/NotificationsDrawer.tsx`, `frontend/src/features/auth/LoginPage.tsx`, `frontend/src/features/schedule/PublicSchedulePage.tsx`, `frontend/src/features/schedule/MySchedulePage.tsx`, `frontend/src/features/events/EventsCatalogPage.tsx`, `frontend/src/features/events/EventDetailPage.tsx`, `frontend/src/features/events/EventEditorModal.tsx`, `frontend/src/features/events/EventStaffModal.tsx`, `frontend/src/features/shifts/ShiftsPage.tsx`, `frontend/src/features/shifts/ShiftCard.tsx`, `frontend/src/features/shifts/CandidatePickerModal.tsx`, `frontend/src/features/admin/AdminAccountsPage.tsx`, `frontend/src/features/admin/AccountCrudModal.tsx`, `frontend/src/features/governance/ComplaintsPage.tsx`.

---

## 1. Responsibility Boundary and Invariants

- **Owned existing files (you may edit):**
  - `frontend/src/shared/types/api.ts`
  - `frontend/src/shared/api/endpoints.ts`
  - `frontend/src/shared/ui/ThemeContext.tsx`
  - `frontend/src/shared/ui/WinterGarlandHero.tsx`
  - `frontend/src/shared/ui/AppShell.tsx`
  - `frontend/src/shared/ui/NotificationsDrawer.tsx`
  - `frontend/src/features/auth/LoginPage.tsx`
  - `frontend/src/features/schedule/PublicSchedulePage.tsx`
  - `frontend/src/features/schedule/MySchedulePage.tsx`
  - `frontend/src/features/events/EventsCatalogPage.tsx`
  - `frontend/src/features/events/EventDetailPage.tsx`
  - `frontend/src/features/events/EventEditorModal.tsx`
  - `frontend/src/features/events/EventStaffModal.tsx`
  - `frontend/src/features/shifts/ShiftsPage.tsx`
  - `frontend/src/features/shifts/ShiftCard.tsx`
  - `frontend/src/features/shifts/CandidatePickerModal.tsx`
  - `frontend/src/features/admin/AdminAccountsPage.tsx`
  - `frontend/src/features/admin/AccountCrudModal.tsx`
  - `frontend/src/features/governance/ComplaintsPage.tsx`
- **New files to create (5 exact paths):**
  - `frontend/public/events/covers/festival.svg`
  - `frontend/public/events/covers/community.svg`
  - `frontend/public/events/covers/outdoors.svg`
  - `frontend/public/events/covers/conference.svg`
  - `frontend/src/features/admin/EmailOutboxPanel.tsx`
- **Untouched / single-owner paths (decision gate required before any edit):**
  - `backend/` (owned by parallel Contract 16 `feat/v4-backend-hardening`)
  - `contracts/`, `scripts/`, `docs/`, `data/`, `start.py`, `README.md`
  - `frontend/package.json`, `frontend/package-lock.json`, `frontend/src/app/routes.tsx`, `frontend/src/app/App.tsx`, `frontend/src/shared/auth/`, `frontend/src/styles/`
  - `frontend/src/shared/ui/Modal.tsx` and `frontend/src/shared/ui/Drawer.tsx` (focus-trap fix `d61ce76` is already on `main` — do NOT revert `[open]` + `onCloseRef`)
- **Code and repo invariants:**
  - From `frontend/`: `npx tsc --noEmit && npm run build` exits `0` with `0` errors and `0` Vite/CSS warnings.
  - All 5 static Nordic Spruce hygiene greps remain `0` hits across owned paths.
  - After rebasing onto merged PR 16: from repo root, `backend/.venv/bin/python scripts/check_contracts.py` reports `5/5 PASS`.
  - **No hand-typed metrics:** every check count, pixel measurement, and build output in the PR description comes verbatim from executed commands.
  - **Frozen stack:** React 18, TypeScript 5.6, Vite 5.4, Tailwind CSS 3.4. Work in a separate git worktree if running multiple agents locally. Commit one logical step per numbered workstream.

---

## 2. Goal, Grounding, and Settled Decisions

Resolve all frontend UX, privacy, navigation, modal-drift, role-form, and cover-image gaps identified in V4 review (`V4-R1`..`V4-R9`) against the exact Contract 16 API seam while preserving 100% of `Nordic Spruce Almanac` visual invariants.

### Verified Baseline Bugs (Reproduce First)

1. **Snow toggle requires double interaction:** `frontend/src/shared/ui/ThemeContext.tsx` and `frontend/src/shared/ui/WinterGarlandHero.tsx` split theme (`themeMode`) and animation (`snowPaused`) into two controls; toggling `standard -> newyear` can fail to restart the canvas smoothly without clicking `Pause snow` twice.
2. **Admin top nav shows `Schedule` instead of `Complaints`:** `frontend/src/shared/ui/AppShell.tsx` (`NAV_BY_ROLE.admin`) points admins to `/schedule` where aggregate event metrics read `Hours planned` / `Hours worked`, while `/admin/complaints` is buried in the footer.
3. **Demo volunteer picker cannot switch volunteers:** `frontend/src/features/auth/LoginPage.tsx` stores `selectedDemoVolunteerId` in local state (`line 104`) but never passes it into `login()`, so clicking the Volunteer demo card always signs in as `v_001`.
4. **Adding volunteers/staff drifts modal downward:** `frontend/src/features/shifts/CandidatePickerModal.tsx` sets `loading=true` after every assign (collapsing the list into `<LoadingState>` and changing modal height); `frontend/src/features/events/EventStaffModal.tsx` grows indefinitely without a bounded scrollable staff list.
5. **Account edit form ignores role:** `frontend/src/features/admin/AccountCrudModal.tsx` displays staff-only `Avatar URL` and `Bio` even when `role === "volunteer"`, while hiding `Email` and `Phone` during Edit (`!isEdit`).
6. **Public schedule shows names anonymously & events lack post filter/covers:** `frontend/src/features/schedule/PublicSchedulePage.tsx` lacks event selector, `By Event` / `By Day` grouping, and redacted-roster display; `frontend/src/features/events/EventsCatalogPage.tsx` has no `post` filter and no optional cover images.

### Settled Decisions (Do Not Re-Research)

- **Single snow control:** Remove `snowPaused`, `setSnowPaused`, and the `Pause snow` button entirely. `newyear` always animates snow unless OS `prefers-reduced-motion: reduce` is active; `standard` renders clean daylight with zero `<canvas>`.
- **Anonymous Public Schedule:** When `data.roster_redacted === true`, show ONLY shift times, posts, coverage counts (`assigned_count / max_volunteers`), and aggregate `Event Planned Hours` / `Event Worked Hours` — zero names, zero initials, zero individual check-ins.
- **Keep `frontend/src/app/routes.tsx` frozen:** Add `Email Outbox` as a tab (`Accounts` | `Email Outbox`) inside `frontend/src/features/admin/AdminAccountsPage.tsx` instead of adding a new route.
- **Offline vector cover presets:** Ship 4 bespoke Nordic Spruce Almanac SVG covers (`1200x675`, `16:9`, `<= 15 KB` each) under `frontend/public/events/covers/` so organizers/admins get immediate polished imagery with zero internet dependency.

### Parallel Decoupling — Exact Shared API Seam (Locked with Contract 16)

Implement these exact shapes in `frontend/src/shared/types/api.ts` and `frontend/src/shared/api/endpoints.ts` (note: `scripts/check_contracts.py` Gate 2 validates exact paths once PR 16 merges):

- `LoginRequest`: add `volunteer_id?: string | null;`
- `ConfirmationStatus`: `"invited" | "unconfirmed" | "confirmed" | "declined"`
- `PublicScheduleResponse`: add `roster_redacted?: boolean;`
- `PublicScheduleShift` (and `ShiftWithAssignments` items in `public/schedule`): add `event_id?: string; event_title?: string;`
- `getPublicSchedule(params?: { event_id?: string; all_events?: boolean }): Promise<PublicScheduleResponse>` -> `GET /api/v1/public/schedule`
- `listEvents(params?: { ..., post?: string })` -> `GET /api/v1/events`
- `EventSummary` / `EventDetail` / `EventCreateRequest` / `EventUpdateRequest`: add `cover_image_url?: string;`
- `uploadEventCover(eventId: string, file: File): Promise<EventDetail>` -> `POST /api/v1/events/${encodeURIComponent(eventId)}/cover` (`FormData` field `"file"`)
- `deleteEventCover(eventId: string): Promise<EventDetail>` -> `DELETE /api/v1/events/${encodeURIComponent(eventId)}/cover`
- `confirmVolunteerShift(shiftId: string, payload: { status: "confirmed" | "declined"; reason?: string; release_slot?: boolean })` -> `POST /api/v1/volunteer/shifts/${encodeURIComponent(shiftId)}/confirm`
- `unassignVolunteer(shiftId: string, volunteerId: string, reason?: string)` -> `DELETE /api/v1/shifts/${encodeURIComponent(shiftId)}/assignments/${encodeURIComponent(volunteerId)}?reason=...`
- `EmailOutboxItem` (`id`, `event_id`, `recipient_email`, `recipient_name`, `category`, `subject`, `body`, `status: "outbox" | "queued" | "sent" | "failed"`, `error_message`, `created_at`, `sent_at`)
- `listEmailOutbox(params?: { status?: string; category?: string; event_id?: string; limit?: number }): Promise<{ total: number; items: EmailOutboxItem[] }>` -> `GET /api/v1/admin/email-outbox`
- `resendEmailOutbox(emailId: number): Promise<EmailOutboxItem>` -> `POST /api/v1/admin/email-outbox/${emailId}/resend`

---

## 3. Ordered Workstreams

Execute in strict order: `0 -> 1 -> 2 -> 3 -> 4 -> 5`. Commit after each numbered workstream.

### 0. Shared Types and API Endpoints Sync

- Update `frontend/src/shared/types/api.ts` and `frontend/src/shared/api/endpoints.ts` strictly matching the Shared API Seam in Section 2.
- Verify `frontend/src/shared/api/endpoints.ts` keeps every existing function signature backward-compatible (all new parameters optional).

### 1. Single Snow Toggle and Admin Navigation

- **`frontend/src/shared/ui/ThemeContext.tsx`:** Remove `snowPaused` and `setSnowPaused`. Keep `themeMode` (`"newyear" | "standard"`, persisted in `localStorage` key `"nell_almanac_theme_mode"`), `setThemeMode`, and `toggleThemeMode`.
- **`frontend/src/shared/ui/WinterGarlandHero.tsx`:**
  - Remove the `Pause snow` button completely.
  - Keep automatic `window.matchMedia("(prefers-reduced-motion: reduce)")` detection (when true, render a single crisp static frame with zero `requestAnimationFrame` loop).
  - Fix canvas restart on `standard -> newyear` toggle: ensure `buildScene()` and `tick` initialize inside `requestAnimationFrame` after `<canvas>` mounts and re-sync smoothly on `ResizeObserver` (so toggling off and back on always animates on the first click).
- **`frontend/src/shared/ui/AppShell.tsx`:**
  - In `NAV_BY_ROLE.admin`, replace the `Schedule` nav item with `Complaints` (`to: "/admin/complaints"`, `Flag` icon from `lucide-react`, `strokeWidth={1.75}`). Preserve fixed masthead height (`56px` mobile / `64px` desktop) and `>= 44px` control heights.

### 2. Public Schedule Privacy, Grouping, and Event Post Filter

- **`frontend/src/features/schedule/PublicSchedulePage.tsx`:**
  - Rename ledger KPI labels from `Hours planned` / `Hours worked` to **`Event Planned Hours`** and **`Event Worked Hours`**.
  - Add an event selector (`All events` + published events loaded from `listEvents()`) wired to `getPublicSchedule({ event_id, all_events })`.
  - Add a **`By Day` / `By Event`** grouping toggle (default `By Day` for single event, `By Event` when `All events` is selected).
  - When `data.roster_redacted === true` (anonymous visitor): hide volunteer names, initials, and individual statuses; show shift coverage counts (`assigned_count / max_volunteers`) and a calm inline privacy notice (`"Individual names and check-in statuses are hidden for public visitors. Sign in to view your team roster."`).
  - When authenticated (`roster_redacted === false`): display teammate names (still zero PII).
- **`frontend/src/features/events/EventsCatalogPage.tsx`:**
  - Add a **`Post`** filter input (e.g., `"Registration, Logistics..."`) wired to `listEvents({ post })`, plus clear-filter handling matching existing search/location/category controls.

### 3. Optional Event Cover Presets, Upload, and Display

- **Create 4 offline SVG presets (`1200x675`, `16:9`, `<= 15 KB` each, Nordic Spruce Almanac palette — deep spruce, birch, lantern gold, berry red, crisp geometric risograph aesthetic, zero external URLs or scripts):**
  - `frontend/public/events/covers/festival.svg`
  - `frontend/public/events/covers/community.svg`
  - `frontend/public/events/covers/outdoors.svg`
  - `frontend/public/events/covers/conference.svg`
- **`frontend/src/features/events/EventEditorModal.tsx`:**
  - Add an optional **Cover Image** section (never required):
    - 4 clickable preset thumbnails (`/events/covers/festival.svg`, `/events/covers/community.svg`, `/events/covers/outdoors.svg`, `/events/covers/conference.svg`) with active ring highlight.
    - File upload button (`accept="image/jpeg,image/png,image/webp"`, client check `<= 2 MB`): uploads immediately via `uploadEventCover(event.id, file)` when editing an existing event, or queues the `File` to upload right after `createEvent` resolves.
    - Optional `https://` image URL text input.
    - Live `aspect-[16/9]` preview + **`Remove cover`** button (calls `deleteEventCover(event.id)` for uploaded covers or clears URL).
- **`frontend/src/features/events/EventsCatalogPage.tsx` and `frontend/src/features/events/EventDetailPage.tsx`:**
  - Render `event.cover_image_url` inside an `aspect-[16/9] w-full overflow-hidden object-cover` banner (top of `Card variant="ticket"` on catalog; clean framed visual on detail page) ONLY when non-empty.
  - Attach `onError` handler per image to gracefully hide broken external URLs without empty gray boxes. Keep cards clean and typographic when no cover is set.

### 4. Demo Volunteer Switcher, Modal Scroll Stability, Role-Aware `AccountCrudModal`, and `Email Outbox`

- **`frontend/src/features/auth/LoginPage.tsx`:**
  - Pass `selectedDemoVolunteerId` into `login("volunteer", "volunteer123", selectedDemoVolunteerId)` when clicking the Volunteer demo card (keep `APP_MODE=clean` zero-flash behavior untouched: no demo cards, no picker, no `/auth/demo-volunteers` request).
  - Show the currently selected volunteer's name directly in the Volunteer demo card copy (`"Enter as <Name>"` or helper line) so switching volunteers in the dropdown visibly updates and logs directly into that volunteer in 1 click.
- **`frontend/src/features/shifts/CandidatePickerModal.tsx`:**
  - Eliminate modal jump/drift: keep the search bar and capacity alert pinned (`shrink-0`) above a bounded scrollable candidate container (`max-h-[45vh] overflow-y-auto`).
  - On `handleAssign`: optimistically remove the assigned candidate from `candidates` immediately, call `onAssigned()`, and refresh candidates silently in the background (`silent = true`) WITHOUT flipping `loading` to `true` or collapsing the list into `<LoadingState>`.
- **`frontend/src/features/events/EventStaffModal.tsx`:**
  - Pin the `"Add staff member"` form (`shrink-0`) above a bounded scrollable `"Assigned staff"` list (`max-h-[38vh] overflow-y-auto`) so adding staff never pushes the modal taller or scrolls the form away.
- **`frontend/src/features/admin/AccountCrudModal.tsx`:**
  - Make the form strictly **role-aware**:
    - Show **`Email`** and **`Phone`** in BOTH Create and Edit modes for all roles.
    - When `role === "volunteer"`: HIDE staff-only **`Avatar URL`** and **`Bio`** fields.
    - When `role === "organizer" || role === "coordinator" || role === "admin"`: show **`Avatar URL`** and **`Bio`** (+ `Grant super-admin privileges` checkbox on `admin` create).
  - Confirm continuous typing in every field works with zero focus loss (leveraging `d61ce76` `[open]` + `onCloseRef` in `frontend/src/shared/ui/Modal.tsx`).
- **New file `frontend/src/features/admin/EmailOutboxPanel.tsx` + `frontend/src/features/admin/AdminAccountsPage.tsx`:**
  - Add a clean 2-tab switcher (`Accounts` | `Email Outbox`) inside `frontend/src/features/admin/AdminAccountsPage.tsx`.
  - In `frontend/src/features/admin/EmailOutboxPanel.tsx`: load `listEmailOutbox({ status, category })`, render status filter chips (`All`, `outbox`, `sent`, `failed`), category filter, scrollable message table/cards, read-only message body preview `Modal`, and `Resend` button calling `resendEmailOutbox(item.id)` with toast feedback.

### 5. Opt-In `invited` Shifts, Removal Reason Modal, and `Contest removal`

- **`frontend/src/features/schedule/MySchedulePage.tsx`:**
  - Handle `confirmation_status === "invited"` with a clear `StatusBadge` (`Invited`) and prominent **`Accept Shift`** (`confirmVolunteerShift(id, { status: "confirmed" })`) and **`Decline`** (opens concise modal with optional reason and sends `{ status: "declined", reason, release_slot: true }`) buttons (`min-h-[44px]`).
  - Hide Confirm / Decline / Drop buttons whenever `checkin_status !== "pending"` OR the event's `end_date` is strictly before today. Show a calm `"Completed"` / `"Event ended"` badge instead.
  - Ensure the Open Shifts section has `id="open-shifts"` so `Find replacement shift` links scroll smoothly to it.
- **`frontend/src/features/shifts/ShiftCard.tsx` and `frontend/src/features/shifts/ShiftsPage.tsx`:**
  - Show `confirmed` vs `invited` counts/badges on assigned volunteers where `confirmation_status` is present.
  - Disable Remove button when `checkin_status === "present" || checkin_status === "late"` (with clear tooltip/label explaining check-in lock).
  - Clicking Remove on an unchecked-in volunteer opens a compact confirmation `Modal` requiring a removal `reason` (`>= 5` characters) before calling `unassignVolunteer(shift.id, volunteer.id, reason.trim())`.
- **`frontend/src/shared/ui/NotificationsDrawer.tsx` and `frontend/src/features/governance/ComplaintsPage.tsx`:**
  - For `category === "shift_removed"` notifications inside `frontend/src/shared/ui/NotificationsDrawer.tsx`, render two compact action buttons: **`Find replacement shift`** (navigates to `/my-schedule#open-shifts` and closes drawer) and **`Contest removal`** (navigates to `/complaints` with router `state: { prefillCategory: "removal_dispute", prefillText: ... }` containing shift ID and organizer reason).
  - In `frontend/src/features/governance/ComplaintsPage.tsx`, read optional `location.state` prefill once on mount to populate the complaint textarea cleanly (still editable, zero PII auto-injected).

---

## 4. Targets and Stop-Gates

- **Quantitative targets and non-regression floors:**
  - `npx tsc --noEmit` (`frontend/`): `0` errors.
  - `npm run build` (`frontend/`): `0` errors, `0` Vite/CSS warnings.
  - Static Nordic Spruce hygiene greps across owned paths (`frontend/src/styles/`, `frontend/src/shared/ui/`, `frontend/src/features/`): `0` legacy CSS vars, `0` `border-l-`/`accent=`, `0` `var(--...)]/[0-9]`, `0` raw TW palette classes, `0` emojis, `0` unprefixed `text-[var(--text-(display|h1))]`.
  - Responsive matrix (`360px` / `768px` / `1280px`): `0px` horizontal overflow, masthead locked (`56px` / `64px`), `/checkin*` sterile (`0` canvas, `0` mascot, `0` `?` button, `>= 52px` attendance buttons).
  - Post-rebase contract check: `backend/.venv/bin/python scripts/check_contracts.py` → `5/5 PASS`.
- **Stop-gates (mandatory):**
  - If any screen requires changing a backend endpoint signature or frozen `frontend/src/app/routes.tsx`, stop at a **decision gate** and coordinate with Contract 16 rather than editing `backend/` or `frontend/src/app/routes.tsx`.
  - If `npm run build` emits CSS/Tailwind warnings, fix the syntax before handing off.
  - If any subtask stalls for more than `30` minutes, stop and escalate with measured options.

---

## 5. Verification, Negative Tests, and Evidence

1. **Static and build checks:**
   - From `frontend/`: `npx tsc --noEmit && npm run build`.
   - From repo root: `git diff --check` and frozen-path check: `git diff --name-only origin/main...HEAD -- backend/ contracts/ scripts/ docs/ data/ start.py README.md frontend/package.json frontend/package-lock.json frontend/src/app/routes.tsx frontend/src/app/App.tsx frontend/src/shared/auth/ frontend/src/styles/` (must be empty).
   - Static hygiene greps (expect `0` hits on all 5 checks + `0` `snowPaused` / `Pause snow` refs).
   - After PR 16 is merged and rebased: `backend/.venv/bin/python scripts/check_contracts.py` (`5/5 PASS`).
2. **Live browser checks (against temporary DB `VOLUNTEER_DB_PATH=/tmp/nell_v4_fe_check.db`, cleaned up afterward):**
   - Anonymous `/schedule`: confirm zero volunteer names, zero initials, zero check-in statuses, `Event Planned Hours` / `Event Worked Hours` labels, and `By Event` / `By Day` toggle.
   - `Winter Mode -> Standard Mode -> Winter Mode` toggle on `/events`: confirm zero `Pause snow` button and snow canvas animates again on the very first click back to `newyear`.
   - `APP_MODE=demo` `/login`: select volunteer #2 in dropdown -> click Volunteer card -> confirm `/my-schedule` loads volunteer #2 (not `v_001`). Confirm `APP_MODE=clean` shows zero demo controls and zero `/demo-volunteers` requests.
   - `CandidatePickerModal`: assign 3 volunteers in a row -> confirm list never collapses to `<LoadingState>` and scroll/modal position stays steady.
   - `AccountCrudModal`: type a multi-word string continuously without focus loss; select `volunteer` -> confirm `Avatar URL` and `Bio` are hidden while `Email` and `Phone` are visible in Edit mode; select `organizer` -> confirm `Avatar URL` and `Bio` appear.
   - `admin` masthead: confirm `Complaints` link replaces `Schedule`; open `Email Outbox` tab in `/admin/accounts` and preview an outbox message.
   - Opt-in & removal: confirm `invited` shift shows `Accept Shift` / `Decline`; confirm completed/past shift hides Confirm/Decline/Drop; confirm Remove button is disabled on `present`/`late` and opens required-reason modal on `pending`; confirm `shift_removed` notification shows `Find replacement shift` and `Contest removal` prefilling `/complaints`.
   - Event covers: apply preset SVG, upload valid PNG/JPEG, verify `aspect-[16/9]` rendering on `/events` and `/events/:eventId`, and verify broken `https://` URL hides cleanly via `onError`.

### Evidence Table (PR Description and Final Handoff Summary — Command Output Only)

| Check / Metric | Baseline | After | Target | Evidence Command (CWD) |
| :--- | :--- | :--- | :--- | :--- |
| TypeScript & Vite build | `0` err, `0` warn | | `0` err, `0` warn | `npx tsc --noEmit && npm run build` (`frontend/`) |
| Static Nordic Spruce greps (5 checks) | `0` hits | | `0` hits | `git grep` (`repo root`) |
| `snowPaused` / `Pause snow` refs | Present | | `0` hits | `git grep` (`repo root`) |
| Contract seam suite (post-rebase on PR 16) | `5/5 PASS` | | `5/5 PASS` | `backend/.venv/bin/python scripts/check_contracts.py` (`repo root`) |
| Frozen-path check | `0` edits | | `0` edits | `git diff --name-only origin/main...HEAD -- ...` (`repo root`) |
| Browser checks (public privacy, snow, switcher, modals, covers, outbox) | Not run | | All pass | Headless/live browser run |

---

## 6. Don't

- Do NOT modify `backend/`, `contracts/`, `scripts/`, `docs/`, `data/`, `start.py`, `README.md`, `frontend/package.json`, `frontend/package-lock.json`, `frontend/src/app/routes.tsx`, `frontend/src/app/App.tsx`, `frontend/src/shared/auth/`, or `frontend/src/styles/`.
- Do NOT revert the `d61ce76` `[open]` + `onCloseRef` focus fix in `frontend/src/shared/ui/Modal.tsx` or `frontend/src/shared/ui/Drawer.tsx`.
- Do NOT install new npm packages.
- Do NOT reintroduce `Pause snow`, raw Tailwind palette classes, `border-l-*`/`accent=` stripes, unprefixed `text-[var(--text-h1)]`, emojis, PII on non-organizer screens, or volunteer star ratings.
- Do NOT touch `backend/data/event.db`, `.agents/`, or `qa_verification/`.

---

## 7. Delivery and Honest Handoff

1. **Pre-handoff checks:**
   - From `frontend/`: `npx tsc --noEmit && npm run build`.
   - From repo root: `git diff --check`, frozen-path diff check, static hygiene greps, and (once rebased on PR 16) `backend/.venv/bin/python scripts/check_contracts.py`.
2. **Honest reporting:** Report verbatim command outputs and list every unexecuted check explicitly under `NOT RUN` with the reason (e.g., if running before PR 16 merges, note backend-dependent browser checks against live APIs as `NOT RUN` until rebase).
3. **Git / PR handoff:** Commit each numbered workstream (`0 -> 5`) on `feat/v4-frontend-ux`, push to `origin`, and open a PR against `main` stating clearly that **PR 16 merges first**. **Do not merge your own PR**, even if all checks are green.
