"""Validate and stage citizen media until the complaint is confirmed."""

from __future__ import annotations

import os
from pathlib import Path
from uuid import uuid4

from app.core.config import Settings
from app.media.validator import MediaValidationError, validate_and_sanitize_media


class MediaDownloadError(RuntimeError):
    """A citizen's file could not be fetched or is not acceptable."""


def store_validated_media(
    content: bytes,
    *,
    settings: Settings,
    expected_media_kind: str | None,
    claimed_mime: str,
    filename_hint: str | None,
) -> tuple[str, str, int, str]:
    """Validate citizen media, remove its EXIF data, and stage it for a complaint."""
    try:
        validated = validate_and_sanitize_media(
            content=content,
            expected_media_kind=expected_media_kind,
            claimed_mime=claimed_mime,
            filename=filename_hint,
            settings=settings,
        )
    except MediaValidationError as exc:
        raise MediaDownloadError(str(exc)) from exc

    if settings.is_public and not any(engine in ("clamdscan", "clamscan") for engine in validated.scanned_by):
        raise MediaDownloadError("File scanning is temporarily unavailable. You can report the issue in text.")
    stored_name = f"cloud_{uuid4().hex}{validated.extension}"
    # Stored attachments already use this folder name, so it stays.
    cloud_dir = Path(settings.upload_dir) / "whatsapp_cloud"
    target = cloud_dir / stored_name
    temporary = target.with_suffix(".tmp")
    try:
        cloud_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(validated.content)
        temporary.replace(target)
    except OSError as exc:
        temporary.unlink(missing_ok=True)
        raise MediaDownloadError("Media storage is temporarily unavailable.") from exc

    return (
        f"whatsapp_cloud/{stored_name}",
        validated.mime_type,
        validated.byte_size,
        validated.sha256_checksum,
    )
