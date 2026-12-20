"""Modular AI Worker for batch classification, model health, and offline jobs."""

from __future__ import annotations

import argparse
import json
import runpy
from pathlib import Path

from ai.classification_agent import MODEL_PATH, classify_grievance
from ai.priority_agent import calculate_priority
from app.core.config import get_settings
from app.messaging.transcriber import probe_whisper_status

BACKEND_DIR = Path(__file__).resolve().parent.parent


def run_worker_healthcheck() -> dict[str, object]:
    """Verify AI model artifact presence, local Whisper readiness, and deterministic prediction."""
    if not MODEL_PATH.exists():
        return {"status": "missing_model", "model_path": str(MODEL_PATH)}
    sample = classify_grievance("Water pipe leaking near Bengaluru road.")
    priority = calculate_priority("Sparking wire", "Live wire near pedestrians", "Electricity")
    whisper_info = probe_whisper_status(get_settings())
    return {
        "status": "ok",
        "model_path": str(MODEL_PATH),
        "sample_category": sample["predicted_category"],
        "sample_priority": priority["priority"],
        "whisper": whisper_info,
    }


def classify_batch(texts: list[str]) -> list[dict[str, object]]:
    """Run synchronous batch classification for worker pipelines."""
    return [classify_grievance(text) for text in texts if text.strip()]


def run_training_job() -> int:
    """Execute the offline classifier training module cleanly."""
    runpy.run_module("ai.train_model", run_name="__main__")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="CivicPulse Bengaluru AI Worker")
    parser.add_argument("command", choices=["health", "train"], default="health", nargs="?")
    args = parser.parse_args()

    if args.command == "train":
        return run_training_job()

    print(json.dumps(run_worker_healthcheck(), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
