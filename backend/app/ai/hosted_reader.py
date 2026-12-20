"""Optional Workers AI recommendations on an account with no subscriptions."""

from __future__ import annotations

import base64
import json
import logging
import re
from typing import Any

import httpx

from app.core.config import Settings

TEXT_MODEL = "@cf/openai/gpt-oss-120b"
VISION_MODEL = "@cf/google/gemma-4-26b-a4b-it"
_ACCOUNT_ID = re.compile(r"[a-fA-F0-9]{32}")
_CLIENT = httpx.Client(trust_env=False, follow_redirects=False)
_LOGGER = logging.getLogger("civicpulse.ai.hosted")


def configured(settings: Settings) -> bool:
    return bool(
        settings.cloudflare_ai_enabled
        and _ACCOUNT_ID.fullmatch(settings.cloudflare_account_id)
        and settings.cloudflare_api_token.get_secret_value().strip()
    )


def read(
    settings: Settings, messages: list[dict[str, Any]], *, image: str | None = None,
) -> dict[str, Any] | None:
    """Accept only a dedicated account with a verified empty subscription list (zero billing)."""
    if not configured(settings):
        return None
    base = f"https://api.cloudflare.com/client/v4/accounts/{settings.cloudflare_account_id}"
    headers = {"Authorization": f"Bearer {settings.cloudflare_api_token.get_secret_value()}"}
    try:
        # Under FREE_ONLY (default True), strictly verify the account has zero active paid subscriptions.
        plan = _CLIENT.get(f"{base}/subscriptions", headers=headers, timeout=4).raise_for_status().json()
        if (
            not isinstance(plan, dict) or plan.get("success") is not True or plan.get("result") != []
            or (plan.get("result_info") or {}).get("total_count", 0) != 0
            or (plan.get("result_info") or {}).get("total_pages", 1) > 1
            or (plan.get("result_info") or {}).get("next_page", False) is not False
        ):
            _LOGGER.warning(
                "Hosted AI blocked (free_only=%s): account must have zero active subscriptions.",
                settings.free_only,
            )
            return None

        payload: dict[str, Any] = {
            "model": TEXT_MODEL, "messages": messages, "max_completion_tokens": 700,
            "reasoning_effort": "low", "response_format": {"type": "json_object"},
            "options": {"rejectIfBusy": True},
        }
        if image is not None:
            if len(base64.b64decode(image, validate=True)) > 512 * 1024:
                return None
            payload.update({
                "model": VISION_MODEL,
                "messages": [{"role": "user", "content": [
                    {"type": "text", "text": messages[0]["content"]},
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image}"}},
                ]}],
                "chat_template_kwargs": {"enable_thinking": False},
            })
            payload.pop("reasoning_effort")
        response = _CLIENT.post(
            f"{base}/ai/v1/chat/completions", headers=headers, timeout=15, json=payload,
        ).raise_for_status().json()
        content = response["choices"][0]["message"]["content"]
        if isinstance(content, str):
            content = content.strip()
            if content.startswith("```json") and content.endswith("```"):
                content = content[7:-3].strip()
            content = json.loads(content)
        return content if isinstance(content, dict) else None
    except (httpx.HTTPError, ValueError, TypeError, AttributeError, KeyError, IndexError):
        return None
