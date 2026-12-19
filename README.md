# Volunteer Event Coordinator (M0 Foundation)

Modular monorepo with a FastAPI in-memory mock backend (`/api/v1`) and a mobile-first React + TypeScript frontend shell. After merging M0 into `main`, each contributor can branch off and develop their feature inside its isolated `frontend/src/features/<name>/` folder without merge conflicts.

## Prerequisites

- **Python 3.10+** (`python3` on macOS/Linux, `python` on Windows)
- **Node.js 18+** (with `npm`)

## Quick Start (One Command)

```bash
python3 start.py
```

On Windows:

```powershell
python start.py
```

`start.py` automatically creates `backend/.venv` and installs Python dependencies if missing, runs `npm install` in `frontend/` if `node_modules/` is missing, and starts both servers together:

- **Web app (local):** `http://localhost:5173`
- **Public schedule:** `http://localhost:5173/schedule`
- **Swagger UI:** `http://localhost:8000/docs`
- **Mobile testing (LAN):** open the `LAN (phone): http://<your-ip>:5173` URL printed by `start.py` on your phone while connected to the same Wi-Fi. Vite proxies `/api` requests to `http://127.0.0.1:8000`, avoiding CORS and `localhost` issues on mobile.

Stop both servers cleanly with `Ctrl+C`.

## Demo Accounts

| Username | Password | Role | Access |
| --- | --- | --- | --- |
| `organizer` | `organizer123` | `organizer` | Import, Shifts, Check-in, Public Schedule (**only role that receives PII**) |
| `coordinator` | `coordinator123` | `coordinator` | Mobile Check-in, Public Schedule (**server omits `pii` key**) |
| `volunteer` | `volunteer123` | `volunteer` | My Shifts (`v_001` — Gheorghe Railean), Public Schedule |

No sign-in is required for `/schedule`.

## Mock Fixtures Notice

The original `ture.csv` and `voluntari.csv` files were not present in the repository at M0, so `backend/app/repositories/mock_fixtures.py` serves **synthetic representative fixtures** (14 shifts `T01`–`T14`, 20 volunteers with edge cases). Drop the real CSVs into `data/` later when replacing the mock store.

To reset in-memory data back to the initial fixtures at any time (without invalidating active login sessions):

```bash
curl -X POST http://127.0.0.1:8000/api/v1/dev/reset
```

## Team Branch & Folder Ownership

Frozen shared infrastructure (do not modify in feature branches without team coordination):

- `frontend/src/app/` (`App.tsx`, `providers.tsx`, `routes.tsx`)
- `frontend/src/shared/` (`types/`, `api/`, `auth/`, `ui/`)
- `docs/api-contract.md`
- `docs/backend-contracts.md` (M0.2 backend branch ownership, DI wiring, and frozen ports)

Isolated feature folders (1 folder = 1 branch):

| Branch | Folder | Routes |
| --- | --- | --- |
| `feat/auth` | `frontend/src/features/auth/` | `/login` |
| `feat/csv-import` | `frontend/src/features/import/` | `/import` |
| `feat/shift-assignment` | `frontend/src/features/shifts/` | `/shifts` |
| `feat/mobile-checkin` | `frontend/src/features/checkin/` | `/checkin`, `/checkin/:shiftId` |
| `feat/public-schedule` | `frontend/src/features/schedule/` | `/schedule`, `/my-schedule` |

`frontend/src/app/routes.tsx` imports features exclusively through each folder's `index.ts` barrel.

## Verification Commands

Backend contract and PII security tests:

```bash
# macOS / Linux
cd backend && .venv/bin/python -m pytest -v

# Windows PowerShell
cd backend; .venv\Scripts\python -m pytest -v
```

Frontend type check and production build:

```bash
cd frontend
npx tsc --noEmit
npm run build
```

End-to-end launcher smoke test (starts both services, checks Vite proxy + PII stripping, then shuts down):

```bash
python start.py --check
```
