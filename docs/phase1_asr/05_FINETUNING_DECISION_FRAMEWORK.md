# 05 — Fine-Tuning Decision Framework

**Date:** 2026-12-03  
**Policy:** Do **not** initiate training until Phase 1A pretrained benchmarks are executed and evaluated.

---

## 1. Decision Thresholds: Pretrained vs. Fine-Tuning

Pretrained ASR (with editable composer confirmation) is **sufficient for Phase 1B** if **all** of the following hold on the 50-clip benchmark:
1. **Zero Meaning Reversals** on safety-critical red-flag or negation phrases across `en`, `ml`, and `ml-en`.
2. **Negation Preservation >= 95%** and **Duration Preservation >= 90%** across all buckets.
3. **Clinical Concept Preservation >= 85%** on `ml` and `ml-en` (and >= 95% on `en`).
4. **CPU Latency / Memory:** $\text{RTF} < 1.0$ (or < 3–4 s warm latency for a 10 s clip) within <= 2.5 GB peak RAM on the target CPU host (or approved cloud/GPU worker).

**Consider Domain-Specific Fine-Tuning** if **any** of the following occur:
- Pretrained `faster-whisper` (`small` / `large-v3-turbo`) or `IndicWhisper` exhibits **>= 1 meaning reversal** on negations, **< 85% clinical concept preservation**, or **frequent script corruption** on `ml` / `ml-en` code-mixed speech.
- Pretrained `IndicConformer` fails to preserve English medical terms in `ml-en` code-mixed speech (e.g., dropping or mangling *"chest pain"*, *"BP"*, *"sugar"*, *"allergy"*).

---

## 2. Whisper LoRA Feasibility (Kaggle / Google Colab GPUs)

- **Why Not Local:** The `D:\medcon5` host has 7.76 GB RAM and no NVIDIA GPU (`00_ENVIRONMENT_ANALYSIS.md`), making local Whisper LoRA training infeasible.
- **Cloud GPU Feasibility (Kaggle / Colab Free or Pro):**
  - **Whisper `small` (244M) LoRA (PEFT + 8-bit/FP16):** Easily fits on a **15–16 GB T4/P100 GPU** (typical VRAM ~4–6 GB with batch size 4–8 and gradient accumulation).
  - **Whisper `medium` (769M) / `large-v3-turbo` (809M) LoRA:** Fits on a **16 GB T4/P100** using **QLoRA (4-bit `bitsandbytes`)** or FP16 + gradient checkpointing (~8–12 GB VRAM).
- **Training Data Requirements (If Triggered):**
  - Mix open Malayalam corpora (e.g., **Common Voice Malayalam**, **AI4Bharat IndicVoices / Kathbath**) with **synthetic clinical & code-mixed (`ml-en`) utterances** so the model does not overfit or lose English medical vocabulary.
  - Export LoRA-merged Hugging Face weights to **CTranslate2 (`int8`)** via `ct2-transformers-converter` so the resulting model runs on CPU via `faster-whisper` without changing the runtime adapter.
