"""Sliding-window rate limiter and 5-strike 15-minute account lockout."""

from __future__ import annotations

import hashlib
import ipaddress
import math
import threading
import time
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, Request, status

from app.core.config import Settings, get_settings
from app.db.models import Citizen, Officer

MAX_FAILED_LOGIN_ATTEMPTS = 5
LOCKOUT_DURATION_MINUTES = 15


_SWEEP_INTERVAL_SECONDS = 60


def _settings_for(request: Request) -> Settings:
    settings = getattr(request.app.state, "settings", None)
    return settings if isinstance(settings, Settings) else get_settings()


def client_ip(request: Request) -> str:
    """Return the caller's address, believing X-Forwarded-For only from our own proxies."""
    address = request.client.host if request.client else "unknown"
    proxies = _settings_for(request).trusted_proxy_networks
    hops = [hop.strip() for hop in ",".join(request.headers.getlist("X-Forwarded-For")).split(",")]
    # Each proxy appends the address it saw, so read from the right and stop at the first stranger.
    while hops and proxies:
        try:
            if not any(ipaddress.ip_address(address) in network for network in proxies):
                break
            address = str(ipaddress.ip_address(hops.pop()))
        except ValueError:
            break
    return address


def hash_client_ip(request: Request) -> str:
    """Hash client IP for privacy-preserving rate-limit & audit correlation."""
    raw_ip = client_ip(request)
    return hashlib.sha256(raw_ip.encode("utf-8")).hexdigest()[:32]


class SlidingWindowRateLimiter:
    """Thread-safe in-process sliding-window rate limiter scoped per app instance."""

    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()
        self._next_sweep = 0.0

    def check(self, key: str, *, max_requests: int, window_seconds: int) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            if now >= self._next_sweep:
                # Drop idle callers so that memory does not grow with every new address.
                self._next_sweep = now + _SWEEP_INTERVAL_SECONDS
                for idle in [name for name, hits in self._buckets.items() if not hits or hits[-1] <= cutoff]:
                    del self._buckets[idle]
            bucket = self._buckets[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= max_requests:
                retry_after = max(1, math.ceil(window_seconds - (now - bucket[0])))
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many requests. Please wait before trying again.",
                    headers={"Retry-After": str(retry_after)},
                )
            bucket.append(now)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


def enforce_rate_limit(request: Request, bucket_name: str, *, limit_multiplier: int = 1) -> None:
    """Apply configured sliding-window rate limits per endpoint bucket and IP hash."""
    cfg = _settings_for(request)

    limiter = getattr(request.app.state, "rate_limiter", None)
    if not isinstance(limiter, SlidingWindowRateLimiter):
        limiter = SlidingWindowRateLimiter()
        request.app.state.rate_limiter = limiter

    ip_key = hash_client_ip(request)
    max_requests = max(1, cfg.auth_rate_limit_max * limit_multiplier)
    limiter.check(
        f"{bucket_name}:{ip_key}",
        max_requests=max_requests,
        window_seconds=cfg.auth_rate_limit_window_seconds,
    )


def _ensure_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


def check_account_lockout(subject: Citizen | Officer) -> None:
    """Reject authentication if the account is currently locked due to failed logins."""
    locked_until = _ensure_utc(subject.locked_until)
    now = datetime.now(UTC)
    if locked_until is not None and locked_until > now:
        retry_after = max(1, int((locked_until - now).total_seconds()))
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Account temporarily locked due to repeated failed attempts. Try again later.",
            headers={"Retry-After": str(retry_after)},
        )


def record_failed_login(subject: Citizen | Officer) -> bool:
    """Increment failure counter and lock account for 15 minutes at strike 5. Returns locked flag."""
    now = datetime.now(UTC)
    locked_until = _ensure_utc(subject.locked_until)
    if locked_until is not None and locked_until <= now:
        subject.failed_login_count = 0
        subject.locked_until = None

    subject.failed_login_count = int(subject.failed_login_count or 0) + 1
    if subject.failed_login_count >= MAX_FAILED_LOGIN_ATTEMPTS:
        subject.locked_until = now + timedelta(minutes=LOCKOUT_DURATION_MINUTES)
        return True
    return False


def clear_failed_logins(subject: Citizen | Officer) -> None:
    """Reset failed attempt counters upon successful authentication."""
    subject.failed_login_count = 0
    subject.locked_until = None
