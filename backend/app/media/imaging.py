"""Photo evidence: upright, no metadata, a sensible size, and faces and number plates blurred.

Blurring is best effort. OpenCV's Haar detectors miss some faces and plates, and the stored file is
the blurred one, so a bystander is not kept in the record by mistake.
"""

from __future__ import annotations

import io
import logging
import tempfile
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

from PIL import Image, ImageFilter, ImageOps, UnidentifiedImageError

logger = logging.getLogger("civicpulse.media.imaging")

MAX_SIDE = 2048
THUMB_SIDE = 320
_FORMATS = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP"}


class ImageProblem(ValueError):
    """The picture cannot be read safely."""


@dataclass(frozen=True)
class CleanImage:
    content: bytes
    faces: int
    plates: int


@cache
def _detectors() -> dict[str, Any] | None:
    try:
        import cv2
        from cv2.data import haarcascades

        root = Path(haarcascades)
        found = {
            "face": cv2.CascadeClassifier(str(root / "haarcascade_frontalface_default.xml")),
            "profile": cv2.CascadeClassifier(str(root / "haarcascade_profileface.xml")),
            "plate": cv2.CascadeClassifier(str(root / "haarcascade_russian_plate_number.xml")),
        }
        if any(detector.empty() for detector in found.values()):
            return None
        return found
    except Exception as exc:  # noqa: BLE001 - blurring is optional, storage is not
        logger.warning("Face and plate blurring is unavailable: %s", type(exc).__name__)
        return None


def _regions(picture: Image.Image) -> tuple[list[tuple[int, int, int, int]], int, int]:
    """Boxes to blur, in the picture's own pixels, with the count of faces and plates."""
    detectors = _detectors()
    if detectors is None:
        return [], 0, 0
    import cv2
    import numpy as np

    small = picture.convert("L")
    scale = min(1.0, 1024 / max(small.size))
    if scale < 1.0:
        small = small.resize((round(small.width * scale), round(small.height * scale)))
    gray = cv2.equalizeHist(np.asarray(small))
    side = min(gray.shape[:2])
    # Strict settings: a pothole or a leaf should not be taken for a face.
    faces = [*detectors["face"].detectMultiScale(gray, 1.1, 7, minSize=(max(24, side // 25),) * 2),
             *detectors["profile"].detectMultiScale(gray, 1.1, 8, minSize=(max(24, side // 25),) * 2)]
    plates = list(detectors["plate"].detectMultiScale(gray, 1.1, 6, minSize=(max(30, side // 20), max(10, side // 60))))
    boxes = []
    for x, y, w, h in [*faces, *plates]:
        pad_w, pad_h = w * 0.15, h * 0.15
        boxes.append((
            max(0, int((x - pad_w) / scale)), max(0, int((y - pad_h) / scale)),
            min(picture.width, int((x + w + pad_w) / scale)), min(picture.height, int((y + h + pad_h) / scale)),
        ))
    return boxes, len(faces), len(plates)


def clean_image(content: bytes, extension: str, *, blur: bool = True) -> CleanImage:
    """Re-encode every photo. This drops metadata and anything hidden after the picture data."""
    fmt = _FORMATS.get(extension)
    if fmt is None:
        raise ImageProblem("Unsupported image type.")
    try:
        with Image.open(io.BytesIO(content)) as opened:
            if opened.width * opened.height > 25_000_000:
                raise ImageProblem("Decoded image exceeds the pixel limit.")
            opened.load()
            picture = ImageOps.exif_transpose(opened)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise ImageProblem("Image could not be decoded safely.") from None
    if picture.mode not in ("RGB", "RGBA", "L"):
        picture = picture.convert("RGBA" if "A" in picture.getbands() else "RGB")
    if fmt == "JPEG" and picture.mode != "RGB":
        picture = picture.convert("RGB")
    picture.info.clear()
    picture.thumbnail((MAX_SIDE, MAX_SIDE))
    faces = plates = 0
    if blur:
        boxes, faces, plates = _regions(picture)
        for box in boxes:
            radius = max(8, (box[2] - box[0]) // 6)
            picture.paste(picture.crop(box).filter(ImageFilter.GaussianBlur(radius)), box[:2])
    out = io.BytesIO()
    options: dict[str, Any] = {"quality": 85, "optimize": True} if fmt == "JPEG" else {}
    if fmt == "WEBP":
        options = {"quality": 85}
    picture.save(out, format=fmt, **options)
    return CleanImage(out.getvalue(), faces, plates)


def thumbnail_for(source: Path) -> Path | None:
    """A small JPEG beside the stored photo, made once and reused."""
    target = source.with_name(f"{source.stem}.thumb.jpg")
    if target.is_file() and not target.is_symlink():
        return target
    try:
        with Image.open(source) as opened:
            opened.load()
            picture = opened.convert("RGB")
        picture.info.clear()
        picture.thumbnail((THUMB_SIDE, THUMB_SIDE))
        with tempfile.NamedTemporaryFile(dir=source.parent, prefix=".thumb-", delete=False) as handle:
            temporary = Path(handle.name)
            try:
                picture.save(handle, format="JPEG", quality=80)
                handle.flush()
                temporary.replace(target)
            finally:
                temporary.unlink(missing_ok=True)
        return target
    except (OSError, UnidentifiedImageError, Image.DecompressionBombError):
        return None
