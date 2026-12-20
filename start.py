#!/usr/bin/env python3
"""Cross-platform single-command launcher for the FastAPI backend and React frontend.

Uses only the Python standard library. Run with:
    python3 start.py                (macOS / Linux, default demo mode)
    python start.py                 (Windows, default demo mode)
    python3 start.py --mode clean   (clean bootstrap without demo fixtures/tokens)
    python start.py --check         (start both, verify proxy & PII stripping, then exit)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Optional

ROOT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = ROOT_DIR / "backend"
FRONTEND_DIR = ROOT_DIR / "frontend"
VENV_DIR = BACKEND_DIR / ".venv"

BACKEND_PORT = 8000
FRONTEND_PORT = 5173
PUBLIC_SCHEDULE_URL = f"http://127.0.0.1:{FRONTEND_PORT}/api/v1/public/schedule"
LOGIN_URL = f"http://127.0.0.1:{FRONTEND_PORT}/api/v1/auth/login"
VOLUNTEERS_URL = f"http://127.0.0.1:{FRONTEND_PORT}/api/v1/volunteers"


def venv_python() -> Path:
    if os.name == "nt":
        return VENV_DIR / "Scripts" / "python.exe"
    return VENV_DIR / "bin" / "python"


def check_prerequisites() -> str:
    if sys.version_info < (3, 10):
        raise SystemExit(
            f"Python 3.10+ is required, but found {sys.version_info.major}.{sys.version_info.minor}."
        )

    node_exe = shutil.which("node")
    if not node_exe:
        raise SystemExit("Node.js 18+ is required, but 'node' was not found on PATH.")

    proc = subprocess.run(
        [node_exe, "--version"],
        capture_output=True,
        text=True,
        check=False,
    )
    version_text = proc.stdout.strip()
    match = re.match(r"v?(\d+)", version_text)
    if proc.returncode != 0 or not match or int(match.group(1)) < 18:
        raise SystemExit(f"Node.js 18+ is required, but found '{version_text or 'unknown'}'.")

    npm_exe = shutil.which("npm")
    if not npm_exe:
        raise SystemExit("'npm' was not found on PATH. Please install Node.js 18+.")
    return npm_exe


def ensure_backend_venv() -> Path:
    py = venv_python()
    if not py.exists():
        print("[start] Creating backend virtual environment at backend/.venv ...")
        subprocess.run([sys.executable, "-m", "venv", str(VENV_DIR)], check=True)

    probe = subprocess.run(
        [str(py), "-c", "import fastapi, uvicorn, pydantic, multipart"],
        capture_output=True,
        check=False,
    )
    if probe.returncode != 0:
        print("[start] Installing backend dependencies from backend/requirements.txt ...")
        subprocess.run(
            [str(py), "-m", "pip", "install", "-r", str(BACKEND_DIR / "requirements.txt")],
            check=True,
        )
    return py


def ensure_frontend_deps(npm_exe: str) -> None:
    if not (FRONTEND_DIR / "node_modules").exists():
        print("[start] Installing frontend dependencies via npm install ...")
        subprocess.run([npm_exe, "install"], cwd=str(FRONTEND_DIR), check=True)


def detect_lan_ip() -> str:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        return str(sock.getsockname()[0])
    except OSError:
        return "127.0.0.1"
    finally:
        sock.close()


def spawn_process(
    cmd: list[str],
    cwd: Path,
    env: Optional[dict[str, str]] = None,
) -> subprocess.Popen[bytes]:
    kwargs: dict = {"cwd": str(cwd)}
    if env is not None:
        kwargs["env"] = env
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    return subprocess.Popen(cmd, **kwargs)


def stop_process(proc: Optional[subprocess.Popen[bytes]]) -> None:
    if proc is None or proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
    else:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        except ProcessLookupError:
            return
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except ProcessLookupError:
                pass


def print_banner(lan_ip: str, mode: str = "demo") -> None:
    print()
    print("=" * 64)
    print(f"  Volunteer Event Coordinator (APP_MODE={mode})")
    print("=" * 64)
    print(f"  Local URL:    http://localhost:{FRONTEND_PORT}")
    print(f"  LAN (phone):  http://{lan_ip}:{FRONTEND_PORT}")
    print(f"  Public page:  http://localhost:{FRONTEND_PORT}/schedule")
    print(f"  Swagger UI:   http://localhost:{BACKEND_PORT}/docs")
    print()
    if mode == "clean":
        print("  Clean mode: demo accounts and static dev tokens are disabled.")
        print("  Bootstrap admin account: username 'admin' (BOOTSTRAP_ADMIN_PASSWORD).")
    else:
        print("  Demo accounts:")
        print("    admin        / admin123        (platform governance)")
        print("    organizer    / organizer123    (full access + PII)")
        print("    coordinator  / coordinator123  (mobile check-in, no PII)")
        print("    volunteer    / volunteer123    (personal schedule, v_001)")
    print("=" * 64)
    print("  Press Ctrl+C to stop both services.")
    print()


def _http_json(
    url: str,
    method: str = "GET",
    payload: Optional[dict] = None,
    token: Optional[str] = None,
) -> tuple[int, str, dict]:
    headers = {}
    data: Optional[bytes] = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode("utf-8")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=5) as resp:
        raw = resp.read().decode("utf-8")
        return resp.status, raw, json.loads(raw)


def run_smoke_check() -> int:
    deadline = time.monotonic() + 90.0
    last_error = "timeout"
    schedule_raw = ""
    schedule_status = 0

    while time.monotonic() < deadline:
        try:
            schedule_status, schedule_raw, _ = _http_json(PUBLIC_SCHEDULE_URL)
            if schedule_status == 200:
                break
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            last_error = str(exc)
        time.sleep(0.5)

    if schedule_status != 200:
        print(f"[check] FAILED: proxy did not respond with 200 ({last_error})")
        return 1

    if '"pii"' in schedule_raw:
        print("[check] FAILED: public schedule leaked 'pii' key.")
        return 1
    print(f"[check] GET {PUBLIC_SCHEDULE_URL} -> {schedule_status} OK (no pii)")

    _, _, org_login = _http_json(
        LOGIN_URL,
        method="POST",
        payload={"username": "organizer", "password": "organizer123"},
    )
    _, _, coord_login = _http_json(
        LOGIN_URL,
        method="POST",
        payload={"username": "coordinator", "password": "coordinator123"},
    )

    _, _, org_vols = _http_json(VOLUNTEERS_URL, token=org_login["token"])
    _, coord_raw, coord_vols = _http_json(VOLUNTEERS_URL, token=coord_login["token"])

    org_has_pii = all("pii" in item for item in org_vols["items"]) and len(org_vols["items"]) > 0
    coord_has_pii = any("pii" in item for item in coord_vols["items"]) or ('"pii"' in coord_raw)

    print(f"[check] organizer has pii: {org_has_pii} (items={org_vols['total']})")
    print(f"[check] coordinator has pii: {coord_has_pii} (items={coord_vols['total']})")

    if not org_has_pii or coord_has_pii:
        print("[check] FAILED: PII stripping invariant violated.")
        return 1

    print("[check] PASSED")
    return 0


def build_arg_parser() -> argparse.ArgumentParser:
    default_mode = (
        "clean"
        if os.environ.get("APP_MODE", "").strip().lower() == "clean"
        else "demo"
    )
    parser = argparse.ArgumentParser(
        description="Start the Volunteer Event Coordinator backend and frontend together."
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Start both services, verify proxy and PII stripping, then shut down.",
    )
    parser.add_argument(
        "--mode",
        choices=("demo", "clean"),
        default=default_mode,
        help="Runtime APP_MODE passed to the backend (default: normalized APP_MODE env or 'demo').",
    )
    return parser


def main() -> int:
    parser = build_arg_parser()
    args = parser.parse_args()

    npm_exe = check_prerequisites()
    py_exe = ensure_backend_venv()
    ensure_frontend_deps(npm_exe)

    backend_cmd = [
        str(py_exe),
        "-m",
        "uvicorn",
        "app.main:app",
        "--host",
        "0.0.0.0",
        "--port",
        str(BACKEND_PORT),
        "--reload",
        "--reload-dir",
        "app",
    ]
    frontend_cmd = [
        npm_exe,
        "run",
        "dev",
        "--",
        "--host",
        "0.0.0.0",
        "--port",
        str(FRONTEND_PORT),
        "--strictPort",
    ]

    backend_proc: Optional[subprocess.Popen[bytes]] = None
    frontend_proc: Optional[subprocess.Popen[bytes]] = None
    stopping = False

    def handle_signal(_signum: int, _frame: object) -> None:
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGINT, handle_signal)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, handle_signal)

    backend_env = {**os.environ, "APP_MODE": args.mode}
    try:
        backend_proc = spawn_process(backend_cmd, BACKEND_DIR, env=backend_env)
        frontend_proc = spawn_process(frontend_cmd, FRONTEND_DIR)

        if args.check:
            return run_smoke_check()

        print_banner(detect_lan_ip(), mode=args.mode)

        while not stopping:
            if backend_proc.poll() is not None:
                print(f"[start] Backend exited with code {backend_proc.returncode}. Stopping frontend.")
                return backend_proc.returncode or 1
            if frontend_proc.poll() is not None:
                print(f"[start] Frontend exited with code {frontend_proc.returncode}. Stopping backend.")
                return frontend_proc.returncode or 1
            time.sleep(0.5)

        print("\n[start] Shutting down services...")
        return 0
    except KeyboardInterrupt:
        print("\n[start] Interrupted. Shutting down services...")
        return 0
    finally:
        stop_process(frontend_proc)
        stop_process(backend_proc)


if __name__ == "__main__":
    raise SystemExit(main())
