"""Standalone supervised Telegram worker entrypoint.

Runs the CivicHelp Telegram receiver/processor/outbox/SLA worker in its own OS or Docker
process so Telegram operations continue independently of the API process and independently
of any interactive IDE session.
"""

from __future__ import annotations

import asyncio
import logging
import os
import signal
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.telegram.worker import telegram_worker

logger = logging.getLogger("civicpulse.telegram.standalone")
HEARTBEAT_PATH = Path(os.environ.get("CIVICPULSE_WORKER_HEARTBEAT", str(Path(tempfile.gettempdir()) / "civicpulse_worker_alive")))


async def _run_standalone() -> int:
    settings = get_settings()
    configure_logging(settings.log_level)

    if not settings.telegram_bot_token:
        logger.error("TELEGRAM_BOT_TOKEN is not configured; standalone Telegram worker exiting.")
        return 1

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()

    def _request_stop(signum: int) -> None:
        logger.info("Received signal %d; shutting down Telegram worker cleanly.", signum)
        stop_event.set()

    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, _request_stop, sig)
        except NotImplementedError:
            signal.signal(sig, lambda s, _f: _request_stop(s))

    host: Any = SimpleNamespace(state=SimpleNamespace())
    logger.info(
        "Starting standalone CivicHelp Telegram worker",
        extra={
            "fields": {
                "app_env": settings.app_env,
                "telegram_mode": settings.telegram_mode,
                "free_only": settings.free_only,
            }
        },
    )

    async with telegram_worker(host, settings):
        while not stop_event.is_set():
            try:
                state_val = str((getattr(host.state, "telegram_status", None) or {}).get("state", "unknown"))
                HEARTBEAT_PATH.write_text(f"{state_val}\n", encoding="utf-8")
            except OSError:
                pass
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=5.0)
            except TimeoutError:
                continue

    try:
        HEARTBEAT_PATH.unlink(missing_ok=True)
    except OSError:
        pass
    logger.info("Standalone CivicHelp Telegram worker stopped.")
    return 0


def main() -> None:
    sys.exit(asyncio.run(_run_standalone()))


if __name__ == "__main__":
    main()
