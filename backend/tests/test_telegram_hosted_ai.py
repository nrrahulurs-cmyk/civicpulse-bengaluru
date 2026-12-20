"""Test the free quota guard and optional AI through Telegram intake."""

import base64
import io
import json
from unittest.mock import patch

import httpx
from PIL import Image
from pydantic import SecretStr
from sqlalchemy import func, select
from telegram_harness import TelegramHarness

from app.ai import civic_ai, hosted_reader
from app.core.config import Settings
from app.db.models import Attachment, Grievance
from app.messaging.intake_extractor import classify_bilingual_complaint
from app.messaging.transcriber import TranscriptResult

ACCOUNT = "a" * 32
TOKEN = SecretStr("test-hosted-reader-token")


def _enable(settings: Settings) -> Settings:
    return settings.model_copy(update={
        "cloudflare_ai_enabled": True, "cloudflare_account_id": ACCOUNT, "cloudflare_api_token": TOKEN,
    })


def _free_account() -> httpx.Response:
    return httpx.Response(200, json={"success": True, "result": [], "result_info": {"total_count": 0}})


class HostedAITest(TelegramHarness):
    def test_subscription_check_blocks_inference(self) -> None:
        settings = _enable(self.settings)
        requests = []

        responses = [
            httpx.Response(403),
            httpx.Response(200, json={"success": True, "result": [{"id": "some-plan"}]}),
            httpx.Response(200, json={"success": True, "result": [], "result_info": {"total_pages": 2}}),
            httpx.Response(200, json={"success": True, "result": [], "result_info": {"next_page": True}}),
            httpx.Response(200, json={"success": True}),
        ]
        replies = iter(responses)

        def server(request: httpx.Request) -> httpx.Response:
            requests.append(request.method)
            return next(replies)

        with httpx.Client(transport=httpx.MockTransport(server)) as client, patch.object(hosted_reader, "_CLIENT", client):
            assert civic_ai.read_text("Pothole near a bus stop", self.settings, hosted=True) is None
            assert requests == []
            for _ in responses:
                assert civic_ai.read_text("Pothole near a bus stop", settings, hosted=True) is None
        assert requests == ["GET"] * len(responses)

    def test_quota_error_uses_local_reader(self) -> None:
        settings = _enable(self.settings)
        methods = []

        def server(request: httpx.Request) -> httpx.Response:
            methods.append(request.method)
            return _free_account() if request.method == "GET" else httpx.Response(429)

        answer = {
            "category_code": "roads", "summary_en": "Pothole near a bus stop", "language": "en",
        }
        with (
            httpx.Client(transport=httpx.MockTransport(server)) as client,
            patch.object(hosted_reader, "_CLIENT", client),
            patch.object(civic_ai, "_chat", return_value=(answer, 0.1)),
        ):
            result = civic_ai.read_text("Pothole near a bus stop", settings, hosted=True)
        assert result is not None
        assert result.category == "roads"
        assert result.engine == f"ollama:{settings.local_llm_model}"
        assert methods == ["GET", "POST"]

    def test_consent_redaction_voice_local_and_confirmation(self) -> None:
        self.settings = _enable(self.settings)
        sent = []

        def server(request: httpx.Request) -> httpx.Response:
            assert request.url.host == "api.cloudflare.com"
            assert request.headers["Authorization"] == f"Bearer {TOKEN.get_secret_value()}"
            if request.method == "GET":
                assert request.url.path.endswith("/subscriptions")
                return _free_account()
            assert request.url.path.endswith("/ai/v1/chat/completions")
            payload = json.loads(request.content)
            sent.append(payload)
            if payload["model"] == hosted_reader.VISION_MODEL:
                uri = payload["messages"][0]["content"][1]["image_url"]["url"]
                with Image.open(io.BytesIO(base64.b64decode(uri.split(",", 1)[1]))) as image:
                    assert not image.getexif()
                answer = {"description_en": "Road damage", "category_code": "roads", "is_civic_problem": True}
            else:
                assert payload["model"] == hosted_reader.TEXT_MODEL
                assert "citizen@example.com" not in payload["messages"][1]["content"]
                answer = {"summary_en": "Pothole near a bus stop", "category_code": "roads", "language": "mixed"}
            return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(answer)}}]})

        with httpx.Client(transport=httpx.MockTransport(server)) as client, patch.object(hosted_reader, "_CLIENT", client):
            self.agree()
            self.telegram.push(text="There is a pothole near a bus stop")
            self.run_bot()
            assert not sent
            self.telegram.push(text="/ai")
            self.run_bot()
            allow = next(key for key in self.telegram.buttons() if key.startswith("hosted_ai_yes:"))
            self.telegram.tap(allow)
            self.run_bot()
            assert not sent

            self.telegram.push(photo=[{"file_id": "photo", "width": 64, "height": 64}],
                               caption="ಗುಂಡಿ ದೊಡ್ಡದಾಗಿದೆ. citizen@example.com")
            self.run_bot()
            assert [payload["model"] for payload in sent] == [hosted_reader.VISION_MODEL, hosted_reader.TEXT_MODEL]

            self.telegram.push(voice={"file_id": "voice", "mime_type": "audio/wav"})
            with patch("app.messaging.conversation.transcribe_media_file", return_value=TranscriptResult(
                "The pothole is dangerous on a bicycle", "en", "whisper.cpp:turbo", 1,
            )):
                self.run_bot()
            self.telegram.push(location={"latitude": 12.9279, "longitude": 77.6271})
            self.run_bot()
            assert len(sent) == 2
            self.telegram.push(text="/ai")
            self.run_bot()
            keep_local = next(key for key in self.telegram.buttons() if key.startswith("hosted_ai_no:"))
            self.telegram.tap(keep_local)
            self.run_bot()
            self.telegram.tap("continue")
            self.run_bot()
            submit = next(key for key in self.telegram.buttons() if key.startswith("submit_grievance:"))
            with self.sessions() as db:
                assert db.scalar(select(func.count()).select_from(Grievance)) == 0
                assert db.scalar(select(func.count()).select_from(Attachment)) == 0
            self.telegram.tap(submit)
            self.run_bot()
            with self.sessions() as db:
                assert db.scalar(select(func.count()).select_from(Grievance)) == 1
                assert sorted(db.scalars(select(Attachment.media_kind))) == ["audio", "image"]

            self.telegram.push(text="There is a large garbage pile near the bus stop")
            self.run_bot()
            self.telegram.tap(allow)
            self.run_bot()
            assert "expired" in self.telegram.sent[-1]["text"].lower()
            assert len(sent) == 2


def test_disagreeing_model_cannot_add_unrelated_hazards() -> None:
    with patch("app.messaging.intake_extractor.read_text", return_value=civic_ai.TextReading(
        "Tree in the road", "Fallen tree", "public_health", None, ("fallen_tree",), "kn", "test", 0.1,
    )):
        result = classify_bilingual_complaint("ನಮ್ಮ ರಸ್ತೆಯಲ್ಲಿ ದೊಡ್ಡ ಗುಂಡಿ ಇದೆ", settings=Settings(local_llm_enabled=False))
    assert result["category_code"] == "roads"
    assert result["hazards"] == ()
    assert result["llm_title_hint"] is None
