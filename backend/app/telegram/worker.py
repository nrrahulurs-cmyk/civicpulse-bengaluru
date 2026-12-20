"""Run the Telegram bot beside the API: receive, process and reply.

Updates arrive by long polling, or by webhook when TELEGRAM_MODE=webhook, and never by both. One
server at a time runs the bot. The others wait, and take over if it stops.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any

import httpx
from fastapi import FastAPI
from sqlalchemy import Connection, text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings
from app.db.base import build_engine
from app.messaging.evidence_retention import expire_staged_evidence
from app.messaging.outbox import process_next_reply
from app.services.sla_engine import run_sla_sweep_session
from app.telegram.client import TelegramError, call, new_client
from app.telegram.inbox import accept_updates, expire_updates, process_next_update, release_claims
from app.telegram.updates import ALLOWED_UPDATES

logger = logging.getLogger(__name__)
_POLL_SECONDS = 10
_WEBHOOK_CHECK_SECONDS = 30
_PROCESSORS = 3
_LEASE_KEY = 447080003


class BotLease:
    """A database lock held by the one server that runs this bot. It ends with the connection."""

    def __init__(self, settings: Settings) -> None:
        self._engine = build_engine(settings.database_url)
        self._keys = {"key": _LEASE_KEY, "bot": settings.telegram_bot_id % 2**31}
        self._connection: Connection | None = None

    def hold(self) -> bool:
        if self._engine.dialect.name != "postgresql":
            return True
        if self._connection is not None:
            try:
                self._connection.execute(text("SELECT 1"))
                return True
            except SQLAlchemyError:
                self._connection.invalidate()
                self._connection.close()
                self._connection = None
        connection = self._engine.connect().execution_options(isolation_level="AUTOCOMMIT")
        if connection.scalar(text("SELECT pg_try_advisory_lock(:key, :bot)"), self._keys):
            self._connection = connection
            return True
        connection.close()
        return False

    def release(self) -> None:
        if self._connection is not None:
            try:
                self._connection.execute(text("SELECT pg_advisory_unlock(:key, :bot)"), self._keys)
            except SQLAlchemyError:
                self._connection.invalidate()
            self._connection.close()
            self._connection = None


class TelegramReceiver:
    def __init__(self, settings: Settings, client: httpx.Client) -> None:
        self.settings = settings
        self.client = client
        self.offset: int | None = None

    def connect(self) -> str:
        """Check the bot's identity, then select one way of receiving updates."""
        bot = call(self.client, self.settings, "getMe")
        if not isinstance(bot, dict) or bot.get("id") != self.settings.telegram_bot_id or not bot.get("is_bot"):
            raise TelegramError("credential")
        if self.settings.telegram_mode == "webhook":
            call(self.client, self.settings, "setWebhook", {
                "url": self.settings.telegram_webhook_url,
                "secret_token": self.settings.telegram_webhook_secret,
                "allowed_updates": ALLOWED_UPDATES, "max_connections": 10, "drop_pending_updates": False,
            })
        else:
            call(self.client, self.settings, "deleteWebhook", {"drop_pending_updates": False})
        return str(bot.get("username") or "")

    def poll_once(self) -> int:
        """Telegram keeps an update until a later offset confirms it, so confirm only after saving."""
        payload: dict[str, Any] = {"timeout": _POLL_SECONDS, "allowed_updates": ALLOWED_UPDATES}
        if self.offset is not None:
            payload["offset"] = self.offset
        updates = call(self.client, self.settings, "getUpdates", payload, timeout=_POLL_SECONDS + 10) or []
        accept_updates(self.settings, updates)
        if updates:
            self.offset = max(update["update_id"] for update in updates) + 1
        return len(updates)

    def check_webhook(self) -> dict[str, Any]:
        info = call(self.client, self.settings, "getWebhookInfo") or {}
        if info.get("url") != self.settings.telegram_webhook_url:
            # Another program changed it. Taking it back would start a fight between the two.
            raise TelegramError("permanent", 409)
        failed_at = info.get("last_error_date")
        return {
            "webhook_waiting": info.get("pending_update_count"),
            "webhook_last_error_at": datetime.fromtimestamp(failed_at, UTC).isoformat() if failed_at else None,
        }


@asynccontextmanager
async def telegram_worker(app: FastAPI, settings: Settings) -> AsyncIterator[None]:
    """Supervise the bot for the lifetime of the API. Every loop survives its own errors."""
    status: dict[str, Any] = {"state": "off", "username": None, "mode": None, "last_check_at": None}
    app.state.telegram_status = status
    if not settings.telegram_bot_token:
        yield
        return
    injected = getattr(app.state, "telegram_http_client", None)
    client = injected if isinstance(injected, httpx.Client) else new_client(settings)
    receiver = TelegramReceiver(settings, client)
    lease = BotLease(settings)
    stop = asyncio.Event()
    running = False
    status.update(state="connecting", mode=settings.telegram_mode)

    async def pause(seconds: float) -> None:
        try:
            await asyncio.wait_for(stop.wait(), timeout=seconds)
        except TimeoutError:
            pass

    async def receive() -> None:
        nonlocal running
        delay, connected = 2.0, False
        while not stop.is_set():
            try:
                if not await asyncio.to_thread(lease.hold):
                    running, connected = False, False
                    status["state"] = "standby"
                    await pause(5)
                    continue
                if not running:
                    await asyncio.to_thread(release_claims, settings)
                    running = True
                if not connected:
                    status["username"] = await asyncio.to_thread(receiver.connect)
                    connected = True
                    logger.info("Telegram bot connected", extra={"fields": {
                        "username": status["username"], "mode": settings.telegram_mode,
                    }})
                if settings.telegram_mode == "webhook":
                    status.update(await asyncio.to_thread(receiver.check_webhook))
                else:
                    count = await asyncio.to_thread(receiver.poll_once)
                    if count:
                        logger.info("Telegram updates saved", extra={"fields": {"count": count}})
                status.update(state="connected", last_check_at=datetime.now(UTC).isoformat())
                delay = 2.0
                if settings.telegram_mode == "webhook":
                    await pause(_WEBHOOK_CHECK_SECONDS)
            except TelegramError as exc:
                if exc.kind == "credential":
                    status["state"], wait = "rejected", 300.0
                elif exc.code == 409:
                    # Another program receives for this bot.
                    status["state"], wait = "conflict", 60.0
                else:
                    status["state"], wait = "unavailable", max(delay, exc.retry_after or 0)
                    delay = min(delay * 2, 60)
                logger.warning("%s", exc, extra={"fields": {"state": status["state"], "retry_in": wait}})
                await pause(wait)
            except Exception as exc:
                status["state"] = "unavailable"
                logger.warning("Telegram updates could not be saved", extra={"fields": {
                    "error": type(exc).__name__, "retry_in": delay,
                }})
                await pause(delay)
                delay = min(delay * 2, 60)

    async def process() -> None:
        while not stop.is_set():
            try:
                if running and await asyncio.to_thread(process_next_update, settings, client):
                    continue
            except Exception as exc:
                logger.warning("Telegram inbox is unavailable", extra={"fields": {"error": type(exc).__name__}})
                await pause(5)
            await pause(0.5)

    async def send() -> None:
        next_cleanup = 0.0
        while not stop.is_set():
            try:
                if running:
                    if await asyncio.to_thread(process_next_reply, settings, client):
                        continue
                    if time.monotonic() >= next_cleanup:
                        next_cleanup = time.monotonic() + 60
                        await asyncio.to_thread(expire_staged_evidence, settings)
                        await asyncio.to_thread(expire_updates, settings)
                        await asyncio.to_thread(run_sla_sweep_session, settings)
            except Exception as exc:
                logger.warning("Telegram outbox is unavailable", extra={"fields": {"error": type(exc).__name__}})
                await pause(5)
            await pause(0.5)

    tasks = [asyncio.create_task(loop()) for loop in (receive, send, *[process] * _PROCESSORS)]
    try:
        yield
    finally:
        stop.set()
        await asyncio.gather(*tasks)
        await asyncio.to_thread(lease.release)
        if injected is None:
            client.close()
