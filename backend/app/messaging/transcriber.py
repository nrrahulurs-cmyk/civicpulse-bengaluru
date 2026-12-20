"""Free local OpenAI Whisper + ffmpeg voice-note & video-audio transcription service."""

from __future__ import annotations

import atexit
import logging
import math
import os
import re
import shutil
import subprocess
import tempfile
import threading
import wave
from dataclasses import dataclass
from importlib import import_module
from importlib.util import find_spec
from pathlib import Path
from typing import Any

from app.core.config import Settings

logger = logging.getLogger("civicpulse.transcriber")

_KANNADA_RE = re.compile(r"[\u0C80-\u0CFF]")
_WHISPER_LOCK = threading.Lock()
_WHISPER_MODELS: dict[str, Any] = {}
_KANNADA_MODELS: dict[tuple[Path, str], Any] = {}
_INFERENCE_LOCK = threading.Lock()
atexit.register(_WHISPER_MODELS.clear)
atexit.register(_KANNADA_MODELS.clear)


@dataclass(frozen=True)
class TranscriptResult:
    text: str
    language: str
    engine: str
    duration_seconds: float | None = None


def _detect_transcript_language(text: str, raw_lang: str | None = None) -> str:
    if _KANNADA_RE.search(text or ""):
        return "kn"
    cleaned = (raw_lang or "").strip().lower()
    if cleaned in ("kn", "kan", "kannada"):
        return "kn"
    return "en"


def _whisper_cache_dir() -> Path:
    return Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "whisper"


def _cached_whisper_weights_exist(model_name: str) -> bool:
    return (_whisper_cache_dir() / f"{model_name}.pt").is_file()


def _get_whisper_model(model_name: str, *, allow_download: bool, device: str) -> Any | None:
    target_device = "cpu" if device in ("auto", "cpu") else device
    cache_key = f"{model_name}:{target_device}"
    with _WHISPER_LOCK:
        cached = _WHISPER_MODELS.get(cache_key)
        if cached is not None:
            return cached
        if not allow_download and not _cached_whisper_weights_exist(model_name):
            return None
        try:
            import whisper

            checkpoint = _whisper_cache_dir() / f"{model_name}.pt"
            model_source = model_name if allow_download else str(checkpoint)
            model = whisper.load_model(
                model_source, device=target_device, download_root=str(checkpoint.parent)
            )
        except Exception as exc:
            logger.warning("Unable to load local Whisper model '%s': %s", model_name, exc)
            return None
        _WHISPER_MODELS[cache_key] = model
        return model


def _cpp_checkpoint(settings: Settings) -> Path | None:
    if settings.whisper_cpp_model_path is not None:
        return settings.whisper_cpp_model_path
    cached_turbo = _whisper_cache_dir() / "ggml-large-v3-turbo-q5_0.bin"
    if settings.whisper_model_name == "turbo" and cached_turbo.is_file() and find_spec("pywhispercpp"):
        return cached_turbo
    return None


def _transcribe_whisper_cpp(
    path: Path, settings: Settings, checkpoint: Path, language_hint: str | None,
) -> tuple[str, str, str] | None:
    if not checkpoint.is_file():
        return None
    key = f"cpp:{checkpoint.resolve()}:{settings.whisper_device}"
    model = _WHISPER_MODELS.get(key)
    if model is None:
        implementation = import_module("pywhispercpp.model")
        model = implementation.Model(
            str(checkpoint.resolve()), n_threads=4, no_timestamps=True, print_progress=False,
            redirect_whispercpp_logs_to=None,
            context_params={"use_gpu": settings.whisper_device != "cpu"},
        )
        _WHISPER_MODELS[key] = model
    (detected, confidence), probabilities = model.auto_detect_language(str(path))
    if detected in ("ta", "te", "ml"):
        # General-purpose Whisper can confuse closely related Dravidian languages.
        # CivicPulse supports Kannada and English and asks citizens to review the result.
        language = "kn"
    elif detected in ("kn", "en") and (detected == "kn" or confidence >= 0.60 or language_hint != "kn"):
        language = detected
    elif language_hint in ("kn", "en"):
        language = language_hint
    elif probabilities["kn"] > probabilities["en"] and probabilities["kn"] >= 0.2:
        language = "kn"
    else:
        return None
    segments = model.transcribe(str(path), language=language, temperature=0.0)
    return " ".join(segment.text.strip() for segment in segments), language, f"whisper.cpp:{checkpoint.stem}"


def _decode_whisper(path: Path, settings: Settings, language_hint: str | None) -> tuple[str, str, str] | None:
    checkpoint = _cpp_checkpoint(settings)
    if checkpoint is not None:
        return _transcribe_whisper_cpp(path, settings, checkpoint, language_hint)
    model = _get_whisper_model(
        settings.whisper_model_name,
        allow_download=settings.whisper_allow_download,
        device=settings.whisper_device,
    )
    if model is None:
        return None
    output = model.transcribe(str(path), fp16=False, task="transcribe")
    return (
        str(output.get("text") or "").strip(),
        str(output.get("language") or ""),
        f"whisper-{settings.whisper_model_name}",
    )


def _decode_kannada(path: Path, model_dir: Path, engine: str) -> tuple[str, str, str] | None:
    model_dir = model_dir.resolve()
    key = (model_dir, engine)
    recognizer = _KANNADA_MODELS.get(key)
    if recognizer is None:
        if engine == "shruti":
            required = {
                "preprocessor": "preprocess.onnx", "encoder": "encode.onnx",
                "uncached_decoder": "uncached_decode.onnx", "cached_decoder": "cached_decode.onnx",
                "tokens": "tokens.txt",
            }
        else:
            required = {"model": "model.int8.onnx", "tokens": "tokens.txt"}
        files = {argument: model_dir / name for argument, name in required.items()}
        if any(not file.is_file() for file in files.values()):
            return None
        implementation = import_module("sherpa_onnx")
        create_recognizer = (
            implementation.OfflineRecognizer.from_moonshine if engine == "shruti"
            else implementation.OfflineRecognizer.from_nemo_ctc
        )
        recognizer = create_recognizer(**{arg: str(file) for arg, file in files.items()}, num_threads=2)
        _KANNADA_MODELS[key] = recognizer

    import numpy as np

    with wave.open(str(path), "rb") as audio:
        if (audio.getnchannels(), audio.getsampwidth(), audio.getframerate()) != (1, 2, 16000):
            return None
        samples = np.frombuffer(audio.readframes(audio.getnframes()), dtype="<i2").astype(np.float32) / 32768
    if not samples.size:
        return None
    stream = recognizer.create_stream()
    stream.accept_waveform(16000, samples)
    recognizer.decode_stream(stream)
    spoken = str(stream.result.text).strip()
    if engine == "shruti":
        return spoken, _detect_transcript_language(spoken), "shruti-kn-onnx"
    return spoken, "kn", "indicconformer-kn-ctc"


def _transcript_result(decoded: tuple[str, str, str] | None, duration: float | None) -> TranscriptResult | None:
    if decoded is None:
        return None
    text, detected_language, engine = decoded
    language = _detect_transcript_language(text, detected_language)
    if "\ufffd" in text or "<|" in text:
        return None
    if language == "kn" and len(_KANNADA_RE.findall(text)) < 2:
        return None
    if language == "en" and (detected_language != "en" or not re.search(r"[A-Za-z]{2}", text)):
        return None
    if engine.startswith("whisper"):
        words = text.casefold().split()
        for phrase_length in range(1, min(8, len(words) // 4) + 1):
            minimum_repeats = 6 if phrase_length == 1 else 4
            repeats = max(minimum_repeats, math.ceil(0.6 * len(words) / phrase_length))
            repeated_phrase = words[-phrase_length:] * repeats
            if repeated_phrase == words[-len(repeated_phrase):]:
                return None
    return TranscriptResult(text=text, language=language, engine=engine, duration_seconds=duration)


def _measure_wav_duration(wav_path: Path) -> float | None:
    try:
        with wave.open(str(wav_path), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            if rate > 0:
                return round(frames / float(rate), 2)
    except Exception:
        return None
    return None


def _convert_to_wav_16k(src_path: Path, out_wav: Path) -> Path | None:
    ffmpeg_bin = shutil.which("ffmpeg")
    if ffmpeg_bin:
        try:
            subprocess.run(  # noqa: S603 - executable is resolved locally and input is a private file
                [
                    ffmpeg_bin,
                    "-nostdin",
                    "-y",
                    "-protocol_whitelist", "file,pipe",
                    "-i",
                    str(src_path),
                    "-vn",
                    "-t", "180",
                    "-ar",
                    "16000",
                    "-ac",
                    "1",
                    "-f",
                    "wav",
                    str(out_wav),
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=20,
                check=True,
            )
            if out_wav.is_file() and out_wav.stat().st_size > 44:
                return out_wav
        except (subprocess.SubprocessError, OSError):
            pass
    if src_path.suffix.lower() == ".wav":
        return src_path
    return None


def probe_whisper_status(settings: Settings) -> dict[str, Any]:
    """Inspect local Whisper package, cached checkpoint weights, and ffmpeg readiness."""
    checkpoint = _cpp_checkpoint(settings)
    installed = False
    try:
        module = import_module(
            "pywhispercpp.model" if checkpoint is not None else "whisper"
        )
        installed = hasattr(module, "load_model") or hasattr(module, "Model")
    except Exception:
        installed = False
    return {
        "enabled": bool(settings.whisper_enabled),
        "installed": installed,
        "model": checkpoint.name if checkpoint is not None else settings.whisper_model_name,
        "weights_cached": (
            checkpoint.is_file() if checkpoint is not None
            else _cached_whisper_weights_exist(settings.whisper_model_name)
        ),
        "ffmpeg_available": shutil.which("ffmpeg") is not None,
    }


def transcribe_media_file(
    media_path: Path,
    *,
    settings: Settings,
    language_hint: str | None = None,
    duration_hint: float | None = None,
) -> TranscriptResult | None:
    """Transcribe local voice notes or video audio tracks using free local Whisper."""
    if not media_path.is_file():
        return None

    measured_duration = duration_hint
    if media_path.suffix.lower() == ".wav" and measured_duration is None:
        measured_duration = _measure_wav_duration(media_path)

    kannada_dir = settings.kannada_asr_model_dir if language_hint == "kn" else None
    if settings.whisper_enabled or kannada_dir is not None:
        with tempfile.TemporaryDirectory() as tmp_str:
            decoded = _convert_to_wav_16k(media_path, Path(tmp_str) / "normalized.wav")
            if decoded is not None:
                measured_duration = _measure_wav_duration(decoded) or measured_duration
                with _INFERENCE_LOCK:
                    if kannada_dir is not None:
                        try:
                            result = _transcript_result(
                                _decode_kannada(decoded, kannada_dir, settings.kannada_asr_engine), measured_duration,
                            )
                            if result is not None:
                                return result
                        except Exception as exc:
                            logger.warning("Local Kannada transcription skipped (%s)", type(exc).__name__)
                    if settings.whisper_enabled:
                        try:
                            return _transcript_result(
                                _decode_whisper(decoded, settings, language_hint), measured_duration,
                            )
                        except Exception as exc:
                            logger.warning("Local Whisper transcription skipped (%s)", type(exc).__name__)

    return None
