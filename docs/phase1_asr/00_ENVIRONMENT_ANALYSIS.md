# 00 — Hardware and Environment Analysis

**Date:** 2026-12-03  
**Workspace:** `D:\medcon5`  
**Mode:** Read-only inspection (no packages installed, no models downloaded)

---

## 1. Host Hardware Inventory (`VERIFIED`)

| Resource | Observed Value | Implication for ASR |
|---|---|---|
| **CPU** | 11th Gen Intel(R) Core(TM) i5-1155G7 @ 2.50 GHz (4 cores, 8 logical processors) | CPU-only inference; AVX2/VNNI-capable mobile Tiger Lake CPU. Suitable for quantized (`int8`) small/base models, slow for large FP32 models. |
| **RAM** | **7.76 GB** total physical RAM (0.47 GB free at snapshot) | **Primary bottleneck.** After OS, IDE, browser, and backend/frontend processes, available headroom for ASR is ~1.5–2.5 GB. Models requiring >3 GB active RAM risk swapping or OOM. |
| **GPU** | Intel(R) Iris(R) Xe Graphics (~1 GB adapter RAM); **no NVIDIA CUDA GPU** (`nvidia-smi` absent) | No CUDA acceleration locally. PyTorch/CTranslate2 must run on CPU (`device="cpu"`). |
| **Disk** | `D:` 244.66 GB free (72.74 GB used); `C:` 20.29 GB free (137.36 GB used) | Ample space on `D:` for datasets/cache if Hugging Face/model cache is pointed to `D:`; `C:` is relatively tight. |

---

## 2. Software, Runtime & Dependency Inventory (`VERIFIED`)

| Component | Observed State | Notes |
|---|---|---|
| **Python (host)** | `Python 3.13.5` | Operational `backend/Dockerfile` uses `python:3.12-slim`. Benchmark environment should be isolated (`venv`/separate `requirements.txt`). |
| **FFmpeg / ffprobe** | **Not installed** on `PATH` | `faster-whisper` bundles PyAV (`av`) for decoding, whereas `openai-whisper` and `librosa`/`torchaudio` often require `ffmpeg` on `PATH` for non-WAV formats (`.webm`, `.mp3`, `.m4a`). `soundfile` handles `.wav`/`.flac`/`.ogg` natively. |
| **Operational `backend/requirements.txt`** | FastAPI, Uvicorn, SQLAlchemy, Alembic, `google-genai`, etc. | **Zero** local ML/ASR dependencies. Must remain isolated from experimental ASR packages. |
| **Offline ML `backend/ml/requirements.txt`** | `scikit-learn>=1.5.0`, `joblib>=1.4.0`, `pandas>=2.2.0` | Legacy offline classifier research only. |
| **Global Python ML Packages** | `torch 2.12.1`, `torchaudio 2.11.0`, `transformers 5.12.1`, `huggingface_hub 1.20.1`, `librosa 0.11.0`, `soundfile 0.14.0`, `scipy 1.18.0`, `sentence-transformers 5.6.0` | Already present in global Python, but **not** in `backend/requirements.txt`. |
| **Missing ASR/Eval Packages** | `faster-whisper`, `ctranslate2`, `openai-whisper`, `nemo_toolkit`, `jiwer`, `onnxruntime` | Not installed (and not installed in this analysis phase). |

---

## 3. Feasibility on This Development Machine

| Model / Runtime | Estimated Active RAM (CPU) | Realistic on 7.76 GB Host? | Notes |
|---|---|---|---|
| **Faster-Whisper `base` (`int8`)** | ~0.5–1.0 GB | **YES** | Fast CPU execution, minimal memory pressure. |
| **Faster-Whisper `small` (`int8`)** | ~1.0–1.5 GB | **YES** | Best balance of CPU feasibility and multilingual capacity on 8 GB host. |
| **Faster-Whisper `medium` (`int8`)** | ~2.5–3.5 GB (FP32 PyTorch ~5 GB+) | **MARGINAL (INT8 only)** | Close to RAM ceiling when IDE/browser are open; close heavy apps during benchmark. |
| **Faster-Whisper `large-v3-turbo` (`int8`)** | ~1.5–2.5 GB | **YES (with care)** | 4 decoder layers instead of 32; feasible in `int8` if other apps are closed. |
| **AI4Bharat `indic-conformer-600m-multilingual`** | ~2.5–4.0+ GB (FP32 PyTorch/NeMo) | **MARGINAL / TIGHT** | 600M params + NeMo/PyTorch overhead; requires gated HF access and Linux/WSL or careful Windows wheel compatibility (NeMo often has Windows build issues). |
| **Local Fine-Tuning (Whisper LoRA)** | >12–16 GB VRAM/RAM | **NO** | Must run on Kaggle / Google Colab T4/P100/L4 GPUs, not locally. |
