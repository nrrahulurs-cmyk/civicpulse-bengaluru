"""The conversation as a citizen sees it: every command, button and path, in Kannada and English."""

from __future__ import annotations

import json
import string
import time
import unittest
from typing import Any
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from telegram_harness import TelegramHarness

from app.db.models import AuditEvent, Citizen, Grievance, WhatsAppMessage, WhatsAppSession
from app.factory import create_app
from app.messaging import helplines
from app.messaging.drafts import load_draft
from app.messaging.intents import (
    danger,
    describes_problem,
    detect_language,
    exact_intent,
    phrase_intent,
)
from app.messaging.texts import TEXTS
from app.telegram.branding import COMMANDS

PIN = {"latitude": 12.9279, "longitude": 77.6271}
LIGHT = "The street light near the bus stop is not working since Monday"


class ConversationTest(TelegramHarness):
    def say(self, text: str, **extra: Any) -> str:
        self.telegram.push(text=text, **extra)
        return self.answer()

    def tap(self, data: str) -> str:
        self.telegram.tap(data)
        return self.answer()

    def send(self, **message: Any) -> str:
        self.telegram.push(**message)
        return self.answer()

    def answer(self) -> str:
        self.before = len(self.telegram.sent)
        self.run_bot()
        return str(self.telegram.sent[-1].get("text", ""))

    def asks_for_location(self, answer: str) -> None:
        self.assertRegex(answer, r"Where exactly|need a map pin")
        self.assertTrue(self.keys()[0].startswith("📍"), answer)

    def new_replies(self) -> int:
        return len(self.telegram.sent) - self.before

    def keys(self) -> list[str]:
        rows = self.telegram.sent[-1].get("reply_markup", {}).get("keyboard", [])
        return [key["text"] for row in rows for key in row]

    def draft(self) -> dict[str, Any]:
        with self.sessions() as db:
            return load_draft(db.scalars(select(WhatsAppSession)).one(), self.settings)

    def count(self) -> int:
        with self.sessions() as db:
            return int(db.scalar(select(func.count()).select_from(Grievance)) or 0)

    def ready_to_submit(self, text: str = LIGHT) -> str:
        self.say(text)
        return self.send(location=PIN)

    def submit(self) -> str:
        self.tap(self.telegram.buttons()[0])
        return str(self.telegram.sent[-2]["text"])

    def test_first_contact_is_kannada_first_and_saves_nothing_before_consent(self) -> None:
        welcome = self.say("/start")
        self.assertLess(welcome.index("ನಮಸ್ಕಾರ"), welcome.index("Hello"))
        self.assertNotIn("haven't saved", welcome)
        self.assertIn("haven't saved", self.say("Garbage near my house at 12 Temple Road"))
        with self.sessions() as db:
            self.assertEqual(set(db.scalars(select(WhatsAppMessage.body_text).where(
                WhatsAppMessage.direction == "inbound"))), {""})
        # Safety information does not wait for consent.
        self.say("Help, a live wire has fallen on the road")
        self.assertIn("112", self.telegram.sent[-2]["text"])
        self.assertIn("1912", self.telegram.sent[-2]["text"])
        details = self.tap("privacy")
        self.assertIn("Aadhaar", details)
        self.assertEqual(self.telegram.buttons(), ["accept_kn", "accept_en"])
        self.assertIn("1533", (self.say("/services"), self.telegram.sent[-2]["text"])[1])
        self.assertIn("ಧನ್ಯವಾದ, Asha.", self.tap("accept_kn"))
        self.assertEqual(self.keys(), ["ಸಮಸ್ಯೆ ತಿಳಿಸಿ", "ನನ್ನ ದೂರುಗಳು", "ನಾಗರಿಕ ಸೇವೆಗಳು", "ಸಹಾಯ"])
        with self.sessions() as db:
            citizen = db.scalars(select(Citizen).where(Citizen.email.like("tg_%"))).one()
            self.assertEqual(citizen.preferred_lang, "kn")
            self.assertNotIn("Asha", citizen.name)

    def test_every_command_answers_in_both_languages(self) -> None:
        self.agree()
        expected = {
            "start": ("How can I help", "ಏನು ಸಹಾಯ ಬೇಕು"), "report": ("What is the problem", "ಏನು ಸಮಸ್ಯೆ"),
            "status": ("haven't reported", "ಇನ್ನೂ ದೂರು ನೀಡಿಲ್ಲ"), "myreports": ("haven't reported", "ಇನ್ನೂ ದೂರು ನೀಡಿಲ್ಲ"),
            "services": ("Numbers you can call", "ಕರೆ ಮಾಡಬಹುದಾದ"), "language": ("Which language", "ಯಾವ ಭಾಷೆಯಲ್ಲಿ"),
            "help": ("Here is what you can do", "ನೀವು ಹೀಗೆ ಮಾಡಬಹುದು"), "cancel": ("", ""),
            "privacy": ("How your information", "ನಿಮ್ಮ ಮಾಹಿತಿಯ ಬಳಕೆ"),
        }
        for language in COMMANDS:
            self.assertEqual({name for name, _ in COMMANDS[language]}, set(expected))
        for index, choice in enumerate(("lang_en", "lang_kn")):
            self.tap(choice)
            for command, words in expected.items():
                self.assertIn(words[index], self.say(f"/{command}"), command)
                self.assertEqual(self.new_replies(), 1)
                self.say("/cancel")
        self.assertIn("ಏನು ಸಹಾಯ ಬೇಕು", self.say("/start@CivicHelpBengaluruBot"))
        self.assertIn("ಅರ್ಥವಾಗಲಿಲ್ಲ", self.say("/unknown"))

    def test_location_keyboard_and_landmark_fallback_keep_confirmation(self) -> None:
        self.agree()
        prompt = self.say("There is a deep pothole in the road")
        self.asks_for_location(prompt)
        markup = self.telegram.sent[-1]["reply_markup"]
        self.assertTrue(markup["keyboard"][0][0]["request_location"])
        self.assertTrue(markup["is_persistent"])
        self.assertIn("landmark", prompt)
        self.assertNotIn("coordinates", prompt)
        self.say("Koramangala 4th Block bus stop")
        self.assertIn("Use this location", self.keys())
        preview = self.say("Use this location")
        self.assertIn("Koramangala", preview)
        self.assertIn("Admin triage", preview)
        self.assertEqual(self.count(), 0)

    def test_unmatched_gps_is_retained_when_citizen_adds_a_landmark(self) -> None:
        self.agree()
        self.say("There is a deep pothole in the road")
        pin = {"latitude": 12.5, "longitude": 77.5}
        self.assertIn("I received your pin", self.send(location=pin))
        self.say("Near Koramangala 4th Block bus stop")
        location = self.draft()["location"]
        self.assertEqual(location["latitude"], pin["latitude"])
        self.assertEqual(location["longitude"], pin["longitude"])
        self.assertIn("bus stop", location["address"])
        self.assertIsNone(location["ward_id"])
        self.assertIn("Admin triage", self.say("Use this location"))
        self.assertEqual(self.count(), 0)

    def test_kannada_report_from_plain_words_to_receipt(self) -> None:
        self.say("/start")
        self.tap("accept_kn")
        self.assertIn("ನಿಖರವಾಗಿ ಎಲ್ಲಿದೆ", self.say("ಬಸ್ ನಿಲ್ದಾಣದ ಮುಂದೆ ಬೀದಿ ದೀಪ ಉರಿಯುತ್ತಿಲ್ಲ"))
        self.assertEqual(self.keys()[1:], ["ಸ್ಥಳ ಕಳುಹಿಸಲು ಆಗುತ್ತಿಲ್ಲ", "ಹಿಂದೆ", "ರದ್ದುಮಾಡಿ"])
        preview = self.send(location=PIN)
        self.assertIn("ವಿಧ: ಬೀದಿ ದೀಪ", preview)
        self.assertNotRegex(preview, r"Ward|Medium|Street")
        self.assertEqual(self.count(), 0)
        self.assertIn("ದೂರು ದಾಖಲಾಗಿದೆ. ಧನ್ಯವಾದ, Asha.", (self.say("ಹೌದು"), self.telegram.sent[-2]["text"])[1])
        self.assertEqual(self.count(), 1)
        self.assertEqual(self.telegram.buttons(), ["updates_on", "updates_no"])
        self.assertIn("ತಿಳಿಸುತ್ತೇನೆ", self.tap("updates_on"))
        status = self.say("ನನ್ನ ದೂರು ಏನಾಯಿತು?")
        self.assertIn("ಸ್ಥಿತಿ: ಸಲ್ಲಿಸಲಾಗಿದೆ", status)
        self.assertIn("ವಾರ್ಡ್", status)
        self.assertNotIn("Ward", status, "The place is given in Kannada too.")

    def test_language_follows_the_citizen_until_they_choose_one(self) -> None:
        self.agree()
        self.assertIn("ನಿಖರವಾಗಿ ಎಲ್ಲಿದೆ", self.say("namma raste alli gundi ide"))
        self.assertEqual(self.draft()["predicted_category_code"], "roads")
        self.assertIn("Koramangala", self.say("Koramangala"))
        self.assertIn("ನಕ್ಷೆಯ ಪಿನ್", self.telegram.sent[-1]["text"], "A place name must not change the language.")
        self.assertIn("ಎಲ್ಲವೂ ಸರಿ ಇದೆಯೇ", self.send(location=PIN))
        self.assertIn("Koramangala", self.telegram.sent[-1]["text"])
        self.assertIn("Does this look right", self.say("There is also a lot of garbage on the road"))
        self.assertIn("ಕನ್ನಡದಲ್ಲಿ", self.say("please reply in kannada"))
        self.assertEqual(self.telegram.buttons(), ["continue"])
        self.assertIn("ಎಲ್ಲವೂ ಸರಿ ಇದೆಯೇ", self.say("The road is broken and it is very dangerous"))
        self.assertIn("Which language", self.say("/language"))
        self.assertIn("English", self.tap("lang_en"))

    def test_everything_can_be_edited_before_submitting(self) -> None:
        self.agree()
        self.ready_to_submit()
        stale = self.telegram.buttons()[0]
        self.assertIn("what should I change", self.say("no"))
        self.assertIn("currently says", self.tap("edit_details"))
        self.assertIn("Does this look right", self.tap("back"))
        self.tap("edit_details")
        preview = self.say("Garbage has not been collected near the temple for a week")
        self.assertIn("Garbage has not been collected", preview)
        self.assertNotIn("street light", preview)
        self.assertIn("type of problem", self.tap("edit_type"))
        self.assertEqual(len([b for b in self.telegram.buttons() if b.startswith("set_type:")]), 9)
        self.assertIn("Type: Public Health", self.tap("set_type:public_health"))
        self.assertIn("Type: Public Health", self.say("It also smells bad"), "A chosen type must stay.")
        self.tap("edit_location")
        self.assertIn("Does this look right", self.say("Back"))
        self.tap("edit_location")
        self.assertIn("single Bengaluru ward", self.send(location={"latitude": 28.61, "longitude": 77.2}))
        self.send(location=PIN)
        self.tap(stale)
        self.assertEqual(self.count(), 0, "An old preview must not submit.")
        self.assertIn("registered", self.submit())
        with self.sessions() as db:
            self.assertEqual(db.scalars(select(Grievance)).one().category_code, "public_health")

    def test_questions_do_not_lose_an_unfinished_report(self) -> None:
        self.agree()
        self.say(LIGHT)
        for question in ("/privacy", "/services", "/help", "/status", "/myreports", "thank you", "What is the BESCOM number?"):
            self.say(question)
            self.assertEqual(self.new_replies(), 1, question)
            self.assertEqual(self.telegram.buttons()[-1], "continue", question)
        self.assertIn("unfinished report", self.say("/start"))
        self.assertIn("unfinished report", self.say("/report"))
        self.assertEqual(self.telegram.buttons(), ["continue", "restart", "cancel"])
        self.asks_for_location(self.tap("continue"))
        self.say("/report")
        self.assertIn("What is the problem", self.tap("restart"))
        self.assertEqual(self.draft()["texts"], [])
        self.say(LIGHT)
        self.assertIn("Nothing was submitted", self.say("Cancel"))
        self.assertEqual(self.draft(), {})
        self.assertIn("nothing to cancel", self.say("/cancel"))
        self.assertIn("How can I help", self.say("hello"))

    def test_back_walks_through_the_report(self) -> None:
        self.agree()
        self.ready_to_submit()
        self.asks_for_location(self.say("back"))
        self.assertIn("Does this look right", self.say("back"))
        self.tap("restart")
        self.assertIn("How can I help", self.say("back"))
        self.say(LIGHT)
        self.assertIn("currently says", self.say("Back"))
        self.asks_for_location(self.say("Back"))

    def test_unclear_messages_are_checked_and_never_filed_by_mistake(self) -> None:
        self.agree()
        self.assertIn("didn't follow", self.say("blue"))
        self.assertIn("Is this a problem", self.say("People keep parking on our lane every night"))
        self.assertIn("All right", self.say("no"))
        self.assertEqual(self.draft(), {})
        self.say("People keep parking on our lane every night")
        self.asks_for_location(self.say("yes"))
        self.assertIn("People keep parking", self.send(location=PIN))
        self.submit()
        with self.sessions() as db:
            linked = set(db.scalars(select(WhatsAppMessage.body_text).where(
                WhatsAppMessage.grievance_id.is_not(None), WhatsAppMessage.direction == "inbound")))
        self.assertIn("People keep parking on our lane every night", linked)

    def test_photo_without_words_and_albums_are_asked_about_once(self) -> None:
        self.agree()
        photo = [{"file_id": "big", "width": 90, "height": 90}]
        self.assertIn("What is the problem there", self.send(photo=photo))
        self.asks_for_location(self.say("Broken footpath slab"))
        self.assertIn("Only the location pin", self.send(photo=photo))
        self.say("/cancel")
        for _ in range(3):
            self.telegram.push(photo=photo, caption="Garbage pile on the footpath", media_group_id="album-1")
        self.answer()
        self.assertEqual(self.new_replies(), 1)
        self.assertIn("can't read that kind", self.send(sticker={"file_id": "s"}))
        self.assertEqual(self.telegram.buttons(), ["continue"])

    def test_emergencies_get_the_right_numbers_first(self) -> None:
        self.agree()
        self.assertIn("call 112 now", self.say("Someone is badly injured on the road"))
        self.assertEqual((self.new_replies(), self.draft()), (1, {}))
        self.asks_for_location(self.say("A live wire has fallen near the park"))
        self.assertIn("BESCOM on 1912", self.telegram.sent[-2]["text"])
        self.say("The live wire is near the gate")
        self.assertEqual(self.new_replies(), 1, "The warning is given once for each report.")
        self.say("cancel")
        answer = self.say("an electric wire has fallen on the road and is sparking")
        self.assertIn("Where exactly", answer, "A sentence ending in 'road' is not a place name.")

    def test_staff_can_be_asked_and_their_answer_can_be_replied_to(self) -> None:
        self.agree()
        self.assertIn("1533", self.say("I want to talk to a person"))
        self.ready_to_submit()
        self.submit()
        with self.sessions() as db:
            grievance = db.scalars(select(Grievance)).one()
        self.assertIn(grievance.tracking_code, self.tap("human"))
        self.assertIn("text or a clear voice note", self.send(photo=[{"file_id": "big", "width": 9, "height": 9}]))
        self.assertIn("Nothing changed", self.say("cancel"))
        self.tap(f"human:{grievance.grievance_id}")
        self.assertIn("passed this to the staff", self.say("Is there any update on this?"))
        base = f"/grievances/officer/grievances/{grievance.grievance_id}/conversation"
        self.telegram.updates.clear()
        app = create_app(self.settings)
        app.state.telegram_http_client = self.http  # The server's own worker talks to the fake Telegram.
        with TestClient(app) as client:
            self.sign_in_officer(client)

            def waiting() -> bool:
                rows = client.get("/grievances/officer/my-grievances").raise_for_status().json()["grievances"]
                return bool(rows[0]["help_requested"])

            self.assertTrue(waiting())
            self.assertIn("Is there any update on this?", json.dumps(client.get(base).json()))
            client.post(f"{base}/replies", json={
                "request_id": str(uuid4()), "text": "The crew comes on Friday.",
            }).raise_for_status()
            self.assertFalse(waiting())
            deadline = time.monotonic() + 15
            while "The crew comes on Friday." not in json.dumps(self.telegram.sent[-1], ensure_ascii=False):
                self.assertLess(time.monotonic(), deadline, "The staff answer was never sent.")
                time.sleep(0.05)
        self.assertIn("Message from the staff", self.telegram.sent[-1]["text"])
        self.assertIn("The crew comes on Friday.", self.telegram.sent[-1]["text"])
        self.assertEqual(self.telegram.buttons(), [f"human:{grievance.grievance_id}"])
        self.say("Friday is fine for us", reply_to_message={"message_id": self.telegram.next_id - 0})
        self.assertIn("passed this to the staff", self.telegram.sent[-1]["text"])
        with self.sessions() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(AuditEvent).where(
                AuditEvent.event_type == "GRIEVANCE_HELP_REQUESTED")), 2)
            self.assertEqual(self.count(), 1)

    def test_several_complaints_are_listed_and_paged_for_their_owner_only(self) -> None:
        self.agree()
        self.ready_to_submit()
        self.submit()
        with self.sessions() as db:
            first = db.scalars(select(Grievance)).one()
            for number in range(9):
                db.add(Grievance(
                    tracking_code=f"CP-BLR-2026-9000{number}", citizen_id=first.citizen_id, org_id=first.org_id,
                    category_code="roads", title="Old", description="Old", location_text="Old", status="Resolved",
                ))
            db.commit()
        self.assertIn("10 in all, 1 open", self.say("/myreports"))
        listed = self.telegram.buttons()
        self.assertEqual((len(listed), listed[0], listed[-1]), (9, f"track_grv:{first.grievance_id}", "my_reports:8"))
        self.tap("my_reports:8")
        self.assertEqual(len(self.telegram.buttons()), 2)
        self.assertIn("Which complaint", self.say("/status"))
        self.assertIn(first.tracking_code, self.say(f"/status {first.tracking_code}"))
        self.assertIn("1 open complaint", self.say("/start"))
        for wrong in ("track_grv:999", "track_grv:x", "proof_grv:999", "start_reopen:999", "human:999"):
            self.assertIn("can't find that number", self.tap(wrong), wrong)

    def test_old_buttons_still_work(self) -> None:
        self.agree()
        for old, words in (("menu_report", "What is the problem"), ("cancel_flow", "Nothing was submitted"),
                           ("open_menu", "How can I help"), ("menu_track", "haven't reported"),
                           ("menu_reopen", "haven't reported"), ("menu_agencies", "Numbers you can call"),
                           ("submit_grievance:old", "didn't follow"), ("unknown", "didn't follow")):
            self.assertIn(words, self.tap(old), old)

    def test_a_strange_name_is_cleaned(self) -> None:
        self.agree()
        self.telegram.push(text="/start")
        self.telegram.updates[-1]["message"]["from"]["first_name"] = "‮{0} Ravi https://x.test\n" + "a" * 80
        answer = self.answer()
        self.assertNotRegex(answer, r"[{}:/‮]")
        self.assertIn("Ravi", answer)


class WordsTest(unittest.TestCase):
    def test_both_languages_say_everything_with_the_same_values(self) -> None:
        def values(text: str) -> set[str]:
            return {name for _, name, _, _ in string.Formatter().parse(text) if name}

        for key, (kannada, english) in TEXTS.items():
            self.assertEqual(values(kannada), values(english), key)
            self.assertRegex(kannada, r"[ಀ-೿]" if key != "update" else r".", key)

    def test_citizens_words_are_understood(self) -> None:
        for text, language in (
            ("ನಮ್ಮ ರಸ್ತೆ ಹಾಳಾಗಿದೆ", "kn"), ("namma beedi deepa uriyuttilla", "kn"), ("kasa tumba ide", "kn"),
            ("There is a pothole on my road", "en"), ("Koramangala", None), ("12.97, 77.59", None), ("Jayanagar 4th Block", None),
        ):
            self.assertEqual(detect_language(text), language, text)
        for text, intent in (
            ("Cancel", "cancel"), ("ರದ್ದುಮಾಡಿ", "cancel"), ("ಹಿಂದೆ", "back"), ("Start again", "restart"), ("ನಮಸ್ಕಾರ!", "home"),
            ("Thank you.", "thanks"), ("ಸಹಾಯ", "help"), ("My complaints", "my_reports"), ("ಗೌಪ್ಯತೆ", "privacy"), ("haudu", "yes"),
        ):
            self.assertEqual(exact_intent(text), intent, text)
        for text, wanted in (
            ("What happened to my complaint?", "status"), ("ನನ್ನ ದೂರು ಏನಾಯಿತು?", "status"), ("track my complaint", "status"),
            ("Can I speak to an officer?", "human"), ("ಅಧಿಕಾರಿಯ ಜೊತೆ ಮಾತನಾಡಬೇಕು", "human"), ("BWSSB phone number", "services"),
            ("ಸಹಾಯವಾಣಿ ಸಂಖ್ಯೆ ಕೊಡಿ", "services"), ("speak in Kannada please", "lang_kn"),
            ("The road has been dug up", None), ("Street light status is bad", None),
        ):
            self.assertEqual(phrase_intent(text), wanted, text)
        for text in ("Big pothole here", "ಕಸ ತೆಗೆದಿಲ್ಲ", "neeru barthilla", "water leaking", "ಚರಂಡಿ ತುಂಬಿದೆ"):
            self.assertTrue(describes_problem(text), text)
        for text in ("How are you", "ನೀವು ಹೇಗಿದ್ದೀರಿ", "Nice weather today"):
            self.assertFalse(describes_problem(text), text)
        for text, kind in (
            ("A live wire has fallen", "power"), ("There is a fire in the building", "hazard"), ("ಕಸಕ್ಕೆ ಬೆಂಕಿ ಹಚ್ಚಿದ್ದಾರೆ", "hazard"),
            ("A child is hurt", "person"), ("Call an ambulance", "person"), ("Pothole is causing accidents", None),
            ("Fire hydrant is broken", None), ("The police station road is dark", None),
        ):
            self.assertEqual(danger(text), kind, text)

    def test_only_sourced_numbers_are_given_out(self) -> None:
        for line in (*helplines.EMERGENCY, *helplines.CIVIC.values()):
            self.assertTrue(line.source.startswith("https://"), line.number)
        self.assertIsNone(helplines.for_agency("BTP"))
        given = {line.number for line in (*helplines.EMERGENCY, *helplines.CIVIC.values())}
        for key, pair in TEXTS.items():
            for number in ("1533", "1916", "1912", "1073", "1902", "108", "112"):
                if any(number in text.split("12.9716")[0] for text in pair):
                    self.assertIn(number, given, key)


if __name__ == "__main__":
    unittest.main()
