# Demo Walkthrough Recording Scripts

Portable Playwright scripts to record an end-to-end walkthrough video (`demo_walkthrough.webm`) with smooth cursor motion, captions, and automated API/console/PII checks.

## Prerequisites

- **Node.js 18+**
- **CSV input files:** `ture.csv` and `voluntari.csv` placed either in `<repo>/data/` or next to the repo root (`<repo>/../`), or supplied explicitly via `TURE_CSV` and `VOLUNTARI_CSV`.

## One-Time Install

```bash
cd scripts/demo
npm install
npx playwright install chromium
```

## Quick Run (Against `python3 start.py`)

In terminal 1 (repo root):

```bash
python3 start.py --mode demo
```

In terminal 2 (`scripts/demo/`):

- **Linux / macOS:**
  ```bash
  BASE_URL=http://localhost:5173 npm run record
  ```
- **Windows PowerShell:**
  ```powershell
  $env:BASE_URL="http://localhost:5173"; npm run record
  ```

## Isolated Built-Dist Run (Temporary SQLite DB)

1. Build frontend (repo root):
   ```bash
   cd frontend && npm run build && cd ..
   ```
2. Start backend with an isolated temp DB (`backend/`):
   ```bash
   APP_MODE=demo VOLUNTEER_DB_PATH=/tmp/nell_demo_video.db .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 18000
   ```
3. Start static dist + `/api` proxy (`scripts/demo/`):
   ```bash
   npm run serve
   ```
4. Record (`scripts/demo/`):
   ```bash
   npm run record
   ```

The recorded video is saved to `scripts/demo/output/demo_walkthrough.webm` (gitignored).

## Environment Variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `BASE_URL` | `http://127.0.0.1:15173` | Frontend URL to record |
| `CHROME_PATH` | Playwright Chromium | Optional path to a local Chrome/Chromium executable |
| `HEADLESS` | `1` (headless) | Set `HEADLESS=0` to watch the browser window live |
| `TURE_CSV` | `<repo>/data/ture.csv` or `../ture.csv` | Path to shifts CSV |
| `VOLUNTARI_CSV` | `<repo>/data/voluntari.csv` or `../voluntari.csv` | Path to volunteers CSV |
| `DEMO_OUT_DIR` | `scripts/demo/output` | Directory for temporary `raw-video/` files |
| `DEMO_OUT_WEBM` | `<DEMO_OUT_DIR>/demo_walkthrough.webm` | Final output `.webm` path |
| `DIST_DIR` | `<repo>/frontend/dist` | Static build directory for `serve_dist.mjs` |
| `FRONTEND_PORT` | `15173` | Port for `serve_dist.mjs` |
| `BACKEND_HOST` | `127.0.0.1` | Upstream backend host for `/api/` proxy |
| `BACKEND_PORT` | `18000` | Upstream backend port for `/api/` proxy |

## Note

After the `Nordic Spruce Almanac` design port (Task 15) merges, button labels or role-card selectors in `record_demo.mjs` may need minor updates.
