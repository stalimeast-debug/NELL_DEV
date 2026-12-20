# Volunteer Event Coordinator

Web application for organizing event volunteers from CSV sign-up import to shift assignment, mobile check-in, and a live schedule. Built with a Python FastAPI + SQLite backend and a mobile-first React + TypeScript + Tailwind CSS frontend.

## Prerequisites

- **Python 3.10+** (`python3` on macOS/Linux, `python` on Windows)
- **Node.js 18+** (with `npm`)

## Quick Start

Start both the backend and frontend with a single command:

```bash
# macOS / Linux
python3 start.py

# Windows PowerShell
python start.py
```

`start.py` automatically creates `backend/.venv`, installs missing Python and npm dependencies, and launches both services together:

- **Web app:** `http://localhost:5173`
- **Public schedule:** `http://localhost:5173/schedule`
- **API docs (Swagger UI):** `http://localhost:8000/docs`
- **Phone check-in (LAN):** open the `LAN (phone): http://<your-ip>:5173` URL printed in the terminal while your phone is on the same Wi-Fi. Vite proxies `/api` requests to `http://127.0.0.1:8000`, so mobile browsers need no extra configuration.

Stop both servers cleanly with `Ctrl+C`.

For a clean startup without demo accounts or seeded sample data (bootstraps a single `admin` account with `BOOTSTRAP_ADMIN_PASSWORD`, defaulting to `admin123`; start with a fresh database or set `VOLUNTEER_DB_PATH`):

```bash
# macOS / Linux
python3 start.py --mode clean

# Windows PowerShell
python start.py --mode clean
```

## Demo Accounts

Available in the default `APP_MODE=demo` mode:

| Username | Password | Role | Access |
| --- | --- | --- | --- |
| `organizer` | `organizer123` | `organizer` | CSV import, shift scheduling, check-in, full volunteer details (**only role that receives server-side `pii`: email, phone, age**) |
| `coordinator` | `coordinator123` | `coordinator` | Mobile check-in, volunteer roster (**server omits `pii`**) |
| `volunteer` | `volunteer123` | `volunteer` | Personal schedule (`v_001`), open shifts, trainings, public schedule |
| `admin` | `admin123` | `admin` | Account management, event approval, charter and complaints, email outbox |

## Key Features

- **CSV Import & Deduplication (`/import`):** Import shifts (`ture.csv`) first, then volunteers (`voluntari.csv`) so availability is parsed against the event days. Automatically merges duplicate sign-ups by email or phone, converts Romanian/English free-text availability into time slots, and flags unparsed, empty, or out-of-event rows in **Action Required** without crashing.
- **Shift Assignment (`/shifts`):** Auto-assigns volunteers while respecting availability and shift `min`/`max` headcount, flags `Uncovered` shifts, and supports manual assignment with server-side conflict checks (`SHIFT_FULL`, `SHIFT_OVERLAP`, `NOT_AVAILABLE`).
- **Mobile Check-in & Hours (`/checkin`):** Touch-friendly `Present` / `Late` / `Absent` controls and QR check-in designed for phone screens. Automatically recalculates worked hours (`present` = full shift, `late` = shift minus late minutes, `absent` = 0) and highlights live understaffed shifts.
- **Public Schedule (`/schedule`):** Shows shift coverage, planned vs. worked hours, CSV export, and a print-ready view. Unauthenticated guests see shift coverage and aggregate hours with individual names hidden by default; signing in as any role (`volunteer`, `coordinator`, or `organizer`) reveals shift volunteer rosters while the server continues to omit `email`, `phone`, and `age`.
- **Server-Side PII Protection:** The `pii` object (`email`, `all_emails`, `phone`, `age`) is returned exclusively to `organizer` on `/api/v1/volunteers*` endpoints. For `coordinator`, `volunteer`, and unauthenticated requests, the `pii` key is omitted from the JSON response on the server.
- **Additional Capabilities:** Multi-event catalog, venue maps, volunteer shift swap board, starter orientation trainings and shift reminders, email outbox (with optional SMTP delivery via `EMAIL_MODE=smtp`), and an organization charter with anonymous complaints.

## Project Structure

```text
├── start.py          # Single-command launcher (venv setup, backend, frontend, LAN banner)
├── backend/          # FastAPI API, SQLite persistence, CSV parser, scheduler, pytest suite
├── frontend/         # React 18, Vite, TypeScript, Tailwind CSS mobile-first UI
├── scripts/          # Verification and utility scripts
└── docs/             # Requirements, user flows, and API reference
```

## Verification Commands

End-to-end launcher smoke check (starts both servers, verifies the Vite proxy and server-side PII stripping, then exits):

```bash
python3 start.py --check
```

Backend tests:

```bash
# macOS / Linux
cd backend && .venv/bin/python -m pytest -q

# Windows PowerShell
cd backend; .venv\Scripts\python -m pytest -q
```

API contract and boundary checks:

```bash
backend/.venv/bin/python scripts/check_contracts.py
```

Frontend type check and production build:

```bash
cd frontend && npx tsc --noEmit && npm run build
```

Reset demo database state to initial sample data while keeping active sessions:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/dev/reset
```
