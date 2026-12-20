"""Exercise TG-05 through the durable Telegram inbox and grievance service."""

import io
import json
import shutil
import subprocess
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import func, select
from telegram_harness import USER, TelegramHarness, photo_bytes

from app.ai.civic_ai import ImageReading, read_image
from app.db.models import AiEvaluation, Attachment, Grievance, WhatsAppMessage
from app.factory import create_app
from app.media.scanner import _EICAR
from app.messaging.texts import say
from app.messaging.transcriber import TranscriptResult, _transcript_result, transcribe_media_file

PIN = {"latitude": 12.9279, "longitude": 77.6271}


def test_whisper_repetition_does_not_become_complaint_text() -> None:
    repeated = "There is a pothole. " + "Please fix " * 9
    assert _transcript_result((repeated.strip(), "en", "whisper.cpp:turbo"), 4) is None
    accurate = "There is a pothole. Please fix it."
    assert _transcript_result((accurate, "en", "whisper.cpp:turbo"), 4) is not None
    kannada = "ರಸ್ತೆಯಲ್ಲಿ ಗುಂಡಿ ಇದೆ. ಬೇಗ ಸರಿಪಡಿಸಿ."
    assert _transcript_result((kannada, "kn", "whisper.cpp:large-v3"), 4) is not None


class MultimodalTest(TelegramHarness):
    def test_kannada_transcriber_can_fall_back_to_whisper(self) -> None:
        settings = self.settings.model_copy(update={
            "whisper_enabled": True, "kannada_asr_model_dir": self.settings.upload_dir,
            "kannada_asr_engine": "shruti",
        })
        media = Path(__file__)
        with (
            patch("app.messaging.transcriber._convert_to_wav_16k", return_value=media),
            patch("app.messaging.transcriber._decode_kannada", side_effect=[
                ("ರಸ್ತೆಯಲ್ಲಿ pothole", "kn", "shruti-kn-onnx"), OSError,
            ]) as kannada,
            patch("app.messaging.transcriber._decode_whisper", return_value=("Large pothole", "en", "whisper")) as whisper,
        ):
            specialized = transcribe_media_file(media, settings=settings, language_hint="kn")
            assert specialized is not None
            self.assertEqual(specialized.engine, "shruti-kn-onnx")
            kannada.assert_called_once_with(media, self.settings.upload_dir, "shruti")
            whisper.assert_not_called()
            fallback = transcribe_media_file(media, settings=settings, language_hint="kn")
            assert fallback is not None
            self.assertEqual(fallback.engine, "whisper")
            english = transcribe_media_file(media, settings=settings, language_hint="en")
            assert english is not None
            self.assertEqual(english.text, "Large pothole")
            self.assertEqual(whisper.call_count, 2)

    def test_photo_cannot_infer_an_unverifiable_hazard(self) -> None:
        path = self.settings.upload_dir / "road.jpg"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(photo_bytes())
        for flag, category in ((True, "roads"), (False, "roads"), ("true", "roads"), (True, "invented")):
            has_defect = flag is True and category == "roads"
            with self.subTest(flag=flag, category=category), patch("app.ai.civic_ai._chat", return_value=({
                "is_civic_problem": flag, "category_code": category, "description_en": "Road surface",
                "hazards": ["deep_pothole", "live_wire", "fallen_tree"],
            }, 0.1)):
                reading = read_image(path, self.settings)
                assert reading is not None
                self.assertIs(reading.is_civic_problem, has_defect)
                self.assertEqual(reading.category, "roads" if has_defect else "")
                self.assertEqual(reading.hazards, ("fallen_tree",) if has_defect else ())

    def confirm(self, user: int = USER) -> None:
        self.telegram.tap(next(key for key in self.telegram.buttons() if key.startswith("submit_grievance:")), user=user)
        self.run_bot()

    def test_album_gps_voice_and_document_appear_after_confirmation(self) -> None:
        self.agree()
        self.telegram.push(location=PIN)
        self.run_bot()
        second = io.BytesIO()
        Image.new("RGB", (400, 300), "navy").save(second, format="JPEG")
        self.telegram.files["photo_2"] = ("photos/second.jpg", second.getvalue())
        self.telegram.files["document"] = ("documents/note.txt", b"Contact person: visitor@example.com")
        self.telegram.push(photo=[{"file_id": "photo_1", "width": 50, "height": 50}], media_group_id="album")
        self.telegram.push(photo=[{"file_id": "photo_2", "width": 400, "height": 300}], media_group_id="album")
        before = len(self.telegram.sent)
        with patch("app.ai.civic_ai.read_evidence_image", return_value=ImageReading(
            True, "roads", "Possible pothole", "ಗುಂಡಿ", ("deep_pothole",), "local-test", 0,
        )):
            self.run_bot()
        self.assertEqual(len(self.telegram.sent), before + 1)
        self.telegram.push(document={"file_id": "document", "file_name": "note.txt", "mime_type": "text/plain"})
        self.run_bot()
        self.telegram.push(voice={"file_id": "voice", "mime_type": "audio/wav"})
        with patch("app.messaging.conversation.transcribe_media_file", return_value=TranscriptResult(
            "ರಸ್ತೆಯಲ್ಲಿ ದೊಡ್ಡ ಗುಂಡಿ ಇದೆ, visitor@example.com", "kn", "local-test", 1,
        )):
            self.run_bot()
        self.assertIn("ಚಿತ್ರದ ಎಐ ಅಂದಾಜು: ಗುಂಡಿ", self.telegram.sent[-1]["text"])
        self.assertIn(say("review_voice_transcript", "kn"), self.telegram.sent[-1]["text"])
        with self.sessions() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(Grievance)), 0)
            self.assertEqual(db.scalar(select(func.count()).select_from(Attachment)), 0)
            self.assertFalse(any("visitor@example.com" in message.body_text for message in db.scalars(
                select(WhatsAppMessage).where(WhatsAppMessage.direction == "inbound")
            )))
        self.confirm()
        with self.sessions() as db:
            case = db.scalars(select(Grievance)).one()
            files = list(db.scalars(select(Attachment).where(Attachment.grievance_id == case.grievance_id)))
            self.assertEqual(case.latitude, PIN["latitude"])
            self.assertEqual(sorted(file.media_kind for file in files), ["audio", "document", "image", "image"])
            photo = next(file for file in files if file.media_kind == "image")
            photo_url = f"/uploads/{photo.storage_path}?thumbnail=true"
            voice = next(file for file in files if file.media_kind == "audio")
            self.assertIn("[email hidden]", voice.transcript_text or "")
            document = next(file for file in files if file.media_kind == "document")
            self.assertIn("[email hidden]", (self.settings.upload_dir / document.storage_path).read_text())
            evaluation = db.scalars(select(AiEvaluation)).one()
            self.assertTrue(evaluation.advisory_only)
            self.assertEqual(json.loads(evaluation.explanation_terms_json)["image_category"], "roads")
        with TestClient(create_app(self.settings.model_copy(update={"telegram_bot_token": ""}))) as client:
            self.assertIn(client.get(photo_url).status_code, (401, 403))
            self.sign_in_officer(client)
            response = client.get(photo_url)
            self.assertEqual(response.status_code, 200)
            with Image.open(io.BytesIO(response.content)) as thumb:
                self.assertLessEqual(max(thumb.size), 320)

    def test_video_is_validated_and_kept_as_evidence(self) -> None:
        ffmpeg = shutil.which("ffmpeg")
        if ffmpeg is None:
            self.skipTest("Local ffmpeg is unavailable.")
        clip = Path(self.temp_dir.name) / "clip.mp4"
        subprocess.run(  # noqa: S603 - fixed test fixture and local executable
            [ffmpeg, "-v", "error", "-f", "lavfi", "-i", "color=blue:s=64x64:r=10",
             "-t", "0.3", "-c:v", "mpeg4", str(clip)], check=True, timeout=10,
        )
        self.agree()
        self.telegram.files["clip"] = ("videos/clip.mp4", clip.read_bytes())
        self.telegram.push(video={"file_id": "clip", "mime_type": "video/mp4"}, caption="Large pothole on the road")
        self.telegram.push(location=PIN)
        self.run_bot()
        with self.sessions() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(Attachment)), 0)
        self.confirm()
        with self.sessions() as db:
            self.assertEqual(db.scalars(select(Attachment)).one().media_kind, "video")

    def test_nearby_semantic_match_keeps_both_submitted_grievances(self) -> None:
        self.agree()
        other = USER + 1
        self.telegram.push(text="/start", user=other)
        self.run_bot()
        self.telegram.tap("accept_en", user=other)
        self.run_bot()
        vector = [1.0] + [0.0] * 383
        with patch("app.ai.civic_ai.embed", return_value=vector):
            for citizen, description in (
                (USER, "There is a pothole near the bus stop"),
                (other, "The road has a large pothole beside the bus shelter"),
            ):
                self.telegram.push(text=description, user=citizen)
                self.telegram.push(location=PIN, user=citizen)
                self.run_bot()
                self.confirm(citizen)
        with self.sessions() as db:
            reports = list(db.scalars(select(Grievance).order_by(Grievance.grievance_id)))
            self.assertEqual(len(reports), 2)
            self.assertEqual(reports[1].duplicate_of_grievance_id, reports[0].grievance_id)
            self.assertNotEqual(reports[1].citizen_id, reports[0].citizen_id)
            self.assertTrue(all(row.status == "Submitted" for row in reports))

    def test_precise_gps_and_bilingual_issue_group_when_ai_is_unavailable(self) -> None:
        self.agree()
        other = USER + 1
        self.telegram.push(text="/start", user=other)
        self.run_bot()
        self.telegram.tap("accept_en", user=other)
        self.run_bot()
        for citizen, description, pin in (
            (USER, "There is a deep pothole near the bus stop", PIN),
            (other, "ರಸ್ತೆಯಲ್ಲಿ ದೊಡ್ಡ ಗುಂಡಿ ಇದೆ", PIN),
            (USER, "A different pothole is blocking a driveway", PIN | {"latitude": 12.9289}),
        ):
            self.telegram.push(text=description, user=citizen)
            self.telegram.push(location=pin, user=citizen)
            self.run_bot()
            self.confirm(citizen)
        with self.sessions() as db:
            reports = list(db.scalars(select(Grievance).order_by(Grievance.grievance_id)))
            self.assertEqual(len(reports), 3)
            self.assertEqual(reports[1].duplicate_of_grievance_id, reports[0].grievance_id)
            self.assertIsNone(reports[2].duplicate_of_grievance_id)

    def test_malware_signature_is_refused_before_staging(self) -> None:
        self.agree()
        self.telegram.files["infected"] = ("documents/file.txt", _EICAR)
        self.telegram.push(document={"file_id": "infected", "file_name": "file.txt", "mime_type": "text/plain"})
        self.run_bot()
        self.assertFalse((self.settings.upload_dir / "whatsapp_cloud").is_dir())

    def test_oversized_photo_is_never_downloaded_and_text_fallback_still_works(self) -> None:
        self.agree()
        self.telegram.files["oversized"] = ("photos/large.jpg", photo_bytes())
        self.telegram.push(photo=[{"file_id": "oversized", "width": 50, "height": 50, "file_size": 25_000_000}])
        self.run_bot()
        self.assertNotIn("getFile", self.telegram.calls)
        self.telegram.push(text="Pothole has formed near the bus stop")
        self.telegram.push(location=PIN)
        self.run_bot()
        self.confirm()
        with self.sessions() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(Grievance)), 1)
            self.assertEqual(db.scalar(select(func.count()).select_from(Attachment)), 0)
