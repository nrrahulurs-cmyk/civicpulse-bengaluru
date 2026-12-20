"""Media validation, EXIF removal and the optional local model, independent of any channel."""

from __future__ import annotations

import io
import json
import unittest
from unittest.mock import patch

import httpx
from PIL import Image

from app.ai import civic_ai
from app.core.config import Settings
from app.media.validator import MediaValidationError, validate_and_sanitize_media
from app.messaging.intake_extractor import classify_bilingual_complaint


def _make_jpeg_with_exif_gps() -> bytes:
    img = Image.new("RGB", (64, 64), color=(24, 96, 172))
    exif = img.getexif()
    # 0x010F Make, 0x0110 Model, 0x8825 GPSInfo pointer / ImageDescription
    exif[0x010F] = "CitizenPhoneCorp"
    exif[0x0110] = "PixelTest9"
    exif[0x010E] = "LAT=12.9716 LON=77.5946"
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes())
    return buf.getvalue()


class MediaAndAiTest(unittest.TestCase):
    def test_media_validation_exif_stripping_and_local_ollama_fallback(self) -> None:
        raw_jpg = _make_jpeg_with_exif_gps()
        self.assertIn(b"CitizenPhoneCorp", raw_jpg)

        validated = validate_and_sanitize_media(
            content=raw_jpg,
            expected_media_kind="image",
            claimed_mime="image/jpeg",
            filename="citizen_photo.jpg",
        )
        self.assertTrue(validated.exif_stripped)
        self.assertEqual(validated.media_kind, "image")
        self.assertNotIn(b"CitizenPhoneCorp", validated.content)
        with Image.open(io.BytesIO(validated.content)) as clean_img:
            self.assertEqual(len(clean_img.getexif()), 0)
            self.assertEqual(clean_img.size, (64, 64))

        with self.assertRaises(MediaValidationError):
            validate_and_sanitize_media(
                content=b"MZ\x90\x00spoofed-executable",
                expected_media_kind="image",
                claimed_mime="image/jpeg",
                filename="evil.jpg",
            )

        with self.assertRaises(MediaValidationError):
            validate_and_sanitize_media(
                content=b"<script>alert(1)</script>",
                expected_media_kind="video",
                claimed_mime="video/mp4",
                filename="evil.mp4",
            )

        # Optional local Ollama mock works & offline fallback preserves classification
        llm_settings = Settings(
            app_env="test",
            local_llm_enabled=True,
            local_llm_model="gemma3:4b",
        )

        def _ollama_handler(req: httpx.Request) -> httpx.Response:
            if req.url.path == "/api/tags":
                return httpx.Response(200, json={"models": [{"name": "gemma3:4b"}]})
            self.assertEqual(req.url.path, "/api/chat")
            return httpx.Response(
                200,
                json={
                    "message": {
                        "content": json.dumps(
                            {
                                "summary_en": "Streetlight out near Indiranagar Metro",
                                "title": "Streetlight out near Indiranagar Metro",
                                "category_code": "street_lights",
                                "location_phrase": "Indiranagar Metro",
                            }
                        )
                    }
                },
            )

        with (
            httpx.Client(transport=httpx.MockTransport(_ollama_handler)) as mock_http,
            patch("app.ai.civic_ai._client", return_value=mock_http),
            patch("app.ai.civic_ai._PROBE", civic_ai._Probe()),
        ):
            enriched = classify_bilingual_complaint(
                "No light here at all very dark",
                settings=llm_settings,
            )
            self.assertEqual(enriched["category_code"], "street_lights")
            self.assertIn("ollama:gemma3:4b", enriched["model_attribution"])
            self.assertEqual(enriched["llm_location_hint"], "Indiranagar Metro")

        def _offline_handler(_req: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("Ollama daemon stopped")

        with (
            httpx.Client(transport=httpx.MockTransport(_offline_handler)) as offline_http,
            patch("app.ai.civic_ai._client", return_value=offline_http),
            patch("app.ai.civic_ai._PROBE", civic_ai._Probe()),
        ):
            fallback = classify_bilingual_complaint(
                "ಕುಡಿಯುವ ನೀರಿನ ಪೈಪ್ ಒಡೆದು ರಸ್ತೆಗೆ ನೀರು ಹರಿಯುತ್ತಿದೆ",
                settings=llm_settings,
            )
            self.assertEqual(fallback["category_code"], "water")
