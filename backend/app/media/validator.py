"""Magic-byte validation, size limits, and EXIF privacy stripping for web and Telegram uploads."""

from __future__ import annotations

import hashlib
import io
import json
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from app.core.config import Settings
from app.services.redaction import redact_text

ALLOWED_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_AUDIO_EXTS = {".ogg", ".opus", ".oga", ".mp3", ".m4a", ".wav", ".webm", ".amr"}
ALLOWED_VIDEO_EXTS = {".mp4", ".3gp", ".mov", ".webm"}
ALLOWED_DOC_EXTS = {".pdf", ".txt"}

EXT_TO_MIME: dict[str, str] = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".ogg": "audio/ogg",
    ".opus": "audio/ogg",
    ".oga": "audio/ogg",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".wav": "audio/wav",
    ".webm": "video/webm",
    ".3gp": "video/3gpp",
    ".mov": "video/quicktime",
    ".mp4": "video/mp4",
    ".pdf": "application/pdf",
    ".txt": "text/plain",
}

MIME_TO_EXT: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "audio/ogg": ".ogg",
    "audio/opus": ".opus",
    "audio/mpeg": ".mp3",
    "audio/mp3": ".mp3",
    "audio/mp4": ".m4a",
    "audio/x-m4a": ".m4a",
    "audio/aac": ".m4a",
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
    "audio/webm": ".webm",
    "audio/amr": ".amr",
    "video/mp4": ".mp4",
    "video/3gpp": ".3gp",
    "video/quicktime": ".mov",
    "video/webm": ".webm",
    "application/pdf": ".pdf",
    "text/plain": ".txt",
}

DANGEROUS_PREFIXES = (
    b"MZ",
    b"\x7fELF",
    b"\xcf\xfa\xed\xfe",
    b"\xfe\xed\xfa\xcf",
    b"#!/",
    b"<?php",
)


class MediaValidationError(ValueError):
    """Raised when uploaded or downloaded civic evidence fails type, magic-byte, or size checks."""


@dataclass(frozen=True)
class ValidatedMedia:
    content: bytes
    media_kind: str
    mime_type: str
    extension: str
    byte_size: int
    sha256_checksum: str
    exif_stripped: bool
    blurred_regions: int = 0
    scanned_by: tuple[str, ...] = ()


def clean_mime_type(raw_mime: str | None) -> str:
    if not raw_mime:
        return "application/octet-stream"
    return raw_mime.split(";", 1)[0].strip().lower() or "application/octet-stream"


def infer_media_kind(*, mime_type: str | None = None, filename: str | None = None) -> str:
    cleaned = clean_mime_type(mime_type)
    if cleaned.startswith("image/"):
        return "image"
    if cleaned.startswith("audio/"):
        return "audio"
    if cleaned.startswith("video/"):
        return "video"
    ext = Path(filename or "").suffix.lower()
    if ext in ALLOWED_IMAGE_EXTS:
        return "image"
    if ext in ALLOWED_AUDIO_EXTS:
        return "audio"
    if ext in ALLOWED_VIDEO_EXTS:
        return "video"
    return "document"


def media_byte_limit(media_kind: str, settings: Settings | None) -> int:
    if settings is None:
        return 16 * 1024 * 1024 if media_kind in ("audio", "video") else 10 * 1024 * 1024
    if media_kind == "video":
        return int(settings.max_video_bytes)
    if media_kind == "audio":
        return int(settings.max_audio_bytes)
    return int(settings.max_image_bytes)


def _check_image_magic(content: bytes, ext: str) -> None:
    if ext in (".jpg", ".jpeg") and content.startswith(b"\xff\xd8\xff"):
        return
    if ext == ".png" and content.startswith(b"\x89PNG\r\n\x1a\n"):
        return
    if ext == ".webp" and len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return
    raise MediaValidationError(f"File header does not match claimed image format '{ext}'.")


def _check_audio_magic(content: bytes, ext: str) -> None:
    if ext in (".ogg", ".opus", ".oga") and content.startswith(b"OggS"):
        return
    if ext == ".wav" and len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WAVE":
        return
    if ext == ".mp3" and (
        content.startswith(b"ID3")
        or (len(content) >= 2 and content[0] == 0xFF and (content[1] & 0xE0) == 0xE0)
    ):
        return
    if ext == ".m4a" and len(content) >= 12 and content[4:8] == b"ftyp":
        return
    if ext == ".webm" and content.startswith(b"\x1a\x45\xdf\xa3"):
        return
    if ext == ".amr" and content.startswith(b"#!AMR"):
        return
    raise MediaValidationError(f"File header does not match claimed audio format '{ext}'.")


def _check_video_magic(content: bytes, ext: str) -> None:
    if ext in (".mp4", ".3gp", ".mov") and len(content) >= 12 and content[4:8] in (
        b"ftyp",
        b"moov",
        b"mdat",
        b"wide",
    ):
        return
    if ext == ".webm" and content.startswith(b"\x1a\x45\xdf\xa3"):
        return
    raise MediaValidationError(f"File header does not match claimed video format '{ext}'.")


def _inspect_av(content: bytes, extension: str, kind: str, max_bytes: int) -> bytes:
    """Inspect streams and remove container metadata without transcoding evidence."""
    ffprobe = shutil.which("ffprobe")
    ffmpeg = shutil.which("ffmpeg")
    if ffprobe is None or ffmpeg is None:
        raise MediaValidationError("Local media validation is unavailable.")
    with tempfile.TemporaryDirectory() as workdir:
        source = Path(workdir) / f"source{extension}"
        source.write_bytes(content)
        try:
            probe = subprocess.run(  # noqa: S603 - fixed executable and private local path
                [ffprobe, "-v", "error", "-protocol_whitelist", "file,pipe",
                 "-show_entries", "stream=codec_type", "-of", "json", str(source)],
                timeout=10, check=True, capture_output=True,
            )
            streams = json.loads(probe.stdout).get("streams", [])
            if not any(stream.get("codec_type") == kind for stream in streams):
                raise MediaValidationError(f"Media contains no {kind} stream.")
            selected_streams = ["-map", "0:v:0", "-map", "0:a:0?"] if kind == "video" else ["-map", "0:a:0"]
            target = Path(workdir) / f"sanitized{extension}"
            subprocess.run(  # noqa: S603 - fixed executable and private local paths
                [ffmpeg, "-nostdin", "-v", "error", "-protocol_whitelist", "file,pipe",
                 "-i", str(source), *selected_streams,
                 "-map_metadata", "-1", "-map_metadata:s", "-1", "-map_chapters", "-1",
                 "-c", "copy", str(target)],
                timeout=15, check=True, capture_output=True,
            )
            if target.stat().st_size > max_bytes:
                raise MediaValidationError("Sanitized media exceeds the safety byte limit.")
            return target.read_bytes()
        except (OSError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
            raise MediaValidationError(f"{kind.capitalize()} could not be validated safely.") from exc


def _clean_image(content: bytes, ext: str) -> tuple[bytes, int]:
    """Re-encode the photo, blur faces and number plates, and drop its metadata."""
    from app.media.imaging import ImageProblem, clean_image

    try:
        cleaned = clean_image(content, ext)
    except ImageProblem as exc:
        raise MediaValidationError(str(exc)) from None
    return cleaned.content, cleaned.faces + cleaned.plates


def _scan(content: bytes, kind: str, ext: str) -> tuple[str, ...]:
    from app.media.scanner import scan_content

    return tuple(scan_content(content, media_kind=kind, extension=ext))


def _check_decodes(content: bytes) -> None:
    try:
        with Image.open(io.BytesIO(content)) as opened:
            if opened.width * opened.height > 25_000_000:
                raise MediaValidationError("Decoded image exceeds the pixel limit.")
            opened.verify()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise MediaValidationError("Image could not be decoded safely.") from None


def validate_and_sanitize_media(
    *,
    content: bytes,
    expected_media_kind: str | None = None,
    claimed_mime: str | None = None,
    filename: str | None = None,
    settings: Settings | None = None,
    inspect_av: bool = True,
) -> ValidatedMedia:
    """Validate type, size and signature, scan for code, and clean photos.

    `inspect_av=False` re-checks a file this function already cleaned, so it is not changed again.
    """
    if not content:
        raise MediaValidationError("Empty media payload is not allowed.")

    lowered_head = content[:64].lstrip().lower()
    if any(content.startswith(sig) for sig in DANGEROUS_PREFIXES) or lowered_head.startswith(
        (b"<script", b"<!doctype html", b"<html")
    ):
        raise MediaValidationError("Unsupported executable or HTML content rejected.")

    cleaned_mime = clean_mime_type(claimed_mime)
    ext = Path(filename or "").suffix.lower()
    if not ext or ext not in EXT_TO_MIME:
        ext = MIME_TO_EXT.get(cleaned_mime, "")

    media_kind = expected_media_kind or infer_media_kind(mime_type=cleaned_mime, filename=filename)
    if media_kind not in ("image", "audio", "video", "document"):
        raise MediaValidationError(f"Unsupported media kind '{media_kind}'.")

    max_bytes = media_byte_limit(media_kind, settings)
    if len(content) > max_bytes:
        limit_mb = max(1, max_bytes // (1024 * 1024))
        raise MediaValidationError(
            f"Uploaded {media_kind} exceeds the {limit_mb} MB safety limit."
        )

    if media_kind == "image":
        if ext not in ALLOWED_IMAGE_EXTS:
            raise MediaValidationError("Only JPG, JPEG, PNG, and WEBP photos are supported.")
        _check_image_magic(content, ext)
        scanned = _scan(content, "image", ext)
        if inspect_av:
            sanitized, blurred = _clean_image(content, ext)
        else:
            _check_decodes(content)
            sanitized, blurred = content, 0
        if len(sanitized) > max_bytes:
            raise MediaValidationError("Sanitized photo exceeds the safety byte limit.")
        canonical_mime = EXT_TO_MIME[ext]
        sha_hex = hashlib.sha256(sanitized).hexdigest()
        return ValidatedMedia(
            content=sanitized,
            media_kind="image",
            mime_type=canonical_mime,
            extension=ext,
            byte_size=len(sanitized),
            sha256_checksum=sha_hex,
            exif_stripped=True,
            blurred_regions=blurred,
            scanned_by=scanned,
        )

    if media_kind == "audio":
        if ext not in ALLOWED_AUDIO_EXTS:
            raise MediaValidationError(
                "Only OGG/Opus, MP3, M4A, WAV, WEBM, and AMR voice notes are supported."
            )
        _check_audio_magic(content, ext)
        scanned = _scan(content, "audio", ext)
        if inspect_av:
            content = _inspect_av(content, ext, media_kind, max_bytes)
        canonical_mime = (
            cleaned_mime
            if cleaned_mime in MIME_TO_EXT and cleaned_mime.startswith("audio/")
            else ("audio/webm" if ext == ".webm" else EXT_TO_MIME[ext])
        )
        return ValidatedMedia(
            content=content,
            media_kind="audio",
            mime_type=canonical_mime,
            extension=ext,
            byte_size=len(content),
            sha256_checksum=hashlib.sha256(content).hexdigest(),
            exif_stripped=False,
            scanned_by=scanned,
        )

    if media_kind == "video":
        if ext not in ALLOWED_VIDEO_EXTS:
            raise MediaValidationError("Only MP4, 3GP, MOV, and WEBM videos are supported.")
        _check_video_magic(content, ext)
        scanned = _scan(content, "video", ext)
        if inspect_av:
            content = _inspect_av(content, ext, media_kind, max_bytes)
        canonical_mime = (
            cleaned_mime
            if cleaned_mime in MIME_TO_EXT and cleaned_mime.startswith("video/")
            else EXT_TO_MIME[ext]
        )
        return ValidatedMedia(
            content=content,
            media_kind="video",
            mime_type=canonical_mime,
            extension=ext,
            byte_size=len(content),
            sha256_checksum=hashlib.sha256(content).hexdigest(),
            exif_stripped=False,
            scanned_by=scanned,
        )

    if ext not in ALLOWED_DOC_EXTS:
        raise MediaValidationError("Only PDF and TXT supporting documents are supported.")
    if ext == ".pdf" and not content.startswith(b"%PDF-"):
        raise MediaValidationError("File header does not match PDF signature.")
    if ext == ".txt":
        if b"\x00" in content:
            raise MediaValidationError("Binary null bytes rejected inside text document.")
        try:
            content.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise MediaValidationError("Text document must be valid UTF-8.") from exc
    scanned = _scan(content, "document", ext)
    if ext == ".txt" and inspect_av:
        content = redact_text(content.decode("utf-8"))[0].encode("utf-8")
        if len(content) > max_bytes:
            raise MediaValidationError("Sanitized document exceeds the safety byte limit.")

    return ValidatedMedia(
        content=content,
        media_kind="document",
        mime_type=EXT_TO_MIME[ext],
        extension=ext,
        byte_size=len(content),
        sha256_checksum=hashlib.sha256(content).hexdigest(),
        exif_stripped=False,
        scanned_by=scanned,
    )
