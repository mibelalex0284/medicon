# 01 — Multilingual ASR Model Research (English, Malayalam & Code-Mixed)

**Date:** 2026-12-03  
**Scope:** Literature and official-documentation comparison. No models downloaded or benchmarked locally.

---

## 1. Candidate Comparison Matrix

| Model | Params / Size | Architecture | License | Malayalam Support | Code-Mixed (ml-en) Evidence | CPU Inference & Quantization | Fine-Tuning Support |
|---|---|---|---|---|---|---|---|
| **Faster-Whisper `base`** (`Systran/faster-whisper-base`) | ~74M | Whisper Encoder-Decoder via CTranslate2 | **MIT** | Declared (`ml`), weak zero-shot | **Unverified / Weak:** Zero-shot Whisper often mistranscribes Indic words or switches scripts | ~0.5–1.0 GB RAM (`int8` CPU); fast | LoRA / full FT on HF `openai/whisper-base`, then `ct2-transformers-converter` |
| **Faster-Whisper `small`** (`Systran/faster-whisper-small`) | ~244M | Whisper Encoder-Decoder via CTranslate2 | **MIT** | Declared (`ml`), weak zero-shot | **Better than `base`**, but still prone to script confusion without FT/prompting | ~1.0–1.5 GB RAM (`int8` CPU); practical on 8 GB host | LoRA / full FT on `openai/whisper-small` + CT2 conversion |
| **Whisper `medium`** (`openai/whisper-medium` / CT2) | ~769M | Whisper Encoder-Decoder | **MIT** | Declared (`ml`); ~38.6% WER reported for community ML fine-tunes (`thennal/whisper-medium-ml`) | **Moderate** when fine-tuned; zero-shot still struggles on colloquial/medical terms | ~5 GB (PyTorch FP32) / ~2.5–3.5 GB (`int8` CT2); tight on 8 GB host | LoRA / QLoRA on Colab/Kaggle GPU |
| **Faster-Whisper `large-v3-turbo`** (`int8`) | ~809M (4 decoder layers) | Pruned Whisper `large-v3` via CTranslate2 | **MIT** | Declared (`ml`); stronger acoustic encoder than `small`/`medium` | **Strongest zero-shot candidate** for mixed English+Malayalam due to `large-v3` encoder | ~1.5–2.5 GB RAM (`int8` CT2); ~4x faster than PyTorch `large-v3` | LoRA on `openai/whisper-large-v3-turbo` + CT2 conversion |
| **AI4Bharat `indic-conformer-600m-multilingual`** | ~600M | Conformer + Hybrid CTC/RNNT | **MIT** (gated HF repo) | **Strong:** Trained on 22 scheduled Indian languages | **Limited for English code-mix:** Optimized for Indic scripts; unexpected English tokens may be transliterated or dropped | Heavy PyTorch/NeMo stack; Windows NeMo compatibility is fragile; ~2.5–4 GB RAM | Supported via NeMo / AI4Bharat recipes (Linux/GPU) |
| **AI4Bharat `IndicWhisper`** (e.g., `vistaar` ML fine-tunes) | ~244M (`small`) / ~769M (`medium`) | Fine-tuned Whisper on Vistaar (~10.7k hrs) | **MIT** (per AI4Bharat) | **Strong:** Outperforms zero-shot Whisper on Vistaar (Kathbath, FLEURS) | **Promising:** Retains Whisper multilingual transfer while improving ML phonetics | Convertible to CTranslate2 (`int8`) if weights are standard HF Whisper | Already fine-tuned; further domain LoRA possible |

---

## 2. Published Evidence vs. Unverified Assumptions

### Verified from Published Sources & Documentation
1. **Zero-shot OpenAI Whisper (`base`/`small`) on Malayalam:** Reported in community/HF evaluations on Common Voice and FLEURS to have high WER (often **85%–100%+**) with frequent script confusion (e.g., outputting Tamil script or hallucinated tokens) unless fine-tuned or guided (`language="ml"`).
2. **Fine-tuned Whisper on Malayalam:** Community checkpoints fine-tuned on Common Voice (e.g., `thennal/whisper-medium-ml`) report ~**38.6% WER** (raw) on Common Voice Malayalam; `whisper-small` fine-tunes report **37%–45% WER** depending on split and text normalization.
3. **AI4Bharat Vistaar & IndicConformer:** On the Vistaar benchmark (59 test sets including FLEURS and Kathbath), **IndicWhisper** and **IndicConformer** achieve substantially lower Malayalam WER than zero-shot Whisper and generic commercial APIs.
4. **CTranslate2 `int8` Quantization:** Reduces RAM footprint by ~2–4x with minimal WER degradation compared to FP16/FP32.

### Assumptions That Must Be Tested (Not Yet Verified)
1. **Clinical & Colloquial Code-Mixed Accuracy:** Neither Common Voice, FLEURS, nor Kathbath measures **Malayalam-English clinical code-mixing** (e.g., *"രണ്ട് ദിവസമായി chest pain ഉണ്ട്, പനി ഇല്ല"*).
2. **Negation & Duration Preservation:** Standard WER treats a dropped *"ഇല്ല"* (*no/not*) or *"not"* as a single-word deletion (low WER impact), whereas clinically it causes a **complete meaning reversal**.
3. **Script Consistency:** Whether a model outputs mixed Malayalam+Latin (`"chest pain ഉണ്ട്"`), pure Malayalam transliteration (`"ചെസ്റ്റ് പെയിൻ ഉണ്ട്"`), or pure English, and how downstream `gemini.py` + safety screening handles each.

---

## 3. Preliminary Recommendation for Benchmark Shortlist

Because CareRoute-X requires **unrestricted natural speech** in **English, Malayalam, and Malayalam-English code-mixing** on a **CPU-only 7.76 GB host**:
1. **Include in Benchmark:**
   - `faster-whisper` **`base`** (`int8`) — fast CPU baseline.
   - `faster-whisper` **`small`** (`int8`) — practical CPU baseline.
   - `faster-whisper` **`large-v3-turbo`** (`int8`) — high-capacity encoder within ~2 GB RAM.
   - `faster-whisper` **`medium`** (`int8`) or a **Malayalam fine-tuned Whisper** (`thennal/whisper-medium-ml` / `IndicWhisper` converted to CT2) — tests whether Malayalam FT beats zero-shot `large-v3-turbo`.
   - `ai4bharat/indic-conformer-600m-multilingual` — included as an optional/Linux-or-WSL adapter if NeMo/ONNX dependencies resolve cleanly; otherwise flagged for Colab/Linux runner.
2. **Do Not Select Yet:** Final model choice is **BLOCKED** until the Phase 1A benchmark runs on the 50-recording synthetic clinical dataset (`03_BENCHMARK_DESIGN.md`).
