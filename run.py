"""One-command local startup and environment validator for CivicPulse Bengaluru."""

from __future__ import annotations

import argparse
from pathlib import Path
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = ROOT_DIR / "backend"
FRONTEND_DIR = ROOT_DIR / "frontend"

sys.path.insert(0, str(BACKEND_DIR))
from app.core.config import get_settings  # noqa: E402
from workers.ai_worker import run_worker_healthcheck  # noqa: E402


def verify_environment() -> int:
    """Validate configuration, AI worker artifact, and legacy frontend assets."""
    settings = get_settings()
    worker = run_worker_healthcheck()
    if worker["status"] != "ok":
        print(f"ERROR: AI worker check failed: {worker}", file=sys.stderr)
        return 1
    if not (FRONTEND_DIR / "pages" / "login.html").exists():
        print("ERROR: Legacy frontend pages missing.", file=sys.stderr)
        return 1

    print(
        f"Config OK | app={settings.app_name} env={settings.app_env} "
        f"api={settings.api_host}:{settings.api_port} "
        f"legacy_web={settings.frontend_legacy_port} "
        f"ai_sample={worker['sample_category']}/{worker['sample_priority']}"
    )
    return 0


def wait_for_health(url: str, timeout_s: float = 15.0) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1.5) as resp:
                if resp.status == 200:
                    return True
        except (urllib.error.URLError, TimeoutError):
            time.sleep(0.3)
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description="CivicPulse Bengaluru Local Runner")
    parser.add_argument(
        "--check",
        action="store_true",
        help="Validate configuration and dependencies without starting servers.",
    )
    parser.add_argument(
        "--with-next",
        action="store_true",
        help="Also launch Next.js Citizen Web (3000) and Gov Web (3001) dev servers.",
    )
    args = parser.parse_args()

    if verify_environment() != 0:
        return 1
    if args.check:
        return 0

    settings = get_settings()
    procs: list[subprocess.Popen[bytes]] = []

    def shutdown(_signum=None, _frame=None):
        for proc in reversed(procs):
            if proc.poll() is None:
                proc.terminate()
        for proc in reversed(procs):
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
        sys.exit(0)

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    procs.append(
        subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "main:app",
                "--host",
                settings.api_host,
                "--port",
                str(settings.api_port),
                # The app reads proxy headers itself, from TRUSTED_PROXIES only.
                "--no-proxy-headers",
            ],
            cwd=str(BACKEND_DIR),
        )
    )
    procs.append(
        subprocess.Popen(
            [
                sys.executable,
                str(FRONTEND_DIR / "serve.py"),
                settings.api_host,
                str(settings.frontend_legacy_port),
                str(settings.api_port),
            ],
        )
    )

    if args.with_next:
        procs.append(
            subprocess.Popen(
                ["npm", "--workspace=@civicpulse/citizen-web", "run", "dev"],
                cwd=str(ROOT_DIR),
            )
        )
        procs.append(
            subprocess.Popen(
                ["npm", "--workspace=@civicpulse/gov-web", "run", "dev"],
                cwd=str(ROOT_DIR),
            )
        )

    health_ok = wait_for_health(f"http://{settings.api_host}:{settings.api_port}/healthz")
    print(f"Backend API:      http://{settings.api_host}:{settings.api_port} (health={health_ok})")
    print(f"API Docs:         http://{settings.api_host}:{settings.api_port}/docs")
    print(f"Legacy Citizen:   http://{settings.api_host}:{settings.frontend_legacy_port}/pages/login.html")
    print(f"Legacy Officer:   http://{settings.api_host}:{settings.frontend_legacy_port}/pages/officer-login.html")
    if args.with_next:
        print(f"Next Citizen Web: http://{settings.api_host}:{settings.citizen_web_port}")
        print(f"Next Gov Web:     http://{settings.api_host}:{settings.gov_web_port}")

    try:
        while True:
            for proc in procs:
                if proc.poll() is not None:
                    shutdown()
            time.sleep(0.5)
    except KeyboardInterrupt:
        shutdown()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
