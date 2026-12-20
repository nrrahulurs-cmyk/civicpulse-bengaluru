"""Telegram Bot API requests. The token is part of every URL, so URLs and raw errors are never logged."""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from typing import Any, Literal

import httpx

from app.core.config import Settings
from app.media.validator import media_byte_limit
from app.messaging.media_client import MediaDownloadError, store_validated_media

_API = "https://api.telegram.org"
# Telegram does not serve larger files to bots.
_MAX_DOWNLOAD_BYTES = 20 * 1024 * 1024
_MAX_RETRY_AFTER = 300
_FORBIDDEN_PAID_METHODS = frozenset(
    {
        "sendInvoice",
        "createInvoiceLink",
        "sendPaidMedia",
        "refundStarPayment",
        "getStarTransactions",
        "editUserStarSubscription",
    }
)


@dataclass
class TelegramError(Exception):
    """`unknown` means Telegram may already have acted on the request."""

    kind: Literal["retry", "credential", "permanent", "unknown"]
    code: int | None = None
    retry_after: int | None = None
    unreachable_reason: str | None = None

    def __str__(self) -> str:
        return f"Telegram request failed ({self.kind}{f' #{self.code}' if self.code else ''})"


def _classify_unreachable_reason(code: int, body: Any) -> str | None:
    if code not in (400, 403) or not isinstance(body, dict):
        return None
    desc = str(body.get("description") or "").lower()
    if "blocked by the user" in desc or "bot was blocked" in desc:
        return "blocked_by_user"
    if "user is deactivated" in desc:
        return "user_deactivated"
    if "user_deleted" in desc or "account deleted" in desc:
        return "account_deleted"
    if "chat not found" in desc or "peer_id_invalid" in desc or "can't initiate conversation" in desc:
        return "chat_not_found"
    return None


def new_client(settings: Settings) -> httpx.Client:
    return httpx.Client(timeout=settings.messaging_timeout_seconds, trust_env=False)


def call(
    client: httpx.Client,
    settings: Settings,
    method: str,
    payload: dict[str, Any] | None = None,
    *,
    files: dict[str, Any] | None = None,
    timeout: float | None = None,
) -> Any:
    """Call one Bot API method and return its `result`, or raise TelegramError."""
    if method in _FORBIDDEN_PAID_METHODS:
        raise ValueError(f"Paid Telegram method '{method}' is forbidden under ₹0 free-tier policy.")
    if payload and "allow_paid_broadcast" in payload:
        raise ValueError("Paid Telegram broadcasts (allow_paid_broadcast) are forbidden.")
    url = f"{_API}/bot{settings.telegram_bot_token}/{method}"
    limit = timeout or settings.messaging_timeout_seconds
    try:
        if files:
            fields = {
                key: value if isinstance(value, str) else json.dumps(value)
                for key, value in (payload or {}).items()
            }
            response = client.post(url, data=fields, files=files, timeout=limit, follow_redirects=False)
        else:
            response = client.post(url, json=payload or {}, timeout=limit, follow_redirects=False)
    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout):
        raise TelegramError("retry") from None
    except httpx.HTTPError:
        raise TelegramError("unknown") from None
    try:
        body = response.json()
    except ValueError:
        body = None
    if response.status_code == 200 and isinstance(body, dict) and body.get("ok") is True:
        return body.get("result")
    code = response.status_code
    if code == 429:
        parameters = body.get("parameters") if isinstance(body, dict) else None
        wait = parameters.get("retry_after") if isinstance(parameters, dict) else None
        raise TelegramError("retry", code, min(wait, _MAX_RETRY_AFTER) if type(wait) is int else None)
    # An unrecognised token is reported as 401 or 404.
    if code in (401, 404):
        raise TelegramError("credential", code)
    if code >= 500 or code == 200:
        raise TelegramError("unknown", code)
    raise TelegramError("permanent", code, unreachable_reason=_classify_unreachable_reason(code, body))


def download_telegram_media(
    *,
    file_id: str,
    settings: Settings,
    expected_media_kind: str,
    fallback_mime: str | None = None,
    filename_hint: str | None = None,
    declared_size: int | None = None,
    http_client: httpx.Client | None = None,
) -> tuple[str, str, int, str]:
    """Fetch one citizen file, then validate it and remove its EXIF data."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,256}", file_id):
        raise MediaDownloadError("Invalid Telegram file ID.")
    cap = min(media_byte_limit(expected_media_kind, settings), _MAX_DOWNLOAD_BYTES)
    if type(declared_size) is int and declared_size > cap:
        raise MediaDownloadError("The file is too large.")
    client = http_client or new_client(settings)
    deadline = time.monotonic() + settings.messaging_timeout_seconds
    try:
        info = call(client, settings, "getFile", {"file_id": file_id})
        path = str(info.get("file_path") or "") if isinstance(info, dict) else ""
        if not re.fullmatch(r"[A-Za-z0-9_./-]{1,255}", path) or ".." in path or path.startswith("/"):
            raise MediaDownloadError("Telegram returned an invalid file location.")
        provider_size = info.get("file_size") if isinstance(info, dict) else None
        if type(provider_size) is int and provider_size > cap:
            raise MediaDownloadError("The file is too large.")
        content = bytearray()
        with client.stream(
            "GET", f"{_API}/file/bot{settings.telegram_bot_token}/{path}", follow_redirects=False,
        ) as response:
            if response.status_code != 200:
                raise MediaDownloadError("Telegram file retrieval failed. Please resend the file.")
            length = response.headers.get("content-length", "")
            if length.isdecimal() and int(length) > cap:
                raise MediaDownloadError("The file is too large.")
            for chunk in response.iter_bytes(chunk_size=65536):
                if time.monotonic() > deadline:
                    raise MediaDownloadError("Telegram file download timed out.")
                if len(content) + len(chunk) > cap:
                    raise MediaDownloadError("The file is too large.")
                content.extend(chunk)
    except (TelegramError, httpx.HTTPError):
        raise MediaDownloadError("Telegram file retrieval failed. Please resend the file.") from None
    finally:
        if http_client is None:
            client.close()
    return store_validated_media(
        bytes(content), settings=settings, expected_media_kind=expected_media_kind,
        claimed_mime=fallback_mime or "application/octet-stream", filename_hint=filename_hint,
    )
