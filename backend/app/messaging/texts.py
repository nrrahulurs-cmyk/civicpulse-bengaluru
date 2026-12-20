"""Everything the bot says, Kannada first. Keep one idea in each message, and no markup."""

from __future__ import annotations

TEXTS: dict[str, tuple[str, str]] = {
    # Main keyboard. A tap sends the label back as text, so labels must stay unique.
    "key_report": ("ಸಮಸ್ಯೆ ತಿಳಿಸಿ", "Report a problem"),
    "key_my": ("ನನ್ನ ದೂರುಗಳು", "My complaints"),
    "key_services": ("ನಾಗರಿಕ ಸೇವೆಗಳು", "Civic services"),
    "key_help": ("ಸಹಾಯ", "Help"),
    "key_location": ("📍 ನಾನು ಅಲ್ಲೇ ಇದ್ದೇನೆ, ಸ್ಥಳ ಕಳುಹಿಸಿ", "📍 I'm there now, send my location"),
    "key_back": ("ಹಿಂದೆ", "Back"),
    "key_cancel": ("ರದ್ದುಮಾಡಿ", "Cancel"),
    "type_here": ("ಸಮಸ್ಯೆಯನ್ನು ಇಲ್ಲಿ ಬರೆಯಿರಿ", "Describe the problem here"),
    # Buttons under a message
    "b_submit": ("ಹೌದು, ದೂರು ಸಲ್ಲಿಸಿ", "Yes, submit"),
    "b_edit_details": ("ವಿವರ ಬದಲಿಸಿ", "Edit details"),
    "b_edit_location": ("ಸ್ಥಳ ಬದಲಿಸಿ", "Edit location"),
    "b_edit_type": ("ವಿಧ ಬದಲಿಸಿ", "Edit type"),
    "b_continue": ("ದೂರನ್ನು ಮುಂದುವರಿಸಿ", "Continue my report"),
    "b_restart": ("ಹೊಸದಾಗಿ ಆರಂಭಿಸಿ", "Start again"),
    "b_human": ("ಸಿಬ್ಬಂದಿಗೆ ಬರೆಯಿರಿ", "Message the staff"),
    "b_privacy": ("ಗೌಪ್ಯತೆ", "Privacy"),
    "b_language": ("ಭಾಷೆ / Language", "Language / ಭಾಷೆ"),
    "b_status": ("ಸ್ಥಿತಿ ನೋಡಿ", "View status"),
    "b_photo": ("ಪರಿಹಾರದ ಚಿತ್ರ", "See the repair photo"),
    "b_reopen": ("ಸರಿಯಾಗಿಲ್ಲ, ಮತ್ತೆ ತೆರೆಯಿರಿ", "Not fixed, reopen"),
    "b_updates_on": ("ಹೌದು, ತಿಳಿಸಿ", "Yes, tell me"),
    "b_updates_no": ("ಬೇಡ", "No, thanks"),
    "b_updates_off": ("ಸೂಚನೆ ನಿಲ್ಲಿಸಿ", "Stop updates"),
    "b_report_this": ("ಹೌದು, ದೂರು ನೀಡಿ", "Yes, report it"),
    "b_not_report": ("ಇಲ್ಲ", "No"),
    "b_reply": ("ಉತ್ತರಿಸಿ", "Reply"),
    "b_older": ("ಹಳೆಯ ದೂರುಗಳು", "Older complaints"),
    "b_add_evidence": ("ಚಿತ್ರ ಅಥವಾ ಧ್ವನಿ ಸೇರಿಸಿ", "Add photo or voice note"),
    "b_hosted_ai_options": ("ಎಐ ಆಯ್ಕೆಗಳು", "AI options"),
    "b_hosted_ai_yes": ("ಈ ದೂರಿಗೆ ಅನುಮತಿಸಿ", "Allow for this report"),
    "b_hosted_ai_no": ("ಸ್ಥಳೀಯ ಎಐ ಬಳಸಿ", "Use local AI"),
    "hosted_ai_offer": (
        "ಈ ದೂರಿಗೆ Cloudflare ಎಐ ಬಳಸಲು ಅನುಮತಿಸುವಿರಾ? ದೂರು ಪಠ್ಯ ಮತ್ತು ಮುಂದೆ ಕಳುಹಿಸುವ ಚಿತ್ರಗಳು "
        "Cloudflare ಗೆ ಹೋಗಬಹುದು. ಗುರುತಿನ ಮಾಹಿತಿ ಮತ್ತು ಚಿತ್ರಗಳ ಮೆಟಾಡೇಟಾ ತೆಗೆದುಹಾಕಲು ಪ್ರಯತ್ನಿಸುತ್ತೇವೆ. "
        "ಧ್ವನಿ, ಧ್ವನಿಯ ಲಿಪ್ಯಂತರ, GPS ಪಿನ್ ಮತ್ತು ದಾಖಲೆಗಳು Cloudflare ಗೆ ಹೋಗುವುದಿಲ್ಲ.",
        "Allow Cloudflare AI for this report? Written complaint text and new photos may be sent to "
        "Cloudflare. We remove image metadata and try to remove identifying details. Voice, voice "
        "transcripts, GPS pins and documents stay on CivicHelp. You can change this choice with /ai.",
    ),
    "hosted_ai_start_report": ("ಮೊದಲು ಹೊಸ ದೂರು ಆರಂಭಿಸಿ.", "Start or resume a report to choose AI options."),
    "hosted_ai_allowed": (
        "ಈ ದೂರಿಗೆ Cloudflare ಎಐ ಅನುಮತಿಸಲಾಗಿದೆ. ಆಯ್ಕೆ ಬದಲಿಸಲು /ai ಬಳಸಿ.",
        "Cloudflare AI is allowed for this report. Use /ai to change your choice.",
    ),
    "hosted_ai_local": ("ಈ ದೂರಿಗೆ ಸ್ಥಳೀಯ ಸಂಸ್ಕರಣೆ ಬಳಸಲಾಗುತ್ತದೆ.", "This report will use local processing."),
    "hosted_ai_expired": ("ಈ ಆಯ್ಕೆಯ ಅವಧಿ ಮುಗಿದಿದೆ. /ai ಬಳಸಿ.", "This choice has expired. Open /ai again."),
    # Recommendations shown in the summary. Staff can change both.
    "priority_line": ("ಆದ್ಯತೆ (ಸಲಹೆ): {priority}. {reason}", "Priority (suggested): {priority}. {reason}"),
    "ai_image_observation": (
        "ಚಿತ್ರದ ಎಐ ಅಂದಾಜು: {observation}",
        "AI observation from the image: {observation}",
    ),
    "ai_hazard_review": (
        "ಸಂಭವನೀಯ ಅಪಾಯ ({hazard}) ಬಗ್ಗೆ ಸಿಬ್ಬಂದಿ ಪರಿಶೀಲಿಸುತ್ತಾರೆ.",
        "Staff will check the possible hazard ({hazard}) in the evidence or description.",
    ),
    "type_check": (
        "ವಿಧದ ಬಗ್ಗೆ ನನಗೆ ಖಚಿತವಿಲ್ಲ. ಸಿಬ್ಬಂದಿ ಅದನ್ನು ಪರಿಶೀಲಿಸುತ್ತಾರೆ.",
        "I'm not sure of the type, so the staff will check it.",
    ),
    "already_filed": (
        "ಈ ದೂರು ಈಗಾಗಲೇ ದಾಖಲಾಗಿದೆ. ಹೊಸದಾಗಿ ಏನನ್ನೂ ಸಲ್ಲಿಸಿಲ್ಲ.\n\nದೂರು ಸಂಖ್ಯೆ: {code}\nಸ್ಥಿತಿ: {status}",
        "This complaint is already registered. Nothing new was filed.\n\nComplaint number: {code}\nStatus: {status}",
    ),
    "ask_evidence": (
        "{code} ಗೆ ಚಿತ್ರ, ವೀಡಿಯೊ ಅಥವಾ ಧ್ವನಿ ಸಂದೇಶ ಕಳುಹಿಸಿ. ಮುಗಿದಾಗ \"ಮುಗಿದಿದೆ\" ಒತ್ತಿ.",
        "Send photos, videos or voice notes for {code}. Tap Done when you have finished.",
    ),
    "b_done": ("ಮುಗಿದಿದೆ", "Done"),
    "evidence_added": ("{code} ಗೆ ಸೇರಿಸಿದ್ದೇನೆ. ಇನ್ನಷ್ಟು ಕಳುಹಿಸಬಹುದು.", "Added to {code}. You can send more."),
    "evidence_same": ("ಈ ಫೈಲ್ {code} ನಲ್ಲಿ ಈಗಾಗಲೇ ಇದೆ.", "{code} already has this file."),
    "evidence_media_only": (
        "ಇಲ್ಲಿ ಚಿತ್ರ, ವೀಡಿಯೊ ಅಥವಾ ಧ್ವನಿ ಸಂದೇಶ ಮಾತ್ರ ಸೇರಿಸಬಹುದು. ಮುಗಿದಿದ್ದರೆ \"ಮುಗಿದಿದೆ\" ಒತ್ತಿ.",
        "Only photos, videos or voice notes can be added here. Tap Done if you have finished.",
    ),
    "evidence_done": ("ಸರಿ. {code} ನ ಸಿಬ್ಬಂದಿ ಇವುಗಳನ್ನು ನೋಡುತ್ತಾರೆ.", "Okay. The staff handling {code} will see them."),
    # Start and privacy
    "agreed": (
        "ಧನ್ಯವಾದ{name}. ಏನು ಸಮಸ್ಯೆ ಇದೆ?\n\n"
        "ನಿಮ್ಮದೇ ಮಾತಿನಲ್ಲಿ ಬರೆಯಿರಿ, ಅಥವಾ ಚಿತ್ರ ಇಲ್ಲವೇ ಧ್ವನಿ ಸಂದೇಶ ಕಳುಹಿಸಿ.",
        "Thank you{name}. What problem have you seen?\n\n"
        "Write it in your own words, or send a photo or voice note.",
    ),
    "home": (
        "ನಮಸ್ಕಾರ{name}. ಏನು ಸಹಾಯ ಬೇಕು?{open}\n\nಸಮಸ್ಯೆ ಇದ್ದರೆ ನೇರವಾಗಿ ಬರೆಯಿರಿ, ಅಥವಾ ಕೆಳಗಿನಿಂದ ಆಯ್ಕೆಮಾಡಿ.",
        "Hello{name}. How can I help?{open}\n\nIf something needs fixing, just describe it, or choose below.",
    ),
    "home_open": ("\nನಿಮ್ಮ {count} ದೂರುಗಳು ಬಾಕಿ ಇವೆ.", "\nYou have {count} open complaints."),
    "home_open_one": ("\nನಿಮ್ಮ 1 ದೂರು ಬಾಕಿ ಇದೆ.", "\nYou have 1 open complaint."),
    "privacy": (
        "ನಿಮ್ಮ ಮಾಹಿತಿಯ ಬಳಕೆ\n\n"
        "ಉಳಿಸುವುದು: ನಿಮ್ಮ ಟೆಲಿಗ್ರಾಮ್ ಐಡಿ (ಗೂಢಲಿಪಿಯಲ್ಲಿ), ಈ ಸಂಭಾಷಣೆ, ಮತ್ತು ದೂರಿನ ವಿವರ, ಸ್ಥಳ, ಚಿತ್ರ ಹಾಗೂ ಧ್ವನಿ.\n"
        "ಕಾರಣ: ದೂರನ್ನು ಸರಿಯಾದ ಕಚೇರಿಗೆ ಕಳುಹಿಸಲು ಮತ್ತು ನಿಮಗೆ ಉತ್ತರಿಸಲು.\n"
        "ನೋಡುವವರು: ಆ ದೂರನ್ನು ನಿರ್ವಹಿಸುವ ಅಧಿಕೃತ ಸಿಬ್ಬಂದಿ.\n"
        "ನಿಮ್ಮ ಹೆಸರನ್ನು ಮಾತನಾಡಿಸಲು ಮಾತ್ರ ಬಳಸುತ್ತೇವೆ. ಫೋನ್ ಸಂಖ್ಯೆ ಕೇಳುವುದಿಲ್ಲ.\n"
        "ಸಲ್ಲಿಸದ ಕರಡನ್ನು ಸುಮಾರು ಒಂದು ದಿನದ ನಂತರ ಅಳಿಸುತ್ತೇವೆ.\n\n"
        "ಟೆಲಿಗ್ರಾಮ್ ಕೂಡ ಈ ಸಂದೇಶಗಳನ್ನು ಇಟ್ಟುಕೊಳ್ಳುತ್ತದೆ. ಆಧಾರ್, ಬ್ಯಾಂಕ್ ಅಥವಾ ಪಾಸ್‌ವರ್ಡ್ ವಿವರ ಕಳುಹಿಸಬೇಡಿ.\n"
        "CivicHelp ಸ್ವತಂತ್ರ ವಿದ್ಯಾರ್ಥಿ ಯೋಜನೆ, ಸರ್ಕಾರಿ ಸೇವೆಯಲ್ಲ.",
        "How your information is used\n\n"
        "Saved: your Telegram ID (encrypted), this conversation, and the complaint's details, location, "
        "photos and voice notes.\n"
        "Why: to send the complaint to the right office and to answer you.\n"
        "Who sees it: the authorized staff who handle that complaint.\n"
        "Your name is used only to greet you. I never ask for a phone number.\n"
        "A report you don't submit is cleared after about a day.\n\n"
        "Telegram also keeps these messages. Don't send Aadhaar, bank or password details.\n"
        "CivicHelp is an independent student project, not a government service.",
    ),
    # Reporting
    "ask_problem": (
        "ಏನು ಸಮಸ್ಯೆ, ಮತ್ತು ಎಲ್ಲಿ?\n\nಉದಾ: \"ಜಯನಗರ 4ನೇ ಬ್ಲಾಕ್ ಬಸ್ ನಿಲ್ದಾಣದ ಬಳಿ ಬೀದಿ ದೀಪ ಉರಿಯುತ್ತಿಲ್ಲ.\" "
        "ಚಿತ್ರ ಅಥವಾ ಧ್ವನಿ ಸಂದೇಶವನ್ನೂ ಕಳುಹಿಸಬಹುದು.",
        "What is the problem, and where?\n\nFor example: \"The street light near Jayanagar 4th Block bus stop "
        "is not working.\" You can also send a photo or voice note.",
    ),
    "ask_details": (
        "{got} ಸಿಕ್ಕಿತು. ಅಲ್ಲಿ ಏನು ಸಮಸ್ಯೆ ಇದೆ? ಒಂದು ಸಾಲು ಸಾಕು.",
        "Got the {got}. What is the problem there? One line is enough.",
    ),
    "voice_unclear": (
        "ಧ್ವನಿ ಸಂದೇಶ ಉಳಿಸಿದ್ದೇನೆ, ಆದರೆ ಮಾತು ಸ್ಪಷ್ಟವಾಗಿ ಅರ್ಥವಾಗಲಿಲ್ಲ. ಸಮಸ್ಯೆಯನ್ನು ಒಂದು ಸಾಲಿನಲ್ಲಿ ಬರೆಯುತ್ತೀರಾ?",
        "I saved your voice note but couldn't make out the words. Could you write the problem in one line?",
    ),
    "review_voice_transcript": (
        "ಧ್ವನಿ ಸಂದೇಶದಿಂದ ಬರೆದ ವಿವರಗಳನ್ನು ನೋಡಿ. ತಪ್ಪಿದ್ದರೆ ಸಲ್ಲಿಸುವ ಮೊದಲು ವಿವರಗಳನ್ನು ತಿದ್ದಿ.",
        "Check the details transcribed from your recording. Use Edit details to correct them before submitting.",
    ),
    "location_placeholder": ("ಬಡಾವಣೆ ಅಥವಾ ಗುರುತಿನ ಸ್ಥಳ", "Locality or nearby landmark"),
    "ask_location": (
        "ಸಮಸ್ಯೆ ನಿಖರವಾಗಿ ಎಲ್ಲಿದೆ?\n\n"
        "• ಅಲ್ಲೇ ಇದ್ದರೆ ಕೆಳಗಿನ 📍 ಬಟನ್ ಒತ್ತಿ. ಕೇಳಿದರೆ Telegram‌ಗೆ ಸ್ಥಳ ಅನುಮತಿ ಕೊಡಿ.\n"
        "• ಬೇರೆ ಜಾಗದ ಸಮಸ್ಯೆಗೆ ಫೋನ್‌ನಲ್ಲಿ 📎 → Location ಬಳಸಿ, ಆ ಜಾಗದ ಪಿನ್ ಕಳುಹಿಸಿ.\n"
        "• ಪಿನ್ ಕಳುಹಿಸಲಾಗದಿದ್ದರೆ ಬೆಂಗಳೂರು ಬಡಾವಣೆ ಮತ್ತು ಹತ್ತಿರದ ಗುರುತಿನ ಸ್ಥಳ ಬರೆಯಿರಿ.",
        "Where exactly is the problem?\n\n"
        "• If you're there, tap the 📍 button below and allow Telegram to use your location if asked.\n"
        "• If you're elsewhere, use 📎 → Location on your phone and send a pin for the issue.\n"
        "• On desktop, or if location is off, type the Bengaluru locality and nearest landmark.",
    ),
    "location_unknown": ("ಸ್ಥಳ ಕಳುಹಿಸಲು ಆಗುತ್ತಿಲ್ಲ", "I can't share a location"),
    "location_pin_pending": ("ನಕ್ಷೆಯ ಪಿನ್ ಉಳಿಸಲಾಗಿದೆ, ವಾರ್ಡ್ ಪರಿಶೀಲನೆ ಬಾಕಿ", "GPS pin saved, ward review pending"),
    "location_not_provided": ("ನಿಖರ ಸ್ಥಳವನ್ನು ನೀಡಿಲ್ಲ", "Exact location not provided"),
    "b_location_review": ("ಈ ಸ್ಥಳವನ್ನು ಬಳಸಿ", "Use this location"),
    "triage_office": ("ಕಚೇರಿ ನಿರ್ಧರಿಸಲು ಆಡಳಿತ ಪರಿಶೀಲನೆ ಬಾಕಿ", "Admin triage, office pending review"),
    "ask_pin_for_place": (
        "{place}, ಸರಿ. ಸರಿಯಾದ ಕಚೇರಿಗೆ ಕಳುಹಿಸಲು ನಕ್ಷೆಯ ಪಿನ್ ಕೂಡ ಬೇಕು.\n\n"
        "ನೀವು ಅಲ್ಲೇ ಇದ್ದರೆ 📍 ಬಟನ್ ಒತ್ತಿ. ಪಿನ್ ಕಳುಹಿಸಲು ಆಗದಿದ್ದರೆ ಪರಿಶೀಲನೆಗಾಗಿ ‘ಈ ಸ್ಥಳವನ್ನು ಬಳಸಿ’ ಒತ್ತಿ.",
        "{place}, noted. I need a map pin to match the right ward automatically.\n\n"
        "If you are there, tap 📍 below. If you are elsewhere, use 📎 → Location to send the issue pin. If sharing is unavailable, choose Use this location for staff review.",
    ),
    "pin_not_matched": (
        "ನಿಮ್ಮ ಪಿನ್ ಸಿಕ್ಕಿದೆ. ಆದರೆ ಅದನ್ನು ಬೆಂಗಳೂರಿನ ಒಂದು ವಾರ್ಡ್‌ಗೆ ಖಚಿತವಾಗಿ ಹೊಂದಿಸಲಾಗಲಿಲ್ಲ. "
        "ಪಿನ್ ಸರಿಯಾಗಿದ್ದರೆ ಹತ್ತಿರದ ಗುರುತಿನ ಸ್ಥಳದ ಹೆಸರನ್ನು ಬರೆದು, ಪರಿಶೀಲನೆಗಾಗಿ ‘ಈ ಸ್ಥಳವನ್ನು ಬಳಸಿ’ ಒತ್ತಿ. "
        "ಪಿನ್ ತಪ್ಪಾಗಿದ್ದರೆ ಸರಿಯಾದ ಪಿನ್ ಕಳುಹಿಸಿ.",
        "I received your pin, but I couldn't match it to a single Bengaluru ward. "
        "If the pin is correct, type a nearby landmark and choose Use this location for staff review. "
        "If the pin is wrong, send a corrected pin.",
    ),
    "pin_conflicts_with_place": (
        "ಈ ಪಿನ್ ಮತ್ತು ನೀವು ಬರೆದ ಸ್ಥಳ ಬೇರೆ ಬೇರೆ ವಾರ್ಡ್‌ಗಳಲ್ಲಿವೆ. ಸರಿಯಾದ ಪಿನ್ ಕಳುಹಿಸಿ, ಅಥವಾ ಪರಿಶೀಲನೆಗಾಗಿ ಈ ಸ್ಥಳವನ್ನೇ ಬಳಸಿ.",
        "The pin and the written location point to different wards. Send a corrected pin or choose Use this location to ask staff to review both.",
    ),
    "added": ("ಸೇರಿಸಿದ್ದೇನೆ. ಈಗ ಸ್ಥಳದ ಪಿನ್ ಮಾತ್ರ ಬಾಕಿ.", "Added. Only the location pin is left now."),
    "confirm": (
        "ಎಲ್ಲವೂ ಸರಿ ಇದೆಯೇ?\n\n{summary}\n\n{hint}ನೀವು ಒಪ್ಪಿದ ನಂತರವೇ ದೂರು ಸಲ್ಲಿಸುತ್ತೇನೆ.",
        "Does this look right?\n\n{summary}\n\n{hint}I'll submit it only after you say yes.",
    ),
    "photo_hint": (
        "ಚಿತ್ರವಿದ್ದರೆ ಈಗ ಕಳುಹಿಸಬಹುದು. ", "If you have a photo, you can send it now. ",
    ),
    "ask_new_details": (
        "ಸಮಸ್ಯೆಯನ್ನು ಹೇಗೆ ಬರೆಯಬೇಕು? ಹೊಸ ವಿವರ ಕಳುಹಿಸಿ. ಈಗಿರುವುದು:\n\n{details}",
        "How should it read? Send the new description. It currently says:\n\n{details}",
    ),
    "what_change": ("ಸರಿ, ಏನು ಬದಲಿಸಬೇಕು?", "Okay, what should I change?"),
    "ask_type": ("ಇದು ಯಾವ ರೀತಿಯ ಸಮಸ್ಯೆ?", "What type of problem is it?"),
    "unfinished": (
        "ನಿಮ್ಮ ಒಂದು ದೂರು ಅರ್ಧದಲ್ಲಿದೆ:\n\"{title}\"\n\nಅದನ್ನೇ ಮುಂದುವರಿಸೋಣವೇ?",
        "You have an unfinished report:\n\"{title}\"\n\nShall we continue with it?",
    ),
    "cancelled": ("ಸರಿ, ಕೈಬಿಟ್ಟಿದ್ದೇನೆ. ಯಾವ ದೂರನ್ನೂ ಸಲ್ಲಿಸಿಲ್ಲ.", "Okay, I've dropped it. Nothing was submitted."),
    "cancelled_step": ("ಸರಿ. ನಿಮ್ಮ ದೂರಿನಲ್ಲಿ ಏನೂ ಬದಲಾಗಿಲ್ಲ.", "Okay. Nothing changed on your complaint."),
    "nothing_to_cancel": ("ರದ್ದುಮಾಡಲು ಈಗ ಏನೂ ಇಲ್ಲ.", "There is nothing to cancel right now."),
    "file_problem": (
        "ಆ ಫೈಲ್ ಬಳಸಲು ಆಗಲಿಲ್ಲ. ಚಿತ್ರ, ಧ್ವನಿ ಸಂದೇಶ, MP4 ವೀಡಿಯೊ ಅಥವಾ PDF ಅನ್ನು ಮತ್ತೆ ಕಳುಹಿಸಿ (16 MB ಒಳಗೆ).",
        "I couldn't use that file. Please send a photo, voice note, MP4 video or PDF again (under 16 MB).",
    ),
    "unreadable": (
        "ಇದನ್ನು ಓದಲು ನನಗೆ ಆಗುವುದಿಲ್ಲ. ಪಠ್ಯ, ಚಿತ್ರ, ಧ್ವನಿ, ವೀಡಿಯೊ, ದಾಖಲೆ ಅಥವಾ ಸ್ಥಳ ಕಳುಹಿಸಿ.",
        "I can't read that kind of message. Please send text, a photo, voice note, video, document or location.",
    ),
    "save_failed": (
        "ಒಂದು ಲಗತ್ತನ್ನು ಉಳಿಸಲಾಗಲಿಲ್ಲ. ನಿಮ್ಮ ದೂರು ಇನ್ನೂ ಇಲ್ಲೇ ಇದೆ. ಮತ್ತೆ ಸಲ್ಲಿಸಲು ಪ್ರಯತ್ನಿಸಿ.",
        "One attachment couldn't be saved. Your report is still here. Please try submitting again.",
    ),
    "submitted": (
        "ದೂರು ದಾಖಲಾಗಿದೆ. ಧನ್ಯವಾದ{name}.\n\nದೂರು ಸಂಖ್ಯೆ: {code}\nಸಮಸ್ಯೆ: {title}\nಕಚೇರಿ: {agency}\n\n"
        "ಯಾವಾಗ ಬೇಕಾದರೂ ಇಲ್ಲಿ \"ನನ್ನ ದೂರು ಏನಾಯಿತು?\" ಎಂದು ಕೇಳಿ.",
        "Your complaint is registered. Thank you{name}.\n\nComplaint number: {code}\nProblem: {title}\n"
        "Office: {agency}\n\nAsk me \"What happened to my complaint?\" any time.",
    ),
    "offer_updates": ("ಸ್ಥಿತಿ ಬದಲಾದಾಗ ಇಲ್ಲಿ ತಿಳಿಸಲೇ?", "Shall I message you here when the status changes?"),
    "already_reported": (
        "ಇದನ್ನು ನೀವು ಈಗಾಗಲೇ ತಿಳಿಸಿದ್ದೀರಿ, ಮತ್ತು ಆ ದೂರು ಇನ್ನೂ ಬಾಕಿ ಇದೆ. "
        "ಹೊಸ ಚಿತ್ರಗಳಿದ್ದರೆ ಅದಕ್ಕೇ ಸೇರಿಸಿದ್ದೇನೆ.\n\nದೂರು ಸಂಖ್ಯೆ: {code}\nಸ್ಥಿತಿ: {status}",
        "You have already reported this, and that complaint is still open. "
        "Any new photos were added to it.\n\nComplaint number: {code}\nStatus: {status}",
    ),
    "maybe_report": (
        "ಇದನ್ನು ದೂರಾಗಿ ದಾಖಲಿಸಬೇಕೇ?\n\n\"{text}\"", "Is this a problem you'd like to report?\n\n\"{text}\"",
    ),
    "fallback": (
        "ಕ್ಷಮಿಸಿ, ಅದು ಅರ್ಥವಾಗಲಿಲ್ಲ. ರಸ್ತೆ, ಕಸ, ನೀರು, ಚರಂಡಿ, ಬೀದಿ ದೀಪದಂತಹ ಸಮಸ್ಯೆಯನ್ನು ವಿವರಿಸಿ, "
        "ಅಥವಾ ಕೆಳಗಿನಿಂದ ಆಯ್ಕೆಮಾಡಿ.",
        "Sorry, I didn't follow that. Describe a problem such as a road, garbage, water, drainage or street light, "
        "or choose below.",
    ),
    "thanks": ("ಸಂತೋಷ. ಮತ್ತೇನಾದರೂ ಇದ್ದರೆ ಬರೆಯಿರಿ.", "Happy to help. Write to me any time."),
    "okay": ("ಸರಿ.", "All right."),
    # Complaints
    "no_complaints": (
        "ನೀವು ಇಲ್ಲಿಂದ ಇನ್ನೂ ದೂರು ನೀಡಿಲ್ಲ. ಸಮಸ್ಯೆ ಇದ್ದರೆ ಈಗಲೇ ಬರೆಯಿರಿ.",
        "You haven't reported anything here yet. If something needs fixing, just describe it.",
    ),
    "choose_status": ("ಯಾವ ದೂರಿನ ಸ್ಥಿತಿ ನೋಡಬೇಕು?", "Which complaint would you like to check?"),
    "my_reports": ("ನಿಮ್ಮ ದೂರುಗಳು: ಒಟ್ಟು {count}, ಬಾಕಿ {open}.", "Your complaints: {count} in all, {open} open."),
    "not_found": (
        "ಆ ಸಂಖ್ಯೆಯ ದೂರು ನಿಮ್ಮ ಪಟ್ಟಿಯಲ್ಲಿ ಇಲ್ಲ. ಸಂಖ್ಯೆಯನ್ನು ಪರಿಶೀಲಿಸಿ, ಅಥವಾ ನಿಮ್ಮ ದೂರುಗಳನ್ನು ನೋಡಿ.",
        "I can't find that number among your complaints. Check it, or look at your complaints.",
    ),
    "tracking": (
        "{title}\n\nದೂರು ಸಂಖ್ಯೆ: {code}\nಸ್ಥಿತಿ: {status}\nಸ್ಥಳ: {place}\nಕಚೇರಿ: {agency}\nಕೊನೆಯ ಬದಲಾವಣೆ: {updated}",
        "{title}\n\nComplaint number: {code}\nStatus: {status}\nLocation: {place}\nOffice: {agency}\n"
        "Last change: {updated}",
    ),
    "repair_note": ("\n\nಕೆಲಸದ ವಿವರ: {note}", "\n\nWork done: {note}"),
    "no_photo": ("ಈ ದೂರಿಗೆ ಅನುಮೋದಿತ ಪರಿಹಾರದ ಚಿತ್ರ ಇನ್ನೂ ಇಲ್ಲ.", "There is no approved repair photo for this complaint yet."),
    "ask_reopen_reason": (
        "ಕ್ಷಮಿಸಿ, ಸಮಸ್ಯೆ ಇನ್ನೂ ಇದೆಯೇ? ಏನು ಸರಿಯಾಗಿಲ್ಲ ಎಂದು ಬರೆಯಿರಿ. {code} ಅನ್ನು ಮತ್ತೆ ತೆರೆಯುತ್ತೇನೆ.",
        "Sorry it isn't fixed. Tell me what is still wrong, and I'll reopen {code}.",
    ),
    "reopened": (
        "{code} ಅನ್ನು ಮತ್ತೆ ತೆರೆದಿದ್ದೇನೆ. ನಿಮ್ಮ ಕಾರಣ ಸಿಬ್ಬಂದಿಗೆ ಕಾಣಿಸುತ್ತದೆ.",
        "{code} is open again. The staff can see your reason.",
    ),
    "updates_on": (
        "ಸರಿ. ಸ್ಥಿತಿ ಬದಲಾದಾಗ ಇಲ್ಲಿ ತಿಳಿಸುತ್ತೇನೆ. ನಿಲ್ಲಿಸಲು STOP ಎಂದು ಬರೆಯಿರಿ.",
        "Done. I'll message you here when the status changes. Write STOP to end updates.",
    ),
    "updates_off": (
        "ಸರಿ, ಸೂಚನೆ ಕಳುಹಿಸುವುದಿಲ್ಲ. ಸ್ಥಿತಿಯನ್ನು ಯಾವಾಗ ಬೇಕಾದರೂ ಕೇಳಬಹುದು.",
        "Okay, no updates. You can ask for the status any time.",
    ),
    "update": ("{title}\n{code}\n\nಹೊಸ ಸ್ಥಿತಿ: {status}", "{title}\n{code}\n\nNew status: {status}"),
    "update_note": ("\nಟಿಪ್ಪಣಿ: {note}", "\nNote: {note}"),
    "reopen_hint": (
        "\n\nಸರಿಯಾಗಿಲ್ಲದಿದ್ದರೆ 7 ದಿನಗಳ ಒಳಗೆ ಮತ್ತೆ ತೆರೆಯಬಹುದು.", "\n\nIf it isn't fixed, you can reopen it within 7 days.",
    ),
    # People
    "help": (
        "ನೀವು ಹೀಗೆ ಮಾಡಬಹುದು:\n\n"
        "• ಸಮಸ್ಯೆಯನ್ನು ನೇರವಾಗಿ ಬರೆಯಿರಿ, ಅಥವಾ ಚಿತ್ರ, ಧ್ವನಿ ಕಳುಹಿಸಿ\n"
        "• \"ನನ್ನ ದೂರು ಏನಾಯಿತು?\" ಎಂದು ಕೇಳಿ\n"
        "• ತಪ್ಪಾದರೆ \"ಹಿಂದೆ\" ಅಥವಾ \"ರದ್ದುಮಾಡಿ\" ಎಂದು ಬರೆಯಿರಿ\n\n"
        "ಅಪಾಯವಿದ್ದರೆ ತಕ್ಷಣ 112 ಗೆ ಕರೆ ಮಾಡಿ.",
        "Here is what you can do:\n\n"
        "• Describe a problem in your own words, or send a photo or voice note\n"
        "• Ask \"What happened to my complaint?\"\n"
        "• Write \"back\" or \"cancel\" if something goes wrong\n\n"
        "If anyone is in danger, call 112 straight away.",
    ),
    "human_choose": ("ಯಾವ ದೂರಿನ ಬಗ್ಗೆ ಸಿಬ್ಬಂದಿಗೆ ಬರೆಯಬೇಕು?", "Which complaint is this about?"),
    "human_write": (
        "{code} ನಿರ್ವಹಿಸುವ ಸಿಬ್ಬಂದಿಗೆ ಏನು ಹೇಳಬೇಕು? ನಿಮ್ಮ ಮುಂದಿನ ಸಂದೇಶವನ್ನು ಅವರಿಗೆ ತಲುಪಿಸುತ್ತೇನೆ.",
        "What would you like to tell the staff handling {code}? I'll pass on your next message.",
    ),
    "human_sent": (
        "{code} ಸಿಬ್ಬಂದಿಗೆ ತಲುಪಿಸಿದ್ದೇನೆ. ಅವರ ಉತ್ತರ ಇಲ್ಲೇ ಬರುತ್ತದೆ. ಉತ್ತರಿಸುವ ಸಮಯ ನಿಗದಿಯಾಗಿಲ್ಲ, "
        "ತುರ್ತಾಗಿದ್ದರೆ {number} ಗೆ ಕರೆ ಮಾಡಿ.",
        "I've passed this to the staff handling {code}. Their answer will come here. There is no fixed reply time, "
        "so call {number} if it's urgent.",
    ),
    "human_text_only": (
        "ಸಿಬ್ಬಂದಿಗೆ ಪಠ್ಯ ಅಥವಾ ಸ್ಪಷ್ಟ ಧ್ವನಿ ಸಂದೇಶವನ್ನು ಮಾತ್ರ ತಲುಪಿಸಬಲ್ಲೆ. ದಯವಿಟ್ಟು ಬರೆಯಿರಿ.",
        "I can pass on text or a clear voice note only. Please write your message.",
    ),
    "human_none": (
        "ಸಿಬ್ಬಂದಿ ನಿಮ್ಮ ದೂರಿನ ಮೂಲಕ ಇಲ್ಲಿ ಉತ್ತರಿಸುತ್ತಾರೆ, ಆದರೆ ನೀವು ಇನ್ನೂ ದೂರು ನೀಡಿಲ್ಲ. "
        "ಈಗಲೇ ಒಬ್ಬರೊಂದಿಗೆ ಮಾತನಾಡಲು ಕರೆ ಮಾಡಿ:\n\n{numbers}",
        "Staff answer here on a complaint, and you haven't filed one yet. To speak to someone now, call:\n\n{numbers}",
    ),
    "staff_message": ("{code} ಬಗ್ಗೆ ಸಿಬ್ಬಂದಿಯ ಸಂದೇಶ:", "Message from the staff about {code}:"),
    "services": (
        "ಕರೆ ಮಾಡಬಹುದಾದ ಸಂಖ್ಯೆಗಳು\n\n{civic}\n\nತುರ್ತು ಸಂದರ್ಭದಲ್ಲಿ\n{emergency}\n\n"
        "ಅಧಿಕೃತ ಪುಟಗಳಲ್ಲಿ ಪರಿಶೀಲಿಸಿದ್ದು: {checked}. ಅಥವಾ ಸಮಸ್ಯೆಯನ್ನು ಇಲ್ಲೇ ಬರೆಯಿರಿ, ಸರಿಯಾದ ಕಚೇರಿಯನ್ನು ನಾನೇ ಹುಡುಕುತ್ತೇನೆ.",
        "Numbers you can call\n\n{civic}\n\nIn an emergency\n{emergency}\n\n"
        "Checked against official sources on {checked}. Or describe the problem here, and I'll find the right office.",
    ),
    "emergency": (
        "ಯಾರಿಗಾದರೂ ಅಪಾಯವಿದ್ದರೆ ಈಗಲೇ 112 ಗೆ ಕರೆ ಮಾಡಿ. ಆಂಬ್ಯುಲೆನ್ಸ್‌ಗೆ 108.{extra}\n\n"
        "ನಾನು ತುರ್ತು ಸೇವೆಯನ್ನು ಕಳುಹಿಸಲಾರೆ, ಮತ್ತು ದೂರನ್ನು ತಕ್ಷಣ ಯಾರೂ ನೋಡದಿರಬಹುದು.",
        "If anyone is in danger, call 112 now. For an ambulance, call 108.{extra}\n\n"
        "I can't send emergency help, and a complaint may not be seen right away.",
    ),
    "emergency_power": (
        " ವಿದ್ಯುತ್ ತಂತಿಯಿಂದ ದೂರವಿರಿ, ಮತ್ತು BESCOM 1912 ಗೂ ತಿಳಿಸಿ.", " Stay well away from the wire, and tell BESCOM on 1912 too.",
    ),
    # Language
    "language_set": ("ಸರಿ, ಇನ್ನು ಕನ್ನಡದಲ್ಲಿ ಮಾತನಾಡೋಣ.", "Sure, I'll use English from now on."),
    # TG-08 Lifecycle: escalation, appeals, satisfaction, work orders, SLA delays & preferences
    "b_escalate": ("ಮೇಲಧಿಕಾರಿಗೆ ಕಳುಹಿಸಿ", "Request escalation"),
    "b_appeal": ("ಮೇಲ್ಮನವಿ ಸಲ್ಲಿಸಿ", "Submit appeal"),
    "b_rate": ("ರೇಟಿಂಗ್ ನೀಡಿ (1-5)", "Rate resolution (1-5)"),
    "b_prefs": ("ಸೂಚನೆ ಸೆಟ್ಟಿಂಗ್‌ಗಳು", "Notification settings"),
    "b_skip_comment": ("ಟಿಪ್ಪಣಿ ಬಿಟ್ಟುಬಿಡಿ", "Skip comment"),
    "tracking_sla": ("\nಗುರಿ ಅವಧಿ (SLA): {due}", "\nTarget SLA: {due}"),
    "tracking_work_order": ("\nಕ್ಷೇತ್ರ ಕಾರ್ಯಾದೇಶ: {title} ({status})", "\nField work order: {title} ({status})"),
    "tracking_appeal": ("\nಮೇಲ್ಮನವಿ: {appeal_type} ({status})", "\nAppeal: {appeal_type} ({status})"),
    "tracking_rating": ("\nನಿಮ್ಮ ರೇಟಿಂಗ್: {rating}/5", "\nYour rating: {rating}/5"),
    "tracking_unrated": ("\nರೇಟಿಂಗ್: ಇನ್ನೂ ನೀಡಿಲ್ಲ", "\nRating: Not rated yet"),
    "escalate_choose": ("ಯಾವ ದೂರನ್ನು ಮೇಲಧಿಕಾರಿಗೆ ಕಳುಹಿಸಬೇಕು?", "Which complaint would you like to escalate?"),
    "escalate_none": (
        "ಮೇಲಧಿಕಾರಿಗೆ ಕಳುಹಿಸಲು ತೆರೆದಿರುವ ದೂರು ಯಾವುದೂ ಇಲ್ಲ.",
        "You have no open complaint that can be escalated right now.",
    ),
    "ask_escalation_reason": (
        "{code} ದೂರನ್ನು ಮೇಲಧಿಕಾರಿಗೆ ಕಳುಹಿಸಲು ಕಾರಣ ಬರೆಯಿರಿ (ಕನಿಷ್ಠ 10 ಅಕ್ಷರಗಳು).",
        "Please write why you are requesting escalation for {code} (at least 10 characters).",
    ),
    "escalated": (
        "{code} ಮೇಲಧಿಕಾರಿಗಳ ಪರಿಶೀಲನೆಗೆ ಕಳುಹಿಸಲಾಗಿದೆ (ಹಂತ {level}).",
        "{code} has been escalated for supervisory review (level {level}).",
    ),
    "appeal_choose": ("ಯಾವ ದೂರಿಗೆ ಮೇಲ್ಮನವಿ ಸಲ್ಲಿಸಬೇಕು?", "Which complaint would you like to appeal?"),
    "appeal_none": (
        "ಮೇಲ್ಮನವಿ ಸಲ್ಲಿಸಲು ಅರ್ಹವಾದ ದೂರು ಯಾವುದೂ ಇಲ್ಲ.",
        "You have no complaint eligible for an appeal right now.",
    ),
    "ask_appeal_reason": (
        "{code} ದೂರಿನ ಮೇಲ್ಮನವಿಗೆ ಕಾರಣ ಬರೆಯಿರಿ (ಕನಿಷ್ಠ 10 ಅಕ್ಷರಗಳು).",
        "Please write the reason for your appeal on {code} (at least 10 characters).",
    ),
    "appeal_submitted": (
        "{code} ಗಾಗಿ ನಿಮ್ಮ ಮೇಲ್ಮನವಿ (#{appeal_id}) ದಾಖಲಾಗಿದೆ. ನಿರ್ಧಾರವಾದಾಗ ಇಲ್ಲಿ ತಿಳಿಸುತ್ತೇನೆ.",
        "Your appeal (#{appeal_id}) for {code} has been recorded. I'll notify you when it is reviewed.",
    ),
    "rate_choose": ("ಯಾವ ಪರಿಹರಿಸಿದ ದೂರಿಗೆ ರೇಟಿಂಗ್ ನೀಡಬೇಕು?", "Which resolved complaint would you like to rate?"),
    "rate_none": (
        "ರೇಟಿಂಗ್ ನೀಡಲು ಪರಿಹರಿಸಿದ ದೂರು ಯಾವುದೂ ಇಲ್ಲ.",
        "You have no resolved complaint waiting for a rating.",
    ),
    "ask_rating": (
        "{code} ಪರಿಹಾರದ ಬಗ್ಗೆ ನಿಮ್ಮ ತೃಪ್ತಿಯನ್ನು 1 ರಿಂದ 5 ರವರೆಗೆ ಆಯ್ಕೆಮಾಡಿ (ಉತ್ತರಿಸದಿದ್ದರೆ ತೃಪ್ತ ಎಂದು ಪರಿಗಣಿಸುವುದಿಲ್ಲ):",
        "How satisfied are you with the resolution of {code}? Choose 1 to 5 (we never mark you satisfied if you don't reply):",
    ),
    "ask_rating_comment": (
        "{code} ಗಾಗಿ {rating}/5 ರೇಟಿಂಗ್ ದಾಖಲಾಗಿದೆ. ಹೆಚ್ಚುವರಿ ಅಭಿಪ್ರಾಯ ಇದ್ದರೆ ಬರೆಯಿರಿ, ಅಥವಾ ಬಿಟ್ಟುಬಿಡಿ.",
        "Recorded your {rating}/5 rating for {code}. Send a short comment if you'd like, or tap Skip.",
    ),
    "rating_saved": (
        "ಧನ್ಯವಾದಗಳು. {code} ಗಾಗಿ ನಿಮ್ಮ {rating}/5 ರೇಟಿಂಗ್ ದಾಖಲಾಗಿದೆ.",
        "Thank you. Your {rating}/5 rating for {code} has been saved.",
    ),
    "rate_hint": (
        "\n\nಪರಿಹಾರದ ಬಗ್ಗೆ ಕೆಳಗಿನ ಬಟನ್‌ನಿಂದ 1–5 ರೇಟಿಂಗ್ ನೀಡಿ.",
        "\n\nRate this resolution below (1–5) — we never assume satisfaction without your reply.",
    ),
    "prefs_title": (
        "ಸೂಚನೆ ಸೆಟ್ಟಿಂಗ್‌ಗಳು\nಸ್ವಯಂಚಾಲಿತ ಸೂಚನೆಗಳು: {master}\n\nಬದಲಿಸಲು ಕೆಳಗಿನ ಬಟನ್ ಒತ್ತಿರಿ:",
        "Notification preferences\nAutomatic updates: {master}\n\nTap any item below to toggle it:",
    ),
    "pref_on": ("ಚಾಲನೆಯಲ್ಲಿದೆ", "ON"),
    "pref_off": ("ನಿಲ್ಲಿಸಲಾಗಿದೆ", "OFF"),
    "pref_status_updates": ("ಸ್ಥಿತಿ ಬದಲಾವಣೆ", "Status updates"),
    "pref_assignment_updates": ("ಅಧಿಕಾರಿ ನಿಯೋಜನೆ", "Assignment updates"),
    "pref_delay_alerts": ("ವಿಳಂಬ / SLA ಎಚ್ಚರಿಕೆ", "Delay & SLA alerts"),
    "pref_resolution_updates": ("ಪರಿಹಾರ ಮತ್ತು ಚಿತ್ರ", "Resolution & photos"),
    "pref_appeal_updates": ("ಮೇಲ್ಮನವಿ ನಿರ್ಧಾರ", "Appeal outcomes"),
    "assigned_update": (
        "{title}\n{code}\n\nನಿಮ್ಮ ದೂರನ್ನು {agency} ({place}) ಕಚೇರಿಗೆ ನಿಯೋಜಿಸಲಾಗಿದೆ.",
        "{title}\n{code}\n\nYour complaint has been assigned to {agency} ({place}).",
    ),
    "work_order_update": (
        "{title}\n{code}\n\nಕ್ಷೇತ್ರ ಕಾರ್ಯಾದೇಶ ನವೀಕರಣ: {wo_title} — {wo_status}",
        "{title}\n{code}\n\nField work order update: {wo_title} — {wo_status}",
    ),
    "sla_delay_l1": (
        "{title}\n{code}\n\nನಿಮ್ಮ ದೂರು ನಿಗದಿತ ಸೇವಾ ಅವಧಿಗಿಂತ ({due}) ವಿಳಂಬವಾಗಿದೆ. ಮೇಲ್ವಿಚಾರಕರ ಗಮನಕ್ಕೆ ತರಲಾಗಿದೆ.",
        "{title}\n{code}\n\nYour complaint is delayed past its expected target ({due}). Supervisory review has been alerted.",
    ),
    "sla_delay_l2": (
        "{title}\n{code}\n\nದೀರ್ಘ ವಿಳಂಬದ ಕಾರಣ ({due}) ನಿಮ್ಮ ದೂರನ್ನು ಸ್ವಯಂಚಾಲಿತವಾಗಿ ಮೇಲಧಿಕಾರಿಗಳಿಗೆ (ಹಂತ 2) ಕಳುಹಿಸಲಾಗಿದೆ.",
        "{title}\n{code}\n\nDue to a significant delay past {due}, your complaint has been automatically escalated (level 2).",
    ),
    "appeal_outcome": (
        "{title}\n{code}\n\nಮೇಲ್ಮನವಿ #{appeal_id} ({appeal_type}) ನಿರ್ಧಾರ: {decision}",
        "{title}\n{code}\n\nAppeal #{appeal_id} ({appeal_type}) outcome: {decision}",
    ),
    "privacy_pii_warning": (
        "\n\nಗೌಪ್ಯತೆ ಸೂಚನೆ: ನಿಮ್ಮ ಸಂದೇಶದಲ್ಲಿದ್ದ ವೈಯಕ್ತಿಕ/ಆರ್ಥಿಕ ವಿವರಗಳನ್ನು ಸುರಕ್ಷತೆಗಾಗಿ ಸ್ವಯಂಚಾಲಿತವಾಗಿ ಅಳಿಸಲಾಗಿದೆ. "
        "CivicHelp ಎಂದಿಗೂ ಆಧಾರ್ ಸಂಖ್ಯೆ, ಬ್ಯಾಂಕ್ ಖಾತೆ, ಕಾರ್ಡ್ ಅಥವಾ UPI ವಿವರಗಳನ್ನು ಕೇಳುವುದಿಲ್ಲ.",
        "\n\nPrivacy notice: Sensitive ID or financial details in your message were automatically redacted before saving. "
        "CivicHelp never asks for Aadhaar numbers, bank accounts, payment cards, or financial credentials on Telegram.",
    ),
    "rate_limit_notice": (
        "ನೀವು ಬಹಳ ವೇಗವಾಗಿ ಅನೇಕ ಸಂದೇಶಗಳನ್ನು ಕಳುಹಿಸಿದ್ದೀರಿ. ದಯವಿಟ್ಟು ಒಂದು ನಿಮಿಷ ಕಾದು ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ.",
        "You have sent too many messages in a short period. Please wait a minute before trying again.",
    ),
}

# The four results of ai/priority_agent.py, in both languages.
PRIORITIES: dict[str, tuple[str, str]] = {
    "Critical": ("ತುರ್ತು", "Critical"), "High": ("ಹೆಚ್ಚು", "High"),
    "Medium": ("ಮಧ್ಯಮ", "Medium"), "Low": ("ಕಡಿಮೆ", "Low"),
}
PRIORITY_REASONS: dict[str, tuple[str, str]] = {
    "Potential immediate threat to public safety.": (
        "ಜನರ ಸುರಕ್ಷತೆಗೆ ತಕ್ಷಣದ ಅಪಾಯ ಇರಬಹುದು.", "It may be an immediate danger to people.",
    ),
    "Potential safety risk or significant public disruption.": (
        "ಸುರಕ್ಷತೆಗೆ ಅಪಾಯ ಅಥವಾ ಜನರಿಗೆ ದೊಡ್ಡ ತೊಂದರೆ ಇರಬಹುದು.", "It may be a safety risk or a serious disruption.",
    ),
    "Appears to be a minor issue with limited impact.": (
        "ಇದು ಸಣ್ಣ ಸಮಸ್ಯೆಯಂತೆ ಕಾಣುತ್ತದೆ.", "It looks like a smaller problem.",
    ),
    "Routine public-service issue requiring assessment.": (
        "ಇದು ಸಾಮಾನ್ಯ ಸೇವಾ ಸಮಸ್ಯೆ, ಸಿಬ್ಬಂದಿ ಪರಿಶೀಲಿಸುತ್ತಾರೆ.", "It is a routine problem for the staff to assess.",
    ),
}

CHOOSE_LANGUAGE = "ಯಾವ ಭಾಷೆಯಲ್ಲಿ ಮಾತನಾಡೋಣ?\nWhich language would you like?"
ASK_AGAIN_AFTER_AGREEING = (
    "ನಿಮ್ಮ ಸಂದೇಶವನ್ನು ಇನ್ನೂ ಉಳಿಸಿಲ್ಲ. ಒಪ್ಪಿದ ನಂತರ ಮತ್ತೆ ಕಳುಹಿಸಿ.\n"
    "I haven't saved your message yet. Please send it again after you agree."
)
WELCOME = (
    "ನಮಸ್ಕಾರ, ನಾನು CivicHelp.\n"
    "ಬೆಂಗಳೂರಿನ ರಸ್ತೆ, ಕಸ, ನೀರು, ಚರಂಡಿ ಅಥವಾ ಬೀದಿ ದೀಪದ ಸಮಸ್ಯೆಯನ್ನು ನನಗೆ ತಿಳಿಸಿ. ಅದನ್ನು ಸರಿಯಾದ ಕಚೇರಿಯ "
    "ದೂರಾಗಿ ದಾಖಲಿಸುತ್ತೇನೆ.\n\n"
    "ಇದಕ್ಕಾಗಿ ನಿಮ್ಮ ಟೆಲಿಗ್ರಾಮ್ ಗುರುತು, ಸಂದೇಶಗಳು, ಸ್ಥಳ ಮತ್ತು ಚಿತ್ರಗಳನ್ನು ಬಳಸಿ, ದೂರು ನಿರ್ವಹಿಸುವ ಸಿಬ್ಬಂದಿಗೆ "
    "ತೋರಿಸುತ್ತೇನೆ. ಇದು ಸ್ವತಂತ್ರ ಯೋಜನೆ, ಸರ್ಕಾರಿ ಸೇವೆಯಲ್ಲ.\n\n"
    "Hello, I'm CivicHelp. Tell me about a road, garbage, water, drainage or street light problem in Bengaluru, "
    "and I'll register it as a complaint for the right office.\n\n"
    "To do this I use your Telegram identity, messages, location and photos, and show them to the staff who "
    "handle the complaint. This is an independent project, not a government service."
)
AGREE_KN = "ಒಪ್ಪುತ್ತೇನೆ, ಕನ್ನಡದಲ್ಲಿ ಮುಂದುವರಿಸಿ"
AGREE_EN = "I agree, continue in English"


def say(key: str, lang: str, **values: object) -> str:
    kannada, english = TEXTS[key]
    text = kannada if lang == "kn" else english
    return text.format(**values) if values else text
