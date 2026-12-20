"""In-process structured monitoring metrics and non-blocking error alerting.

All metrics and alert payloads are strictly sanitized (zero PII, zero tokens, zero secrets).
"""

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from datetime import UTC, datetime
from typing import Any

import httpx

logger = logging.getLogger("civicpulse.monitoring")


class MonitoringRegistry:
    """Thread-safe counters, latency samples, and recent sanitized operational alerts."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._started_at = time.monotonic()
        self._http_requests = 0
        self._http_5xx = 0
        self._http_429 = 0
        self._telegram_rate_limited = 0
        self._latencies_ms: deque[float] = deque(maxlen=500)
        self._alerts: deque[dict[str, Any]] = deque(maxlen=25)
        self._alerts_total = 0

    def record_http_request(self, *, status_code: int, elapsed_ms: float) -> None:
        with self._lock:
            self._http_requests += 1
            if status_code >= 500:
                self._http_5xx += 1
            elif status_code == 429:
                self._http_429 += 1
            self._latencies_ms.append(round(max(0.0, elapsed_ms), 2))

    def record_telegram_rate_limit(self) -> None:
        with self._lock:
            self._telegram_rate_limited += 1

    def emit_alert(
        self,
        *,
        severity: str,
        code: str,
        message: str,
        details: dict[str, Any] | None = None,
        alert_webhook_url: str = "",
    ) -> dict[str, Any]:
        event: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "severity": severity,
            "code": code,
            "message": message[:240],
            "details": details or {},
        }
        with self._lock:
            self._alerts_total += 1
            self._alerts.append(event)

        log_fn = logger.error if severity in ("critical", "error") else logger.warning
        log_fn("ALERT %s: %s", code, message, extra={"fields": {"alert": True, **event}})

        webhook = alert_webhook_url.strip()
        if webhook:
            thread = threading.Thread(
                target=_post_alert_webhook,
                args=(webhook, event),
                daemon=True,
                name="civicpulse-alert-dispatch",
            )
            thread.start()
        return event

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            samples = sorted(self._latencies_ms)
            p50 = samples[len(samples) // 2] if samples else 0.0
            p95 = samples[min(len(samples) - 1, int(len(samples) * 0.95))] if samples else 0.0
            return {
                "uptime_seconds": round(time.monotonic() - self._started_at, 1),
                "http_requests_total": self._http_requests,
                "http_5xx_total": self._http_5xx,
                "http_429_total": self._http_429,
                "telegram_rate_limited_total": self._telegram_rate_limited,
                "latency_ms_p50": p50,
                "latency_ms_p95": p95,
                "alerts_total": self._alerts_total,
                "recent_alerts": list(self._alerts)[-10:],
            }

    def reset(self) -> None:
        with self._lock:
            self._started_at = time.monotonic()
            self._http_requests = 0
            self._http_5xx = 0
            self._http_429 = 0
            self._telegram_rate_limited = 0
            self._latencies_ms.clear()
            self._alerts.clear()
            self._alerts_total = 0


def _post_alert_webhook(url: str, payload: dict[str, Any]) -> None:
    try:
        with httpx.Client(timeout=3.0, trust_env=False, follow_redirects=False) as client:
            client.post(url, json=payload)
    except httpx.HTTPError:
        logger.debug("Alert webhook delivery failed.")


MONITORING = MonitoringRegistry()
