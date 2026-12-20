# Task V3-W3-FRONTEND: Venue & Post Maps (Zero-Key Iframe), Staff Profiles, P2P Swap Board, Daily Route Puzzle & Dismissible Mascot Guide

> **Hard Guards (read before planning):**
> - **Design-system preservation:** `frontend/src/index.css` and all visual primitives in `frontend/src/shared/ui/` (`Button.tsx`, `Card.tsx`, `Input.tsx`, `Modal.tsx`, `Mascot.tsx`, `MetricCard.tsx`, `StatusBadge.tsx`, `ErrorBanner.tsx`, `EmptyState.tsx`, `LoadingState.tsx`, `PageHeader.tsx`, `ToastProvider.tsx`) are **strictly frozen** — compose all new screens solely from these primitives with zero custom hex colors and zero inline theme overrides. Only minimal structural updates inside `frontend/src/shared/ui/AppShell.tsx` are permitted (keep mobile bottom nav `<= 5` tabs with `>= 44px` touch targets and zero horizontal scroll at `360px`).
> - **Responsibility boundary:** Frontend only (`frontend/src/**`). Do NOT edit `backend/**`, `frontend/package.json`, `frontend/package-lock.json`, `frontend/vite.config.ts`, `frontend/tsconfig.json`, `start.py`, or `docs/**`.
> - **Zero paid map SDKs, zero new packages, and strict PII barrier:** Embed maps strictly via free `<iframe src={embed_url} loading="lazy" referrerPolicy="no-referrer-when-downgrade" />` paired with always-visible text address, `assembly_point`, and `Open in Google Maps` external link offline fallback. Never render volunteer `.pii`, `email`, `phone`, `age`, or `is_minor` in `frontend/src/features/maps/`, `frontend/src/features/staff/`, or `frontend/src/features/community/`.
> - **Coordinator check-in protection:** The optional 3-step onboarding guide MUST NEVER auto-open for `coordinator`, `admin`, or `organizer`, and MUST NEVER render on `/checkin*` routes.

**Repository:** `NELL_DEV` (local monorepo, `origin` on GitHub)
**Baseline:** `main @ ccff2f3` (V3 Waves 1–2 merged + demo dossier fix; `99 passed, 1 warning` backend pytest; frontend `tsc --noEmit` & `npm run build` green)
**Status:** This contract specifies future work; it does not mean the work is implemented or tested.
**Owner / Branch:** Person 3 (Frontend) | `feat/v3-w3-frontend`
**Parallel In-Flight Branches:** `feat/v3-w3-maps-profiles` (Person 1 — Backend A) and `feat/v3-w3-swap-puzzle` (Person 2 — Backend B)

Read first: `docs/api-contract.md` (`## V3 Platform Endpoints` — Wave 3 + Conventions), `docs/requirements.md` (`REQ-V3-09`..`12`), `docs/ufd.md` (`UC-25`..`28`), `frontend/src/shared/types/api.ts`, `frontend/src/shared/api/client.ts`, `frontend/src/shared/api/endpoints.ts`, `frontend/src/app/routes.tsx`, `frontend/src/shared/ui/AppShell.tsx`, `frontend/src/shared/ui/Mascot.tsx`, `frontend/src/features/events/EventDetailPage.tsx`, `frontend/src/features/schedule/MySchedulePage.tsx`.

---

## 1. Responsibility Boundary and Invariants

- **Owned paths (you may edit or create):**
  - `frontend/src/shared/types/api.ts` (strictly additive Wave 3 types)
  - `frontend/src/shared/api/endpoints.ts` (strictly additive typed wrappers for all 10 Wave 3 endpoints)
  - `frontend/src/app/routes.tsx` (strictly additive routes: `/staff/:accountId` and `/community`)
  - `frontend/src/shared/ui/AppShell.tsx` (minimal structural update ONLY: header `44px` `?` guide button + `Community` link for `volunteer`, keeping mobile bottom nav `<= 5` tabs at `360px`)
  - `frontend/src/features/events/EventDetailPage.tsx` (additive `<EventMapSection>` and staff card links to `/staff/${member.account_id}` plus `Edit My Profile` button for `organizer`/`coordinator`)
  - `frontend/src/features/schedule/MySchedulePage.tsx` (additive `Find Replacement` button + reason modal on `pending` shifts, quick link to `/community`, and compact venue map link to `/events/${activeEventId}`)
  - **New files to create:**
    - `frontend/src/features/maps/index.ts`
    - `frontend/src/features/maps/EventMapSection.tsx`
    - `frontend/src/features/maps/PostLocationModal.tsx`
    - `frontend/src/features/staff/index.ts`
    - `frontend/src/features/staff/StaffProfilePage.tsx`
    - `frontend/src/features/staff/EditMyProfileModal.tsx`
    - `frontend/src/features/community/index.ts`
    - `frontend/src/features/community/CommunityPage.tsx`
    - `frontend/src/features/community/SwapBoardPanel.tsx`
    - `frontend/src/features/community/DailyRoutePuzzle.tsx`
    - `frontend/src/features/community/OnboardingGuideModal.tsx`
- **Untouched / single-owner paths (decision gate required before any edit):**
  - `backend/**` (owned by `feat/v3-w3-maps-profiles` and `feat/v3-w3-swap-puzzle`)
  - `frontend/src/index.css` (designer-owned theme tokens and `@media print`)
  - `frontend/src/shared/ui/Button.tsx`, `Card.tsx`, `Input.tsx`, `Modal.tsx`, `Mascot.tsx`, `MetricCard.tsx`, `StatusBadge.tsx`, `ErrorBanner.tsx`, `EmptyState.tsx`, `LoadingState.tsx`, `PageHeader.tsx`, `ToastProvider.tsx`
  - `frontend/src/shared/api/client.ts` (already exempts `/events*`, `/staff/`, and `/community/`)
  - `frontend/package.json`, `frontend/package-lock.json`, `frontend/vite.config.ts`, `frontend/tsconfig.json`, `start.py`, `docs/**`
- **Code and repo invariants:**
  - Plain English UI copy; raw API values rendered verbatim.
  - Use `AvailabilityStatus` literal `"valid"` (never `"parsed"`).
  - All interactive targets `>= 44px` with zero horizontal scroll at `360px` width.
  - All mutating buttons show disabled/loading state while requests are in flight.
  - Zero `window.alert`, `window.confirm`, `window.prompt`, `localhost:8000`, or `127.0.0.1`.
  - Send `null` cleanly for cleared optional fields per Rule 6 of `docs/backend-contracts.md`.
  - **No hand-typed metrics:** report verbatim command output only.
  - **Frozen stack:** React 18+, Vite, TypeScript (`strict`), React Router v6, Tailwind CSS, existing `package.json` dependencies only.
  - Commit in small logical steps (one commit per numbered workstream).

## 2. Goal, Grounding, and Settled Decisions

Build the complete V3 Wave 3 frontend experience (`REQ-V3-09`..`12`): zero-key Google Maps `iframe` venue & post maps with offline fallback, public staff profiles with self-service editor, peer-to-peer Shift Swap Board, daily `5x5` LinkedIn Zip-style route puzzle inside an isolated Community hub, and a dismissible 3-step mascot onboarding guide.

### Baseline Snapshot

- `main @ ccff2f3`: `npx tsc --noEmit` and `npm run build` pass cleanly; `frontend/src/shared/api/client.ts` already exempts `/events*`, `/staff/`, and `/community/` in `shouldAttachEventId(path)`.
- `frontend/src/shared/ui/Mascot.tsx` already provides `<Mascot pose="welcome" | "empty" | "success" />`.

### Settled Decisions (Do Not Re-Research)

- **Click-to-load mobile map `iframe`:** Always display text `location_name`, `address`, `assembly_point`, and the `Open in Google Maps` link immediately. Render the `<iframe src={embed_url} />` behind a `Show Interactive Map` button (or toggle) so slow/offline phones never block page rendering.
- **Mobile bottom bar stays `<= 5` tabs:** Keep every role's mobile bottom navigation at `<= 5` tabs so `360px` has zero crowding or horizontal overflow. For `volunteer`, keep `Events`, `My Shifts`, `Community`, `Trainings`, `Schedule` on bottom nav and surface `Charter` via desktop nav + compact secondary link inside `AppShell.tsx` / header or `CommunityPage.tsx` (matching the existing `organizer` secondary link pattern).
- **Isolated Community tab & safe onboarding:** Keep `DailyRoutePuzzle` strictly inside `/community` (never on check-in or schedule screens). Auto-open `OnboardingGuideModal` once ONLY for `volunteer` outside `/checkin*` when `localStorage.getItem("nell_v3_onboarding_dismissed") !== "1"`; allow manual open via header `?` button for any role.
- **Validate avatar URL display:** Render `<img>` for `avatar_url` only when it starts with `https://`, `http://`, or single `/` (with `onError` fallback to initials badge).

## 3. Ordered Workstreams

Execute in strict order: `0 -> 1 -> 2 -> 3`. Commit after each numbered workstream.

### 0. Wave 3 Types, Endpoints, Routes & Minimal `AppShell.tsx` Updates

- Update `frontend/src/shared/types/api.ts`: add `MapPointSummary`, `EventPostMapItem`, `EventMapResponse`, `PostLocationUpdateRequest`, `StaffCuratedEvent`, `StaffProfile`, `StaffProfileUpdateRequest`, `SwapRequestItem`, `SwapRequestsListResponse`, `SwapRequestCreateRequest`, `SwapRequestCreateResponse`, `SwapRequestCancelResponse`, `SwapRequestAcceptResponse`, `PuzzleWaypoint`, `DailyPuzzleResponse`, `PuzzleCompleteRequest`, `PuzzleCompleteResponse`.
- Update `frontend/src/shared/api/endpoints.ts`: add typed wrappers for all 10 Wave 3 endpoints matching `docs/api-contract.md`:
  - Maps & Profiles: `getEventMap`, `updatePostLocation`, `getStaffProfile`, `updateMyStaffProfile`.
  - Swap Board & Puzzle: `listSwapRequests`, `createSwapRequest`, `cancelSwapRequest`, `acceptSwapRequest`, `getDailyPuzzle`, `completeDailyPuzzle`.
- Update `frontend/src/app/routes.tsx`: add `/staff/:accountId` (public/auth) and `/community` (`<RequireRole roles={["volunteer"]}>`).
- Update `frontend/src/shared/ui/AppShell.tsx` (minimal structural update ONLY, zero restyling): add `44px` `?` guide button in header (opening `OnboardingGuideModal` on demand, auto-showing once only for `volunteer` outside `/checkin*`), and add `Community` nav entry for `volunteer` keeping mobile bottom bar `<= 5` tabs.
- Verify `npx tsc --noEmit` exits `0` before starting Workstream 1.

### 1. Venue & Post Maps + Public Staff Profiles

- **New files:** `frontend/src/features/maps/index.ts`, `frontend/src/features/maps/EventMapSection.tsx`, `frontend/src/features/maps/PostLocationModal.tsx`, `frontend/src/features/staff/index.ts`, `frontend/src/features/staff/StaffProfilePage.tsx`, `frontend/src/features/staff/EditMyProfileModal.tsx`.
- `EventMapSection.tsx`: loads `GET /api/v1/events/{event_id}/map`. Shows venue card (`location_name`, `address`, `assembly_point`, `Open in Google Maps` external link) and post selector tabs showing per-post description, `assembly_point`, coordinator link (`/staff/:account_id`), and `Show Interactive Map` button toggling `<iframe src={embed_url} loading="lazy" referrerPolicy="no-referrer-when-downgrade" />` (falling back to venue `embed_url` with a clear caption when a post inherits the venue location). Exposes `Edit Post Location` for `admin` and assigned `organizer`.
- `PostLocationModal.tsx`: edits `post_name`, `description`, `assembly_point`, `maps_query`, `lat`, `lng`, `coordinator_account_id`, sending explicit `null` for cleared fields and rendering `403`/`404`/`422` errors via `ErrorBanner`.
- `StaffProfilePage.tsx`: loads `GET /api/v1/staff/:accountId/profile`. Shows safe avatar image (with initials fallback), role badge, bio, curated events links (`/events/:event_id`), curated posts pills, and `Edit My Profile` button when viewing own profile as `organizer`/`coordinator`. Strictly zero volunteer PII.
- `EditMyProfileModal.tsx`: calls `PATCH /api/v1/staff/me/profile` for `display_name`, `avatar_url`, and `bio` (explicit `null` clears `avatar_url`/`bio`).
- Update `frontend/src/features/events/EventDetailPage.tsx`: mount `<EventMapSection>`, link staff members to `/staff/${member.account_id}`, and show `Edit My Profile` shortcut for `organizer`/`coordinator`.

### 2. P2P Shift Swap Board

- **New files:** `frontend/src/features/community/SwapBoardPanel.tsx`.
- `SwapBoardPanel.tsx`: loads `GET /api/v1/volunteer/swap-requests`. Renders open swap cards with shift day, time, post name, outgoing volunteer name, optional reason, `Take Shift` button (`POST /volunteer/swap-requests/{id}/accept`, handling `409 SWAP_REQUEST_CLOSED`, `409 SHIFT_OVERLAP`, `422 NOT_AVAILABLE` via `ErrorBanner`), and `Cancel Request` button (`DELETE /volunteer/swap-requests/{id}`) when `is_mine` is `true`.
- Update `frontend/src/features/schedule/MySchedulePage.tsx`: add `Find Replacement` button + reason modal on `pending` shifts calling `createSwapRequest` (`POST /volunteer/shifts/{id}/swap-request`, handling `409 CHECKIN_LOCKED` and `409 SWAP_REQUEST_EXISTS`), plus quick links to `/community` and the active event map (`/events/${activeEventId}`).

### 3. Daily Route Puzzle, Community Hub & Dismissible Mascot Guide

- **New files:** `frontend/src/features/community/index.ts`, `frontend/src/features/community/CommunityPage.tsx`, `frontend/src/features/community/DailyRoutePuzzle.tsx`, `frontend/src/features/community/OnboardingGuideModal.tsx`.
- `DailyRoutePuzzle.tsx`: loads `GET /api/v1/community/daily-puzzle`. Renders an interactive `5x5` touch-friendly grid (`>= 44px` cells at `360px` width) where clicking/tapping orthogonally adjacent cells draws one continuous route visiting all 25 cells while hitting numbered waypoints `1..K` in order. Includes `Undo`, `Reset`, moves counter, elapsed timer, automatic submit on valid completion (calling `POST /api/v1/community/daily-puzzle/complete`), `<Mascot pose="success" />` celebration, and best moves/time summary.
- `CommunityPage.tsx`: clean 2-tab volunteer hub (`Shift Swap Board` | `Daily Route Puzzle`) keeping puzzle completely isolated from check-in and schedule screens.
- `OnboardingGuideModal.tsx`: 3-step dismissible modal built on `<Modal>` + `<Mascot pose="welcome" />` covering (1) Browse Events & Shifts, (2) 72h Confirmation & Swap Board, and (3) Trainings & Hours Certificate, with `Back`, `Next`, and `Skip / Don't show again` (persisting `localStorage["nell_v3_onboarding_dismissed"] = "1"`).

### Parallel Decoupling

- Build strictly against `docs/api-contract.md` (`## V3 Platform Endpoints` — Wave 3).
- When running standalone before backend Wave 3 PRs merge, surface backend `404` responses honestly via `ErrorBanner` instead of faking data.
- Do not touch any backend file.

## 4. Targets and Stop-Gates

- **Build & type safety:** `npx tsc --noEmit` exits `0`; `npm run build` exits `0`.
- **Design & backend freeze floor:** `git diff --name-only main...HEAD -- backend/ frontend/src/index.css frontend/package.json frontend/package-lock.json frontend/src/shared/api/client.ts` returns empty output, and `git diff --name-only main...HEAD -- frontend/src/shared/ui/` returns empty output or ONLY `frontend/src/shared/ui/AppShell.tsx`.
- **PII & hygiene floor:** `0` references to `.pii` or `is_minor` in `frontend/src/features/maps/`, `frontend/src/features/staff/`, and `frontend/src/features/community/`; `0` occurrences of `window.alert`, `window.confirm`, `window.prompt`, `localhost:8000`, `127.0.0.1`, or `"parsed"` in `frontend/src/`.
- **Stop-gates (mandatory):**
  - If a required UX flow appears to require editing `frontend/src/index.css`, another `shared/ui/` primitive, or `backend/**`, stop and escalate with the exact minimal diff.
  - If any Wave 3 endpoint shape in `docs/api-contract.md` is ambiguous, stop and ask instead of inventing undocumented fields.
  - If any subtask stalls > 30 minutes, stop and escalate with measured options.

## 5. Verification, Negative Tests, and Evidence

Run frontend checks from CWD `frontend/` and boundary checks from repo root:

1. Typecheck & production build (`frontend/`): `npx tsc --noEmit` and `npm run build`.
2. Boundary & static checks (repo root):
   - `git diff --check`
   - `git diff --name-only main...HEAD -- backend/ frontend/src/index.css frontend/package.json frontend/package-lock.json frontend/src/shared/api/client.ts` (must be empty)
   - `git diff --name-only main...HEAD -- frontend/src/shared/ui/` (must be empty or ONLY `frontend/src/shared/ui/AppShell.tsx`)
   - Confirm `0` occurrences of `.pii` or `is_minor` in `frontend/src/features/maps/`, `frontend/src/features/staff/`, and `frontend/src/features/community/`.
   - Confirm `0` occurrences of `window.alert`, `window.confirm`, `window.prompt`, `localhost:8000`, `127.0.0.1`, `"parsed"` in `frontend/src/`.
3. Live smoke check (after backend Wave 3 PRs merge, or explicitly marked `NOT RUN` with reason if run standalone): verify `/events/evt_default` map fallback & lazy `iframe`, `/staff/:accountId`, `/community` (Swap Board + `5x5` puzzle), `/my-schedule` `Find Replacement`, and `?` onboarding guide at `360px` and `1280px` with zero horizontal scroll.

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
- Exact route paths added (`/staff/:accountId`, `/community`);
- Confirmation that `OnboardingGuideModal` never auto-opens for staff or on `/checkin*`;
- Any minor request/response field mismatch noticed while wiring against `docs/api-contract.md`.

## 6. Don't

- Do NOT modify `backend/**`, `frontend/src/index.css`, `frontend/package.json`, `frontend/package-lock.json`, `frontend/vite.config.ts`, `frontend/tsconfig.json`, `start.py`, or `docs/**`.
- Do NOT restyle any `frontend/src/shared/ui/` primitive besides minimal updates in `AppShell.tsx`.
- Do NOT add Google Maps JS API keys, paid map libraries, or new npm packages.
- Do NOT auto-open the onboarding guide for `coordinator`, `organizer`, or `admin` or on `/checkin*`.
- Do NOT report unexecuted live browser flows as passed; mark them `NOT RUN`.

## 7. Delivery and Honest Handoff

1. **Pre-handoff checks:** `git diff --check` and `git status --short` (repo root), `npx tsc --noEmit` and `npm run build` (`frontend/`).
2. **Honest reporting:** Paste verbatim command outputs into the verification table; list any unexecuted check under `NOT RUN`.
3. **Git / PR handoff:** Commit workstreams `0 -> 1 -> 2 -> 3` to `feat/v3-w3-frontend`, push to `origin/feat/v3-w3-frontend`, and open a PR into `main`. **Do not merge your own PR**, even if all checks are green.
