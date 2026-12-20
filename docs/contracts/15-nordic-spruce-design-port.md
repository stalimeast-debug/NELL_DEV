# Task 15: Port Nordic Spruce Almanac Design System to Production Frontend

> **Hard Guards (read before planning):**
> - **Responsibility boundary:** You own ONLY the visual layer on branch `feat/nordic-spruce-design` branched from latest `main` (`origin/main @ a498d52`): `frontend/index.html`, `frontend/tailwind.config.js`, `frontend/src/index.css`, `frontend/src/app/providers.tsx` (adding `ThemeProvider` only), `frontend/public/mascot/mascot-welcome.jpg`, `frontend/public/mascot/mascot-empty.jpg`, `frontend/public/mascot/mascot-success.jpg`, the 3 new CSS files under `frontend/src/styles/`, `frontend/src/shared/ui/` (new Almanac primitives, `ThemeContext`, and restyled existing shared UI wrappers), and visual/layout restyling across `frontend/src/features/`.
> - **Strict read-only reference:** `/home/thr/Desktop/update_design` is strictly read-only. Never create, edit, move, or delete any file under `/home/thr/Desktop/update_design`.
> - **Frozen business logic, contracts, and packages:** Do NOT modify `backend/`, `contracts/`, `scripts/`, `docs/`, `data/`, `start.py`, `README.md`, `frontend/package.json`, `frontend/package-lock.json`, `frontend/src/shared/api/`, `frontend/src/shared/auth/`, `frontend/src/shared/types/`, `frontend/src/shared/utils/`, `frontend/src/app/routes.tsx`, `frontend/src/app/App.tsx`, or `frontend/src/main.tsx`. Zero new npm dependencies (`lucide-react ^1.94.0`, `qrcode ^1.5.4`, `jsqr ^1.4.0`, `tailwindcss ^3.4.15` are already installed).
> - **English-only UI and zero PII leaks:** All visible UI copy remains in English. Never render `email`, `all_emails`, `phone`, or `age` on public, volunteer, coordinator, or Quick Swap screens. Never display volunteer star ratings, scores, or leaderboards.
> - **Sterile check-in zone:** Routes `/checkin` and `/checkin/:shiftId` must strictly have zero snow, zero dark hero band, zero mascot (including `hideMascot` in `NotificationsDrawer`), zero onboarding modal auto-open, `DM Sans` headings (`operateHeading` on modals), attendance buttons `>= 52px` tall, and late-minute chips `>= 44px` tall.
> - **Database and server safety:** Never touch `backend/data/event.db`. When running live browser checks, start the backend with an isolated temporary SQLite path (for example `VOLUNTEER_DB_PATH=/tmp/nell_design_check.db`) and remove it afterward. Do not kill existing user processes on ports `8000` or `5173`.

**Repository:** `NELL_DEV` (local monorepo, `origin` on GitHub)
**Baseline:** `origin/main @ a498d52` (PR #16 `feat/app-mode-seed` and PR #17 `feat/contract-verification` merged; `cd frontend && npx tsc --noEmit` exits `0`; `scripts/check_contracts.py` `5/5 PASS` on `86` OpenAPI operations)
**Status:** This contract specifies future work; it does not mean the work is implemented or tested.
**Owner / Branch:** Frontend Owner | `feat/nordic-spruce-design`

Read first (read-only design kit reference): `/home/thr/Desktop/update_design/PORTING.md`, `/home/thr/Desktop/update_design/DESIGN.md`, `/home/thr/Desktop/update_design/frontend/src/styles/tokens.css`, `/home/thr/Desktop/update_design/frontend/src/styles/base.css`, `/home/thr/Desktop/update_design/frontend/src/styles/almanac.css`, `/home/thr/Desktop/update_design/frontend/src/index.css`, `/home/thr/Desktop/update_design/frontend/src/shared/ui/AppShell.tsx`, `/home/thr/Desktop/update_design/frontend/src/shared/ui/WinterGarlandHero.tsx`, `/home/thr/Desktop/update_design/frontend/src/shared/ui/NotificationsDrawer.tsx`, `/home/thr/Desktop/update_design/frontend/src/features/events/EventsCatalogPage.tsx`, `/home/thr/Desktop/update_design/frontend/src/features/schedule/PublicSchedulePage.tsx`, `/home/thr/Desktop/update_design/frontend/src/features/schedule/MySchedulePage.tsx`, `/home/thr/Desktop/update_design/frontend/src/features/checkin/CheckinDetailPage.tsx`, `/home/thr/Desktop/update_design/frontend/src/features/auth/LoginPage.tsx`, `/home/thr/Desktop/update_design/frontend/src/features/design-system/DesignSystemPage.tsx`.

Read first (production repository): `frontend/index.html`, `frontend/tailwind.config.js`, `frontend/src/index.css`, `frontend/src/app/providers.tsx`, `frontend/src/app/routes.tsx`, `frontend/src/shared/ui/AppShell.tsx`, `frontend/src/shared/ui/ToastProvider.tsx`, `frontend/src/shared/ui/StatusBadge.tsx`, `frontend/src/shared/ui/Card.tsx`, `frontend/src/shared/ui/Input.tsx`, `frontend/src/features/auth/LoginPage.tsx`, `frontend/src/features/schedule/NotificationsDrawer.tsx`, `frontend/src/features/community/OnboardingGuideModal.tsx`.

---

## 1. Responsibility Boundary and Invariants

- **Owned paths (existing files you may edit):**
  - `frontend/index.html`
  - `frontend/tailwind.config.js`
  - `frontend/src/index.css`
  - `frontend/src/app/providers.tsx` (mount `ThemeProvider` only; keep existing provider nesting intact)
  - `frontend/public/mascot/mascot-welcome.jpg`, `frontend/public/mascot/mascot-empty.jpg`, `frontend/public/mascot/mascot-success.jpg` (replace verbatim from `/home/thr/Desktop/update_design/frontend/public/mascot/`)
  - `frontend/src/shared/ui/AppShell.tsx`, `frontend/src/shared/ui/Button.tsx`, `frontend/src/shared/ui/Card.tsx`, `frontend/src/shared/ui/EmptyState.tsx`, `frontend/src/shared/ui/ErrorBanner.tsx`, `frontend/src/shared/ui/Input.tsx`, `frontend/src/shared/ui/LoadingState.tsx`, `frontend/src/shared/ui/Mascot.tsx`, `frontend/src/shared/ui/MetricCard.tsx`, `frontend/src/shared/ui/Modal.tsx`, `frontend/src/shared/ui/PageHeader.tsx`, `frontend/src/shared/ui/StatusBadge.tsx`, `frontend/src/shared/ui/ToastProvider.tsx`
  - Visual and layout restyling across `frontend/src/features/` (`47` `.tsx` files across `admin`, `auth`, `checkin`, `community`, `events`, `governance`, `import`, `maps`, `schedule`, `shifts`, `staff`, `trainings`) without altering API calls, validation rules, auth guards, or business state transitions
- **New files to create (14 exact paths):**
  - `frontend/src/styles/tokens.css`
  - `frontend/src/styles/base.css`
  - `frontend/src/styles/almanac.css`
  - `frontend/src/shared/ui/ThemeContext.tsx`
  - `frontend/src/shared/ui/AlmanacMark.tsx`
  - `frontend/src/shared/ui/PageContainer.tsx`
  - `frontend/src/shared/ui/Dropdown.tsx`
  - `frontend/src/shared/ui/Drawer.tsx`
  - `frontend/src/shared/ui/InlineAlert.tsx`
  - `frontend/src/shared/ui/QrCodeDisplay.tsx`
  - `frontend/src/shared/ui/WinterGarlandHero.tsx`
  - `frontend/src/shared/ui/NotificationsDrawer.tsx`
  - `frontend/src/shared/ui/OnboardingGuideModal.tsx`
  - `frontend/src/shared/ui/index.ts`
- **Untouched / single-owner paths (decision gate required before any edit):**
  - `/home/thr/Desktop/update_design` (read-only reference kit)
  - `backend/`, `contracts/`, `scripts/`, `docs/`, `data/`, `start.py`, `README.md`
  - `frontend/package.json`, `frontend/package-lock.json`, `frontend/tsconfig.json`, `frontend/vite.config.ts`, `frontend/postcss.config.js`
  - `frontend/src/app/App.tsx`, `frontend/src/app/routes.tsx`, `frontend/src/main.tsx`
  - `frontend/src/shared/api/`, `frontend/src/shared/auth/` (including `frontend/src/shared/auth/RequireRole.tsx`, which currently contains `4` Tailwind palette classes on lines `27`, `28`, `31`, and `37` — leave untouched unless approved at a decision gate), `frontend/src/shared/types/`, `frontend/src/shared/utils/`
- **Code and repo invariants:**
  - From working directory `frontend/`: `npx tsc --noEmit && npm run build` exits `0` with `0` TypeScript errors and `0` Vite/CSS warnings.
  - From repo root: `backend/.venv/bin/python scripts/check_contracts.py` stays `5/5 PASS` (zero changes to the backend or `/api/v1` contract seam).
  - Run backend tests and frontend builds sequentially, never concurrently, to avoid CPU-contention timing flakes.
  - **No hand-typed metrics:** every test count, grep count, pixel measurement, and build output in the PR description must come verbatim from executed commands or browser inspections.
  - **Frozen stack:** React 18, TypeScript 5.6, Vite 5.4, Tailwind CSS 3.4, `lucide-react`, `qrcode`, `jsqr`.
  - **One source of truth per concern:** CSS design tokens live exclusively in `frontend/src/styles/tokens.css`; theme state lives exclusively in `frontend/src/shared/ui/ThemeContext.tsx`; notifications polling lives exclusively in the single global `NotificationsDrawer` mounted by `frontend/src/shared/ui/AppShell.tsx`.
  - Commit in small logical steps (one commit per numbered workstream).

---

## 2. Goal, Grounding, and Settled Decisions

Port the `Nordic Spruce Almanac` design system (`newyear` default and `standard` daylight alternate) from `/home/thr/Desktop/update_design/frontend` onto the live production frontend (`frontend/`), applying all five visual archetypes across all `18` production routes while keeping 100% of V3 business logic, RBAC, PII isolation, and `APP_MODE=demo|clean` hardening intact.

### Baseline Grounding (Measured on Production Frontend)

- `frontend/src/features/` contains `47` `.tsx` files (`19,372` lines) importing `frontend/src/shared/ui/` primitives at the following counts: `Button` (`45`), `ErrorBanner` (`40`), `ToastProvider` (`33`), `Card` (`31`), `Input` (`28`), `LoadingState` (`27`), `Modal` (`26`), `EmptyState` (`17`), `PageHeader` (`16`), `StatusBadge` (`9`), `MetricCard` (`9`), `Mascot` (`7`), `AppShell` (`1`).
- Static baseline counts across `frontend/src/` (and owned `frontend/index.html`):
  - `299` references to legacy CSS custom properties (`--text-subtle`, `--surface-elevated`, `--shadow-card`, `--shadow-elevated`, `--success)`, `--warning)`, `--danger)`, `--info)`, `--neutral)`).
  - `35` one-sided border stripes / `Card accent=` usages (`border-l-` or `accent=`).
  - `25` Tailwind v3.4 invalid CSS-variable opacity suffixes (`var(--...)]/[0-9]`).
  - `1` hardcoded Tailwind palette line in owned visual files (`frontend/index.html` line `8`: `bg-slate-50 text-slate-900`).
  - `4` hardcoded Tailwind palette lines in frozen `frontend/src/shared/auth/RequireRole.tsx` (lines `27`, `28`, `31`, `37` — out of scope).
  - `0` emoji characters across `frontend/src/**/*.tsx`.
- `frontend/src/app/routes.tsx` defines `18` production routes. The design kit implements `5` representative mock pages backed by a fake store (`useMockStore`).

### Settled Decisions (Do Not Re-Research — Functional Reconciliation)

1. **Real `AuthContext` and `APP_MODE=demo|clean` replace `useMockStore`:** Do NOT port the design kit's fake role-switcher dropdown or fake `Reset mock data` footer button into `frontend/src/shared/ui/AppShell.tsx`. Preserve zero-flash `getSystemMode()` handling in `frontend/src/features/auth/LoginPage.tsx` (`demoEnabled = false`, `modeResolved = false` initial state; in `clean` mode render zero demo role cards, zero `Reset demo data` button, and never call `listDemoVolunteers()`). Preserve the `Volunteer Contact` claim tab (`volunteerLogin`) and `WalkInApplyModal`. In `frontend/src/shared/ui/AppShell.tsx`, preserve `Sign In` / `Sign Out`, the subtle `Demo` badge (rendered ONLY when `demoEnabled === true`), and the active event badge from `useActiveEvent()`.
2. **Theme state lives in `frontend/src/shared/ui/ThemeContext.tsx`:** Replace `useMockStore` theme fields with `ThemeProvider` and `useTheme()` providing `themeMode: "newyear" | "standard"` (default `"newyear"`, persisted in `localStorage` under `"nell_almanac_theme_mode"`, synced to `document.documentElement.dataset.mode`), `setThemeMode`, `toggleThemeMode`, `snowPaused` (initialized from `window.matchMedia("(prefers-reduced-motion: reduce)").matches`), and `setSnowPaused`. Mount `ThemeProvider` in `frontend/src/app/providers.tsx` while keeping `BrowserRouter`, `AuthProvider`, and `EventProvider` unchanged.
3. **Single global `NotificationsDrawer` in `AppShell` backed by real APIs:** Port the Almanac `Drawer`-based `NotificationsDrawer` to `frontend/src/shared/ui/NotificationsDrawer.tsx` with `hideMascot={isCheckinRoute}`, backed by real `listNotifications`, `markNotificationRead`, `markAllNotificationsRead`, and Organizer's `Event Log` tab (`listEventLog`), preserving category filter, active-event filter toggle, and a single 20-second visibility-aware polling loop when authenticated. Report unread count to the masthead bell trigger in `frontend/src/shared/ui/AppShell.tsx` via callback or shared state. Remove duplicate inline `<NotificationsDrawerButton />` renders from `frontend/src/features/import/ImportPage.tsx`, `frontend/src/features/schedule/MySchedulePage.tsx`, `frontend/src/features/checkin/CheckinDetailPage.tsx`, `frontend/src/features/checkin/CheckinShiftsPage.tsx`, and `frontend/src/features/shifts/ShiftsPage.tsx` to eliminate duplicate pollers. Keep a lightweight compatibility shim or remove the old export cleanly in `frontend/src/features/schedule/NotificationsDrawer.tsx` (checking all imports with `tsc`).
4. **Production routes stay frozen:** Do NOT add `/design-system` or `SecondaryRouteStub` to `frontend/src/app/routes.tsx`. Use `/home/thr/Desktop/update_design/frontend/src/features/design-system/DesignSystemPage.tsx` strictly as a read-only reference for component states and tokens.
5. **Preserve `.skeleton-line` and `ONBOARDING_DISMISSED_KEY`:** Keep `.skeleton-line` and `@keyframes ui-shimmer` (respecting `prefers-reduced-motion: reduce`) inside `frontend/src/styles/almanac.css` so `frontend/src/shared/ui/LoadingState.tsx` renders properly across all `27` callers. Keep `ONBOARDING_DISMISSED_KEY = "nell_v3_onboarding_dismissed"` and the V3 onboarding copy (events/maps, 72h confirmation and Swap Board, QR pass + trainings/certificate) inside `frontend/src/shared/ui/OnboardingGuideModal.tsx`, and re-export it from `frontend/src/features/community/OnboardingGuideModal.tsx` so existing imports remain valid.
6. **Backward-compatible dual-API UI primitives:**
   - `frontend/src/shared/ui/ToastProvider.tsx` (`useToast()`): support BOTH existing production methods (`notify`, `success`, `error`, `info`, including `action?: ToastAction` for Undo buttons) AND `showToast(message, tone?)`, styled with Almanac single-elevation `--shadow-float` surfaces (errors do not auto-dismiss unless an explicit positive `durationMs` is supplied).
   - `frontend/src/shared/ui/StatusBadge.tsx`: support BOTH existing `{ status: BadgeStatus; label?: string }` (mapped to Almanac semantic tones + `lucide-react` icons at `strokeWidth={1.75}` with WCAG AA `>= 4.5:1` contrast) AND Almanac `{ tone: BadgeTone; icon?: ReactNode; children: ReactNode }`.
   - `frontend/src/shared/ui/Card.tsx`: enforce single elevation (`variant?: "operate" | "subtle" | "ticket"`, default `"operate"`; keep `subtle?: boolean` as a compatibility alias mapped to `"subtle"`). Remove `accent` / `CardAccent` one-sided `border-l-[3px]` stripes completely and migrate all callers to `StatusBadge` or `InlineAlert`.
   - `frontend/src/shared/ui/Input.tsx`: export Almanac `TextInput`, `SelectField`, `TextArea` PLUS backward-compatible `Input` (supporting `label`, `hint`, `leftIcon`, `rightSlot`) and `Select` (with `ChevronDown` icon) using `--border-strong`, `text-base` (`16px` prevents iOS Safari auto-zoom), and valid Tailwind v3.4 focus rings (zero `ring-[var(--...)]/15`).
   - `frontend/src/features/schedule/PublicSchedulePage.tsx`: derive day filter chips dynamically across all `7` `DayCode` values (`mon..sun`) from live API shift records rather than hardcoding Saturday/Sunday.
7. **Locked fixed-height masthead geometry across every route and role:** `<header>` uses `.almanac-masthead` (`56px` mobile / `64px` desktop) with `scrollbar-gutter: stable` on `html`. Desktop nav appears at `lg:flex` (`>= 1024px`) with `font-weight: 500` on active `.almanac-nav-link` (bottom 2px indicator, zero width shift). Mobile/tablet bottom navigation renders `< 1024px`; remove the old secondary `extraMobileNav` strip from `<header>` so header height never expands on organizer/volunteer routes (expose secondary links like `Trainings` and `Charter` in the footer and/or overflow menu instead). Every header control is `>= 44px` (`h-11` / `min-h-[44px]`). On `/checkin*`, replace the `?` quick-guide button with an identical `h-11 w-11` spacer so right-hand controls never shift. `<main>` becomes `w-full flex-1` so Showcase and Read pages render full-bleed `WinterGarlandHero` flush beneath the masthead while non-full-bleed pages wrap content in `<PageContainer>`.

---

## 3. Ordered Workstreams

Execute in strict order: `0 -> 1 -> 2 -> 3 -> 4 -> 5`. Commit after each numbered workstream.

### 0. Fonts, Entry Point, Tailwind Config, Modular CSS, and Mascot Assets

- **`frontend/index.html`:** Add `data-mode="newyear"` on `<html>`, add Google Fonts `<link>` tags for `Fraunces` (with `SOFT 50`), `DM Sans`, and `Source Code Pro` matching `/home/thr/Desktop/update_design/frontend/index.html`, and remove `bg-slate-50 text-slate-900` from `<body>` (keep `title` clean and English).
- **`frontend/tailwind.config.js`:** Add `theme.extend.fontFamily` mapping `display` to `["var(--font-display)"]`, `sans` to `["var(--font-sans)"]`, and `mono` to `["var(--font-mono)"]`.
- **New files `frontend/src/styles/tokens.css`, `frontend/src/styles/base.css`, `frontend/src/styles/almanac.css`:** Port verbatim from `/home/thr/Desktop/update_design/frontend/src/styles/`. Verify `frontend/src/styles/tokens.css` includes `--hero-surface-soft` (`color-mix()` token for Tailwind v3.4 compatibility), both `[data-mode="newyear"]` and `[data-mode="standard"]` blocks, and OKLCH progressive enhancement. Add `.skeleton-line` and `@keyframes ui-shimmer` (honoring `prefers-reduced-motion: reduce`) into `frontend/src/styles/almanac.css`.
- **`frontend/src/index.css`:** Replace the existing contents with the 3 `@import` statements (importing `./styles/tokens.css`, `./styles/base.css`, and `./styles/almanac.css` — i.e., `frontend/src/styles/tokens.css`, `frontend/src/styles/base.css`, `frontend/src/styles/almanac.css`) strictly BEFORE `@tailwind base;`, `@tailwind components;`, and `@tailwind utilities;` (prevents Vite CSS `@import` ordering warnings).
- **Mascot assets:** Copy `mascot-welcome.jpg`, `mascot-empty.jpg`, and `mascot-success.jpg` verbatim from `/home/thr/Desktop/update_design/frontend/public/mascot/` into `frontend/public/mascot/`.

### 1. `ThemeContext`, Almanac UI Primitives, `AppShell`, and `NotificationsDrawer`

- **New file `frontend/src/shared/ui/ThemeContext.tsx`:** Implement `ThemeProvider` and `useTheme()` per Settled Decision 2. Export `ThemeMode = "newyear" | "standard"`. Mount `<ThemeProvider>` inside `frontend/src/app/providers.tsx`.
- **New files to create in `frontend/src/shared/ui/`:**
  - `frontend/src/shared/ui/AlmanacMark.tsx`
  - `frontend/src/shared/ui/PageContainer.tsx`
  - `frontend/src/shared/ui/Dropdown.tsx` (`tone="surface" | "masthead"`, keyboard ArrowUp/ArrowDown/Home/End/Escape handling, focus return)
  - `frontend/src/shared/ui/Drawer.tsx` (focus-trap, Escape close, body scroll lock, focus return)
  - `frontend/src/shared/ui/InlineAlert.tsx` (full `1px` semantic border, zero `border-l-*` stripes)
  - `frontend/src/shared/ui/QrCodeDisplay.tsx` (using existing `qrcode` package)
  - `frontend/src/shared/ui/WinterGarlandHero.tsx` (wired to `useTheme()`, reading `--hero-beacon`, `--snow-primary`, `--snow-secondary` from computed CSS styles, respecting `prefers-reduced-motion` and Pause snow toggle)
  - `frontend/src/shared/ui/NotificationsDrawer.tsx` (wired to real notifications + Organizer `Event Log` APIs per Settled Decision 3, using Almanac `Drawer` and `hideMascot`)
  - `frontend/src/shared/ui/OnboardingGuideModal.tsx` (Almanac styling, keeping `ONBOARDING_DISMISSED_KEY = "nell_v3_onboarding_dismissed"` and V3 copy)
  - `frontend/src/shared/ui/index.ts` (barrel export of all Almanac primitives and compatibility types)
- **Restyle existing primitives in `frontend/src/shared/ui/`:**
  - `frontend/src/shared/ui/Button.tsx`: add `danger-outline`, `lantern`, `hero-outline`, and `checkin` (`min-h-[52px]`) size; replace legacy focus/border classes with `--focus-ring`, `--radius-sm`, and `--danger-solid` / `--danger-fg` / `--danger-border`.
  - `frontend/src/shared/ui/Card.tsx`: `operate | subtle | ticket` single-elevation model per Settled Decision 6; drop `accent` / `CardAccent` stripes.
  - `frontend/src/shared/ui/Input.tsx`: dual export (`TextInput`, `SelectField`, `TextArea` + backward-compatible `Input`, `Select`), zero `ring-[var(--...)]/15`.
  - `frontend/src/shared/ui/StatusBadge.tsx`: dual API (`tone` + `status`), `lucide-react` icons at `strokeWidth={1.75}`, `tabular-nums`, WCAG AA contrast tokens (`--success-fg`, `--warning-fg`, `--danger-fg`, `--info-fg`, `--neutral-fg`, `--lantern-soft-fg`).
  - `frontend/src/shared/ui/Modal.tsx`: add focus-trap, focus restoration, `operateHeading?: boolean` (`font-sans font-bold` when true, `font-display` default), `--shadow-modal` without outer border, `h-11 w-11` close button.
  - `frontend/src/shared/ui/ToastProvider.tsx`: unified API (`notify`, `success`, `error`, `info`, `showToast`), single-elevation `--shadow-float` styling, positioned above mobile bottom nav (`bottom-20 md:bottom-auto md:top-20`), `aria-live="polite"`.
  - `frontend/src/shared/ui/Mascot.tsx`: `mix-blend-multiply` on risograph winter bee images, Almanac hover/tip popover (`--popover-bg` / `--popover-fg`), `animate-mascot-float` / `animate-mascot-bob`.
  - `frontend/src/shared/ui/EmptyState.tsx`, `frontend/src/shared/ui/ErrorBanner.tsx`, `frontend/src/shared/ui/LoadingState.tsx`, `frontend/src/shared/ui/MetricCard.tsx`, `frontend/src/shared/ui/PageHeader.tsx`: migrate all legacy CSS vars (`--text-subtle`, `--danger)`, `--success)`, `--warning)`, `--info)`, `--shadow-card`) to Almanac tokens; use `InlineAlert` structure in `frontend/src/shared/ui/ErrorBanner.tsx` (full `1px` border); remove uppercase eyebrow clutter from `frontend/src/shared/ui/MetricCard.tsx`; add `operateHeading?: boolean` to `frontend/src/shared/ui/PageHeader.tsx` (`Fraunces` default, `DM Sans` when `operateHeading` is true).
- **`frontend/src/shared/ui/AppShell.tsx`:** Rebuild with `.almanac-masthead`, `AlmanacMark`, `lg:flex` desktop nav with `.almanac-nav-link`, `< 1024px` mobile bottom bar, theme toggle button (`Snowflake` / `Sun`, `h-11 w-11`), real `getSystemMode()` `Demo` badge (only when `demoEnabled === true`), `useActiveEvent()` indicator, global notifications bell trigger (`h-11 w-11`, unread badge), `?` quick-guide button replaced by empty `h-11 w-11` spacer on `/checkin*`, real `Sign In` / `Sign Out`, `<main className="w-full flex-1">`, Almanac footer (omitted on `/checkin*`, replaced by mobile spacer `<div className="h-20 lg:hidden" aria-hidden="true" />`), and single global `NotificationsDrawer` (`hideMascot={isCheckinRoute}`).

### 2. Showcase (`Persuade`) and Gateway Pages

- **Showcase (`/events`, `/events/:eventId`, `/staff/:accountId`):**
  - `frontend/src/features/events/EventsCatalogPage.tsx`: full-bleed `WinterGarlandHero` flush under the masthead showing real catalog stats from API (zero hardcoded mock strings), `Fraunces` H1, search input and `Beginner friendly` toggle chip on birch paper (`PageContainer`), `Card variant="ticket"` with `.ticket-divider` (zero `accent=` stripes), Almanac `StatusBadge`, `Mascot pose="empty"` empty state. Keep 100% of real event CRUD, enrollment, and active-event switching.
  - `frontend/src/features/events/EventDetailPage.tsx`, `frontend/src/features/events/EventEditorModal.tsx`, `frontend/src/features/events/EventStaffModal.tsx`: compact `WinterGarlandHero compact fullBleed` header or clean birch `PageContainer`, flat `Card variant="operate"`, `InlineAlert` for missing fields (replacing `accent=`), Almanac tokens across modals.
  - `frontend/src/features/staff/StaffProfilePage.tsx`, `frontend/src/features/staff/EditMyProfileModal.tsx`: Showcase/Read card framing on birch paper with `Fraunces` display heading, `StatusBadge`, and zero legacy tokens.
- **Gateway (`/login`):**
  - `frontend/src/features/auth/LoginPage.tsx` and `frontend/src/features/auth/WalkInApplyModal.tsx`: Almanac Gateway paper layout (`PageContainer`), `Fraunces` H1, interactive `Mascot pose="welcome" size="lg"` (`mix-blend-multiply`), Almanac `Card`, `TextInput`, `StatusBadge`, `Button`. Preserve 100% of zero-flash `APP_MODE=demo|clean` logic (`demoEnabled = false`, `modeResolved = false`), `Volunteer Contact` tab (`volunteerLogin`), `Reset demo data` (demo mode only), and `WalkInApplyModal`.

### 3. Public Ledger (`Read`) Pages

- `frontend/src/features/schedule/PublicSchedulePage.tsx`: `WinterGarlandHero compact fullBleed`, `.almanac-ledger` 4-metric summary bar, dynamic 7-day filter chips (`mon..sun` derived from live API response), post `SelectField`, flat `Card variant="operate"` (replacing `accent=`), `@media print` compatibility, CSV export, zero PII.
- `frontend/src/features/governance/CharterPage.tsx`: birch paper canvas, `PageContainer`, `Fraunces` H1, flat `Card variant="operate"`, replace `border-l-4` callout with `InlineAlert`, zero legacy tokens.
- `frontend/src/features/governance/DossierPage.tsx`: birch paper canvas, `PageContainer`, flat `Card variant="operate"`, neutral experience badges (`Newcomer`, `Active`, `Mentor`) with zero star ratings or leaderboards, `InlineAlert` replacing `accent=`.
- `frontend/src/features/governance/CertificatePage.tsx`: `Card variant="ticket"` preview for verified volunteer hours certificate with clean `@media print` output and zero legacy tokens.
- `frontend/src/features/trainings/TrainingsCatalogPage.tsx`, `frontend/src/features/trainings/TrainingPlayerPage.tsx`, `frontend/src/features/trainings/TrainingEditorModal.tsx`: Read archetype on birch paper, `PageContainer`, flat `Card variant="operate"`, replace all `ring-[var(--accent)]/15` focus rings and legacy vars with Almanac tokens.

### 4. Sterile Field (`Operate` — `/checkin*`) Pages

- `frontend/src/features/checkin/CheckinShiftsPage.tsx`, `frontend/src/features/checkin/CheckinDetailPage.tsx`, `frontend/src/features/checkin/QrCheckinModal.tsx`, and `frontend/src/features/shifts/QuickSwapModal.tsx`:
  - **Strict Sterile Field enforcement:** zero snow, zero dark hero, zero `Mascot`, zero onboarding modal, `DM Sans` operational headings (`operateHeading` on `PageHeader`, `QrCheckinModal`, and `QuickSwapModal`), `PageContainer`.
  - Horizontal 1-tap shift switcher, `>= 52px` (`min-h-[52px]` or `min-h-[54px]`) attendance buttons (`Present`, `Late`, `Absent`), `>= 44px` late-minute chips (`5, 10, 15, 30, 45, 60`) on mobile and desktop, `InlineAlert` for `is_understaffed_live`, zero PII in roster and `QuickSwapModal`.
  - Remove duplicate inline `<NotificationsDrawerButton />` from `frontend/src/features/checkin/CheckinShiftsPage.tsx` and `frontend/src/features/checkin/CheckinDetailPage.tsx`.
  - Preserve real `jsqr` camera/file QR decoding and Undo toast actions.

### 5. Personal & Admin (`Operate`) Pages and Full Static Cleanup Sweep

- **Pure birch paper (`--bg`), zero snow, `PageContainer`, flat `Card variant="operate"`, dividers or `Card variant="subtle"` instead of nested bordered cards, `InlineAlert` instead of `border-l-*` stripes, zero uppercase eyebrow labels above H1/H2:**
  - `frontend/src/features/schedule/MySchedulePage.tsx` (preserve all 72h confirmation, self-signup, drop with `CHECKIN_LOCKED`, `SlotEditor`, QR PNG pass download, dossier/certificate links; remove duplicate `<NotificationsDrawerButton />`).
  - `frontend/src/features/schedule/NotificationsDrawer.tsx` (remove duplicate poller usage; convert to thin compatibility note/re-export or remove only after verifying zero remaining callers via `npx tsc --noEmit`).
  - `frontend/src/features/shifts/ShiftsPage.tsx`, `frontend/src/features/shifts/ShiftCard.tsx`, `frontend/src/features/shifts/CandidatePickerModal.tsx` (remove duplicate `<NotificationsDrawerButton />`; replace `bg-[var(--surface-subtle)]/60`, `bg-[var(--danger-bg)]/60`, `bg-[var(--text)]/40` with solid or `color-mix()` tokens).
  - `frontend/src/features/import/`: `frontend/src/features/import/ImportPage.tsx` (remove duplicate `<NotificationsDrawerButton />`), `frontend/src/features/import/ActionRequiredTab.tsx`, `frontend/src/features/import/CsvMergeModal.tsx`, `frontend/src/features/import/CsvUploadPanel.tsx`, `frontend/src/features/import/EventResetModal.tsx`, `frontend/src/features/import/ImportReportCard.tsx`, `frontend/src/features/import/ManualMergeModal.tsx`, `frontend/src/features/import/ShiftCrudModal.tsx`, `frontend/src/features/import/SlotEditor.tsx`, `frontend/src/features/import/StatsOverviewPanel.tsx`, `frontend/src/features/import/VolunteerCrudModal.tsx`, `frontend/src/features/import/VolunteersDirectory.tsx`.
  - `frontend/src/features/admin/`: `frontend/src/features/admin/AdminAccountsPage.tsx`, `frontend/src/features/admin/AccountCrudModal.tsx`, `frontend/src/features/admin/AccountsCsvImportModal.tsx`, `frontend/src/features/admin/PromoteGuestModal.tsx`.
  - `frontend/src/features/governance/ComplaintsPage.tsx`.
  - `frontend/src/features/community/`: `frontend/src/features/community/CommunityPage.tsx`, `frontend/src/features/community/DailyRoutePuzzle.tsx`, `frontend/src/features/community/SwapBoardPanel.tsx`, `frontend/src/features/community/OnboardingGuideModal.tsx` (re-export from `frontend/src/shared/ui/OnboardingGuideModal.tsx` keeping `ONBOARDING_DISMISSED_KEY`).
  - `frontend/src/features/maps/`: `frontend/src/features/maps/EventMapSection.tsx`, `frontend/src/features/maps/PostLocationModal.tsx`.
- **Static cleanup sweep:** Verify zero remaining hits across all owned files for legacy CSS custom properties, `border-l-` / `accent=` stripes, Tailwind v3.4 `var(--...)]/[0-9]` opacity suffixes, hardcoded Tailwind palette classes, and emoji glyphs. Normalize `lucide-react` icons in modified files to `strokeWidth={1.75}`.

---

## 4. Targets and Stop-Gates

- **Quantitative targets and non-regression floors:**
  - `npx tsc --noEmit`: `0` errors.
  - `npm run build`: `0` errors and `0` Vite/CSS warnings (including zero `@import` order warnings).
  - Static design-hygiene counts on owned paths (`frontend/index.html`, `frontend/src/styles/`, `frontend/src/shared/ui/`, `frontend/src/features/`):
    - Legacy CSS custom properties (`--text-subtle`, `--surface-elevated`, `--shadow-card`, `--shadow-elevated`, `--success)`, `--warning)`, `--danger)`, `--info)`, `--neutral)`): `299 -> 0` (excluding frozen `frontend/src/shared/auth/`).
    - One-sided border stripes / `accent=` (`border-l-|accent=`): `35 -> 0`.
    - Tailwind v3.4 CSS-var opacity suffixes (`var(--...)]/[0-9]`): `25 -> 0`.
    - Hardcoded Tailwind palette classes in owned paths: `1 -> 0`.
    - Emoji glyphs in `frontend/src/**/*.tsx`: `0 -> 0`.
  - Backend contract verification (`backend/.venv/bin/python scripts/check_contracts.py`): `5/5 PASS` (non-regression floor).
  - Visual/responsive targets across `360px`, `768px`, and `1280px` on `/events`, `/schedule`, `/my-schedule`, `/checkin/:shiftId`, `/login`, `/import`, and `/admin/accounts`:
    - Horizontal overflow: `document.documentElement.scrollWidth <= window.innerWidth` (`0px` overflow) at every breakpoint.
    - Masthead height delta across route/role transitions: `0px` (`56px` at `360px`, `64px` at `768px` and `1280px`).
    - Touch targets: all masthead buttons and interactive controls `>= 44px`; `/checkin/:shiftId` primary attendance buttons (`Present`, `Late`, `Absent`) `>= 52px`; late-minute chips `>= 44px`.
    - Contrast & focus: WCAG AA text contrast `>= 4.5:1` on primary surfaces/badges; visible `:focus-visible` outline on keyboard tab.
- **Stop-gates (mandatory):**
  - If completing any screen requires modifying a frozen file (`backend/`, `contracts/`, `frontend/src/shared/api/`, `frontend/src/shared/auth/` including `frontend/src/shared/auth/RequireRole.tsx`, `frontend/src/shared/types/`, `frontend/src/app/routes.tsx`, or `frontend/package.json`), **stop at a decision gate** and propose the minimal change rather than editing frozen paths.
  - If `npm run build` emits any CSS `@import` ordering warning or Tailwind v3.4 arbitrary-value warning, do not suppress it — fix the underlying CSS/class syntax.
  - If a role's desktop navigation items overflow or shift the fixed-height masthead at `1024px–1280px`, stop and document measured item widths before shortening labels or moving items to an overflow menu.
  - If any subtask stalls for more than `30` minutes, stop and escalate with measured options.

---

## 5. Verification, Negative Tests, and Evidence

1. **Static, boundary, and build checks:**
   - From `frontend/`: `npx tsc --noEmit` and `npm run build` (capture full output verifying `0` errors and `0` warnings).
   - From repo root:
     - `git diff --check`
     - `git diff --name-only origin/main...HEAD -- backend/ contracts/ scripts/ docs/ data/ start.py README.md frontend/package.json frontend/package-lock.json frontend/src/shared/api/ frontend/src/shared/auth/ frontend/src/shared/types/ frontend/src/shared/utils/ frontend/src/app/routes.tsx frontend/src/app/App.tsx frontend/src/main.tsx` (must be empty)
     - Static grep checks for legacy CSS vars, `border-l-` / `accent=`, `var(--...)]/[0-9]`, hardcoded Tailwind palette classes in owned paths, and emoji glyphs (all `0`).
   - From repo root (sequentially, not while Vite builds): `backend/.venv/bin/python scripts/check_contracts.py` (expect `5/5 PASS`).
2. **Live browser functional & negative tests (against isolated temp DB `VOLUNTEER_DB_PATH=/tmp/nell_design_check.db`, cleaned up afterward):**
   - **`APP_MODE=clean` negative test (`/login`):** verify zero demo role cards, zero `Reset demo data` button, zero 1-frame flash of demo controls on load, and zero HTTP requests to `/api/v1/auth/demo-volunteers` (no `403` error banner/toast).
   - **`APP_MODE=demo` happy path (`/login`):** verify all 4 demo role cards, `Volunteer Contact` claim tab, `WalkInApplyModal`, and `Reset demo data` work end-to-end.
   - **Sterile Field negative test (`/checkin`, `/checkin/:shiftId`):** verify zero snow `<canvas>`, zero `WinterGarlandHero`, zero mascot `<img>` (including when opening `NotificationsDrawer`), `OnboardingGuideModal` does NOT auto-open, and the `?` slot renders as an empty `h-11 w-11` spacer.
   - **PII negative test (`/events`, `/schedule`, `/my-schedule`, `/checkin/:shiftId`, `QuickSwapModal`, `NotificationsDrawer`):** verify zero `email`, `phone`, `@`, or `+373` values rendered for `public`, `volunteer`, and `coordinator`.
   - **Theme & reduced-motion negative tests:** toggle `newyear` <-> `standard` in the masthead, reload the page, and confirm `document.documentElement.dataset.mode` persists and recolors masthead, hero/canvas, and popovers; emulate `prefers-reduced-motion: reduce` and confirm snow animation is halted and the toggle reflects system reduced motion.
   - **Keyboard & print checks:** verify `Tab` focus-trap and `Escape` close/focus-return inside `Modal`, `Drawer`, and `Dropdown`; emulate print media on `/schedule` and `/certificate` and verify `.no-print` header/nav/hero are hidden.
   - **Responsive matrix (`360px`, `768px`, `1280px`):** verify zero horizontal overflow, locked masthead height (`56px` / `64px`), and required touch-target heights on `/events`, `/schedule`, `/my-schedule`, `/checkin/:shiftId`, `/login`, `/import`, and `/admin/accounts`.

### Verification Evidence (PR Description and Final Handoff Summary — Command Output Only)

| Check / Metric | Baseline | After | Target | Evidence Command (CWD) |
| :--- | :--- | :--- | :--- | :--- |
| TypeScript check | `0` errors | | `0` errors | `npx tsc --noEmit` (`frontend/`) |
| Vite production build | Not recorded | | `0` errors, `0` warnings | `npm run build` (`frontend/`) |
| Legacy CSS var refs | `299` | | `0` | `grep -rnE` (`repo root`) |
| `border-l-` / `accent=` | `35` | | `0` | `grep -rnE` (`repo root`) |
| Tailwind `var(--...)]/[0-9]` | `25` | | `0` | `grep -rnE` (`repo root`) |
| Hardcoded TW palette (owned) | `1` | | `0` | `grep -rnE` (`repo root`) |
| Emoji glyphs in TSX | `0` | | `0` | Python regex check (`repo root`) |
| Contract seam suite | `5/5 PASS` | | `5/5 PASS` | `backend/.venv/bin/python scripts/check_contracts.py` (`repo root`) |
| Responsive matrix (360px / 768px / 1280px) | Not run | | `0px` overflow, `0px` header jump | Browser audit / screenshots |
| `APP_MODE=clean` + Sterile `/checkin` | Not run | | Pass all negative assertions | Live browser check (`VOLUNTEER_DB_PATH=/tmp/nell_design_check.db`) |

Include desktop (`1280px`), tablet (`768px`), and mobile (`360px`) screenshots (or recorded measurements) for `/events`, `/schedule`, `/my-schedule`, `/checkin/:shiftId`, and `/login` in both `newyear` and `standard` modes, plus any genuine open questions or risks.

---

## 6. Don't

- Do NOT modify any file inside `/home/thr/Desktop/update_design`.
- Do NOT touch `backend/`, `contracts/`, `scripts/`, `docs/`, `data/`, `start.py`, `README.md`, `frontend/package.json`, `frontend/package-lock.json`, `frontend/src/shared/api/`, `frontend/src/shared/auth/`, `frontend/src/shared/types/`, `frontend/src/shared/utils/`, `frontend/src/app/routes.tsx`, or `frontend/src/app/App.tsx`.
- Do NOT install new npm packages or add Python dependencies.
- Do NOT import or recreate `useMockStore` or hardcode fake events/shifts/volunteers/notifications in production components.
- Do NOT break `APP_MODE=clean` hardening, `Volunteer Contact` login, `WalkInApplyModal`, or real API polling/error handling.
- Do NOT render snow, dark hero banners, the mascot, or `OnboardingGuideModal` on `/checkin` or `/checkin/:shiftId`.
- Do NOT violate design invariants: no double elevation (border AND shadow together), no one-sided `border-l-*` stripes, no nested bordered cards, no uppercase eyebrow/kicker labels above H1/H2, no emojis, no raw `slate-*`/`gray-*`/`indigo-*`/`blue-*` palette classes in owned files, no volunteer star ratings, and no PII on non-organizer screens.
- Do NOT touch `backend/data/event.db`, `.agents/`, or `qa_verification/`.

---

## 7. Delivery and Honest Handoff

1. **Pre-handoff checks (exact working directory noted):**
   - From `frontend/`: `npx tsc --noEmit && npm run build`.
   - From repo root: `git diff --check`, the frozen-path `git diff --name-only` check, all 5 static design-hygiene greps, and `backend/.venv/bin/python scripts/check_contracts.py`.
   - Live browser verification against `VOLUNTEER_DB_PATH=/tmp/nell_design_check.db` (remove `/tmp/nell_design_check.db*` afterward).
2. **Honest reporting:** Report verbatim command outputs and measured pixel/count results. List every unexecuted check explicitly under `NOT RUN` with the concrete reason. Never claim a visual or browser check passed if it was not executed.
3. **Git / PR handoff:** Commit each numbered workstream logically on `feat/nordic-spruce-design` (branched from latest `main`), push to `origin`, and open a PR against `main` with the completed verification table and screenshots. **Do not merge your own PR**, even if all checks are green.
