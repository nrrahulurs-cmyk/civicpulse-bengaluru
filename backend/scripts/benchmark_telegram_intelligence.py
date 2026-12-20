"""Measure the local Telegram models on synthetic or explicitly supplied public fixtures."""

import argparse
import csv
import json
import re
import shutil
import subprocess
import tempfile
import time
import unicodedata
from pathlib import Path

from PIL import Image, ImageDraw

from app.ai import civic_ai
from app.core.config import Settings
from app.messaging.intake_extractor import classify_bilingual_complaint
from app.messaging.transcriber import transcribe_media_file

CASES = (
    ("en", "A deep pothole has formed on 100 Feet Road.", "roads"),
    ("en", "The footpath railing near the bus stop is broken and unsafe.", "public_safety"),
    ("en", "Two bags of garbage have been dumped outside the market.", "waste_management"),
    ("kn", "ನಮ್ಮ ಬೀದಿಯ ದೀಪ ಕೆಲಸ ಮಾಡುತ್ತಿಲ್ಲ", "street_lights"),
    ("kn", "ರಸ್ತೆಯಲ್ಲಿ ದೊಡ್ಡ ಗುಂಡಿ ಇದೆ", "roads"),
    ("kn", "ಸಾರ್ವಜನಿಕ ಶೌಚಾಲಯದಲ್ಲಿ ಚರಂಡಿ ಮುಚ್ಚಿದೆ", "sanitation_drainage"),
    ("mixed", "ನಮ್ಮ area ನಲ್ಲಿ drinking water pipe leak ಆಗುತ್ತಿದೆ", "water"),
    ("mixed", "Park ನಲ್ಲಿ playground equipment ಮುರಿದಿದೆ", "public_health"),
    ("roman", "Namma area alli kasa thumbide", "waste_management"),
)


def word_errors(reference: str, transcript: str) -> tuple[int, int]:
    def words(text: str) -> list[str]:
        normalized = unicodedata.normalize("NFC", text).casefold()
        return re.sub(r"[^\w\u0c80-\u0cff]+", " ", normalized).split()

    expected, actual = words(reference), words(transcript)
    distances = list(range(len(actual) + 1))
    for row, expected_word in enumerate(expected, 1):
        next_row = [row]
        for column, actual_word in enumerate(actual, 1):
            next_row.append(min(
                distances[column] + 1, next_row[column - 1] + 1,
                distances[column - 1] + (expected_word != actual_word),
            ))
        distances = next_row
    return distances[-1], len(expected)


def measure_corpus(root: Path, settings: Settings, mode: str) -> dict[str, tuple[int, int]]:
    scores: dict[str, tuple[int, int]] = {}
    if mode in {"all", "voice"}:
        total_errors = total_words = 0
        with (root / "speech.tsv").open(encoding="utf-8") as index:
            for filename, reference in csv.reader(index, delimiter="\t"):
                start = time.perf_counter()
                result = transcribe_media_file(root / filename, settings=settings, language_hint="kn")
                errors, words = word_errors(reference, result.text if result else "")
                total_errors += errors
                total_words += words
                print(json.dumps({
                    "voice_id": filename, "errors": errors, "reference_words": words,
                    "transcribed": result is not None, "engine": result.engine if result else None,
                    "seconds": round(time.perf_counter() - start, 2),
                }), flush=True)
        scores["voice"] = (total_words - total_errors, total_words)
    if mode in {"all", "vision"}:
        correct = total = 0
        with (root / "photos.tsv").open(encoding="utf-8") as index:
            for filename, expected in csv.reader(index, delimiter="\t"):
                start = time.perf_counter()
                image = civic_ai.read_image(root / filename, settings)
                category = (image.category if image.is_civic_problem else "no_issue") if image else None
                correct += category == expected
                total += 1
                print(json.dumps({
                    "photo_id": filename, "expected": expected, "engine": settings.local_llm_model,
                    "category": category,
                    "description": image.description_en if image else None,
                    "hazards": image.hazards if image else [], "seconds": round(time.perf_counter() - start, 2),
                }), flush=True)
        scores["vision"] = (correct, total)
    return scores


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, help="Directory containing speech.tsv and photos.tsv indexes")
    parser.add_argument("--mode", choices=("all", "voice", "vision"), default="all")
    parser.add_argument("--ollama-url", help="Override the local Ollama URL for this run")
    parser.add_argument("--model", help="Override the local reader model for this run")
    parser.add_argument("--whisper-checkpoint", type=Path, help="Select a local whisper.cpp checkpoint")
    parser.add_argument("--kannada-model-dir", type=Path, help="Select a local Kannada model directory")
    parser.add_argument("--kannada-engine", choices=("indicconformer", "shruti"))
    parser.add_argument("--min-score", type=float, help="Fail if any selected corpus score is below this percent")
    args = parser.parse_args()
    if args.min_score is not None and (args.corpus is None or not 0 < args.min_score <= 100):
        parser.error("--min-score requires --corpus and a percentage greater than 0 and at most 100")
    overrides = {
        key: value for key, value in {
            "local_llm_base_url": args.ollama_url,
            "local_llm_model": args.model,
            "whisper_cpp_model_path": args.whisper_checkpoint,
            "kannada_asr_model_dir": args.kannada_model_dir,
            "kannada_asr_engine": args.kannada_engine,
        }.items() if value is not None
    }
    settings = Settings(**overrides)
    if args.corpus is not None:
        scores = measure_corpus(args.corpus, settings, args.mode)
        passed = True
        for mode, (correct, total) in scores.items():
            score = 100 * correct / total if total else None
            meets_target = score is not None and (args.min_score is None or score >= args.min_score)
            passed &= meets_target
            print(json.dumps({
                "summary": mode, "correct": correct, "total": total,
                "score_percent": round(score, 2) if score is not None else None,
                "minimum_percent": args.min_score, "passed": meets_target,
            }), flush=True)
        if not passed:
            raise SystemExit(1)
        return
    offline = settings.model_copy(update={"local_llm_enabled": False})
    print(json.dumps(civic_ai.ai_status(settings)), flush=True)
    for lang, sample, expected in CASES:
        start = time.perf_counter()
        result = classify_bilingual_complaint(sample, settings=settings)
        elapsed = round(time.perf_counter() - start, 2)
        base = classify_bilingual_complaint(sample, settings=offline)
        print(json.dumps({
            "text": lang, "expected": expected, "category": result["category_code"],
            "fallback": base["category_code"], "seconds": elapsed,
        }), flush=True)
    examples = [civic_ai.embed(sample, settings) for sample in (
        CASES[0][1], CASES[4][1], CASES[2][1],
    )]
    if all(examples):
        first, same, different = (item or [] for item in examples)
        print(json.dumps({"embedding": {
            "related_kn": round(sum(a * b for a, b in zip(first, same, strict=True)), 4),
            "different_en": round(sum(a * b for a, b in zip(first, different, strict=True)), 4),
        }}), flush=True)
    with tempfile.TemporaryDirectory() as folder:
        for lang, voice, line in (("en", "Aman", CASES[0][1]), ("kn", "Soumya", CASES[4][1])):
            say, ffmpeg = shutil.which("say"), shutil.which("ffmpeg")
            if say is None or ffmpeg is None:
                break
            audio = Path(folder) / f"{lang}.aiff"
            wav = audio.with_suffix(".wav")
            subprocess.run([say, "-v", voice, "-o", str(audio), line], check=True)  # noqa: S603
            subprocess.run(  # noqa: S603
                [ffmpeg, "-v", "error", "-i", str(audio), "-ar", "16000", "-ac", "1", str(wav)], check=True,
            )
            start = time.perf_counter()
            spoken = transcribe_media_file(wav, settings=settings, language_hint=lang)
            print(json.dumps({
                "voice": lang, "reference": line, "transcript": spoken.text if spoken else None,
                "language": spoken.language if spoken else None, "engine": spoken.engine if spoken else None,
                "seconds": round(time.perf_counter() - start, 2),
            }, ensure_ascii=False), flush=True)
        picture = Image.new("RGB", (500, 350), "#686565")
        draw = ImageDraw.Draw(picture)
        draw.polygon([(0, 350), (190, 20), (310, 20), (499, 350)], fill="#444447")
        draw.ellipse((160, 190, 299, 255), fill="#191515", outline="#9e8e77", width=8)
        path = Path(folder) / "pothole.jpg"
        picture.save(path)
        start = time.perf_counter()
        reader = civic_ai.read_image(path, settings)
        print(json.dumps({
            "image": "synthetic pothole illustration", "category": reader.category if reader else None,
            "description": reader.description_en if reader else None, "seconds": round(time.perf_counter() - start, 2),
        }), flush=True)


if __name__ == "__main__":
    main()
