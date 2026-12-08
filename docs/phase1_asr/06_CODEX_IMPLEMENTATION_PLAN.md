# 06 — Codex Implementation Plan (Isolated ASR Benchmark Harness)

**Date:** 2026-12-03  
**Target Implementer:** Codex (after owner review and approval)  
**Isolation Rule:** Keep all experimental ASR dependencies and scripts **completely separate** from `backend/requirements.txt` and `backend/app/`.

---

## 1. Proposed Directory Layout

```
backend/research/asr_benchmark/
├── README.md
├── requirements-asr.txt          # Isolated from backend/requirements.txt
├── config.py                     # Reproducibility config (seed, decoding params, paths)
├── audio_preprocessing.py        # 16kHz mono PCM WAV standardization & duration check
├── manifest.py                   # Pydantic schema & loader for dataset/manifest.json
├── metrics.py                    # WER, CER, RTF, latency, peak RSS, normalization
├── adapters/
│   ├── __init__.py
│   ├── base.py                   # Abstract ASRAdapter interface + TranscriptionResult
│   ├── faster_whisper_adapter.py # Supports base, small, medium, large-v3-turbo (int8/fp32)
│   └── indic_conformer_adapter.py# Optional adapter for ai4bharat/indic-conformer-600m-multilingual
├── runner.py                     # CLI benchmark runner + JSON/CSV/human-review sheet export
└── tests/
    ├── test_audio_preprocessing.py
    ├── test_manifest.py
    ├── test_metrics.py
    └── test_runner_mock.py       # Unit tests using mocked adapters (no model downloads in CI)
```

---

## 2. Isolated Dependencies (`requirements-asr.txt`)

- `faster-whisper>=1.1.0` (includes `ctranslate2` and bundled `av`/PyAV)
- `jiwer>=3.0.4` (WER/CER calculation)
- `soundfile>=0.12.1`
- `numpy>=1.26.0`
- `psutil>=5.9.0` (peak RSS memory measurement)
- `pydantic>=2.10.0`
- *(Optional, separate extra for IndicConformer)* `nemo_toolkit[asr]` / `torch` / `torchaudio` (note: document Linux/WSL or Colab requirement if NeMo fails to build on Windows).

---

## 3. Exact Implementation Tasks for Codex

### Task A1 — Manifest & Reproducibility Config
- **Files:** `backend/research/asr_benchmark/config.py`, `backend/research/asr_benchmark/manifest.py`
- **Requirements:** Pydantic models for `AudioSample` (`id`, `audio_path`, `language_bucket`, `speaker_id`, `duration_sec`, `reference_text`, `clinical_concepts`, `expected_negations`, `expected_durations`, `is_red_flag_scenario`) and `BenchmarkConfig` (model list, `compute_type="int8"`, `beam_size=5`, `temperature=0.0`, `sample_rate=16000`). Capture `git_commit`, Python version, CPU/RAM metadata in run output.

### Task A2 — Audio Preprocessing
- **Files:** `backend/research/asr_benchmark/audio_preprocessing.py`
- **Requirements:** Validate WAV/audio readability using `soundfile` (with fallback to `av` if needed, avoiding hard dependency on system `ffmpeg`), resample/verify 16 kHz mono float32/PCM16, compute exact `duration_sec`.

### Task A3 — Evaluation Metrics
- **Files:** `backend/research/asr_benchmark/metrics.py`
- **Requirements:** Implement `compute_wer_cer(reference, hypothesis)` returning both **raw** and **Unicode NFC + punctuation/whitespace-normalized** WER and CER using `jiwer`. Implement `compute_rtf(latency_sec, duration_sec)` and peak RSS memory tracking around load and inference.

### Task A4 — Model Adapters
- **Files:** `backend/research/asr_benchmark/adapters/base.py`, `faster_whisper_adapter.py`, `indic_conformer_adapter.py`
- **Requirements:** Define `ASRAdapter.load()`, `ASRAdapter.transcribe(audio_path, language_hint)`, and `ASRAdapter.unload()` returning `TranscriptionResult(text, detected_language, cold_load_sec, inference_sec, peak_ram_mb)`. Ensure `unload()` + `gc.collect()` frees memory between models on the 7.76 GB host. Mark `indic_conformer_adapter.py` with graceful dependency-missing error if NeMo/HF token is unavailable.

### Task A5 — Benchmark Runner & Exports
- **Files:** `backend/research/asr_benchmark/runner.py`
- **Requirements:** Iterate manifest clips per configured model, export:
  1. `results_<timestamp>.json` (full per-clip + aggregate metrics + environment metadata)
  2. `summary_<timestamp>.csv` (per-model, per-language-bucket WER/CER/RTF/latency/RAM)
  3. `human_review_sheet_<timestamp>.csv` (columns for bilingual reviewer: `clip_id`, `language_bucket`, `model_name`, `reference_text`, `hypothesis_text`, `concept_preservation`, `negation_preservation`, `duration_preservation`, `critical_omissions`, `meaning_reversal`, `reviewer_notes`).

### Task A6 — Unit Tests (No Network / No Large Models)
- **Files:** `backend/research/asr_benchmark/tests/test_*.py`
- **Requirements:** Test synthetic sine-wave WAV preprocessing, manifest validation, Unicode NFC Malayalam WER/CER edge cases, and end-to-end `runner.py` execution using a deterministic mock `ASRAdapter`.

---

## 4. Acceptance Criteria

1. `backend/requirements.txt` and `backend/app/` remain completely untouched.
2. `pytest backend/research/asr_benchmark/tests` passes offline with 0 network calls and 0 model downloads.
3. Running `runner.py` with `faster-whisper` (`base` / `small` / `large-v3-turbo` `int8`) on a sample WAV produces valid JSON, CSV summary, and human-review CSV without exceeding 7.76 GB host memory.
