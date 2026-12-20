"""Refuse files that carry code instead of civic evidence, before anything is stored.

The built-in checks always run. ClamAV runs as well when it is installed on the server.
"""

from __future__ import annotations

import hashlib
import logging
import re
import shutil
import subprocess

from app.media.validator import MediaValidationError

logger = logging.getLogger("civicpulse.media.scanner")

# The industry test file. Every scanner must refuse it, so it proves the check is wired in.
_EICAR = b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!"
_EXECUTABLE_HEADS = (
    b"MZ", b"\x7fELF", b"\xcf\xfa\xed\xfe", b"\xce\xfa\xed\xfe", b"\xfe\xed\xfa\xcf", b"\xfe\xed\xfa\xce",
    b"\xca\xfe\xba\xbe", b"#!", b"<?php", b"\xd0\xcf\x11\xe0",  # The last one is an old Office container.
)
_ARCHIVE_HEADS = (b"PK\x03\x04", b"PK\x05\x06", b"Rar!\x1a\x07", b"7z\xbc\xaf\x27\x1c", b"\x1f\x8b")
# PDF features that run code or hide other files. A page that opens at a set view is normal, so
# /OpenAction alone is allowed.
_PDF_ACTIVE = re.compile(rb"/(JavaScript|JS|Launch|EmbeddedFiles?|RichMedia|XFA|SubmitForm|ImportData)\b")
_PDF_NAME_ESCAPE = re.compile(rb"#([0-9A-Fa-f]{2})")


def _refuse(content: bytes, reason: str) -> MediaValidationError:
    # Only the hash is logged, never the file or its name.
    logger.warning("Refused a file: %s (sha256 %s)", reason, hashlib.sha256(content).hexdigest()[:16])
    return MediaValidationError("This file cannot be accepted. Please send a photo, video, voice note or PDF.")


def _pdf_names(content: bytes) -> bytes:
    """PDF names can hide letters as #xx, so /J#61vaScript means /JavaScript."""
    return _PDF_NAME_ESCAPE.sub(lambda match: bytes([int(match.group(1), 16)]), content)


def _clamav(content: bytes) -> str | None:
    """Run ClamAV when it is installed. Returns the engine name, or None when it is absent."""
    attempted = False
    for program, args in (("clamdscan", ["--no-summary", "--fdpass", "-"]), ("clamscan", ["--no-summary", "-"])):
        binary = shutil.which(program)
        if binary is None:
            continue
        attempted = True
        try:
            result = subprocess.run(  # noqa: S603 - fixed local program, file passed on stdin
                [binary, *args], input=content, capture_output=True, timeout=60, check=False,
            )
        except (OSError, subprocess.SubprocessError):
            continue
        if result.returncode == 1:
            raise _refuse(content, f"{program} found malware")
        if result.returncode == 0:
            return program
    if attempted:
        raise _refuse(content, "ClamAV could not scan the file")
    return None


def scan_content(content: bytes, *, media_kind: str, extension: str) -> list[str]:
    """Raise MediaValidationError for unsafe content. Returns the checks that ran."""
    head = content[:16]
    if _EICAR in content[:4096]:
        raise _refuse(content, "test signature")
    if head.startswith(_EXECUTABLE_HEADS):
        raise _refuse(content, "program or script")
    if head.startswith(_ARCHIVE_HEADS):
        raise _refuse(content, "archive")
    if media_kind == "document" and extension == ".pdf" and _PDF_ACTIVE.search(_pdf_names(content)):
        raise _refuse(content, "PDF with active content")
    engines = ["civichelp-rules"]
    if engine := _clamav(content):
        engines.append(engine)
    return engines


def clamav_available() -> bool:
    return any(shutil.which(program) for program in ("clamdscan", "clamscan"))
