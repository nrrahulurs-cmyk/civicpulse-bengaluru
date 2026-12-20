# ADR-004: Explainable, Advisory, Bilingual (English + Kannada) AI Pipeline

- **Status:** Accepted (Task 01)
- **Date:** 2026-12-10

## Context

The existing `ai/train_model.py` trains a TF-IDF + Logistic Regression pipeline on only 74 synthetic English sentences (`21%–34%` confidence across test inputs), reloads the `.joblib` model from disk on every call, has zero Kannada language support, and `app.js` ignores `needs_review=True`.

## Decision

1. Keep the transparent, open-source, auditable **TF-IDF (word + character n-grams) + Calibrated Linear/Logistic Classifier** (or lightweight multilingual local model without external proprietary LLM API dependencies) cached as a singleton at application startup.
2. Expand curated training/evaluation splits across English, Kannada (`kn`), and Bengaluru Kanglish civic expressions, including an explicit **evaluation report** (precision, recall, macro-F1, calibration metrics).
3. Enforce **strictly advisory AI**: return top-k probabilities, top contributing tokens/features, model version, and `advisory_only: true`, and record all officer category/priority corrections in `ai_overrides`.
4. Enhance `priority_agent.py` with negation-aware hazard rules and spatial+textual near-duplicate detection.

## Consequences

- **Positive:** Zero external API cost or PII leakage to cloud LLMs, sub-5ms deterministic inference, transparent feature attribution for government auditors, and first-class Kannada/English parity.
- **Negative / Mitigation:** Requires disciplined curation of bilingual civic examples and honest disclosure of model confidence thresholds; never hides low confidence from officers or citizens.
