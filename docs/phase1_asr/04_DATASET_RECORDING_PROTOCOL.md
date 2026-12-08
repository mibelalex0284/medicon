# 04 — Synthetic Dataset Recording & Consent Protocol

**Date:** 2026-12-03  
**Scope:** Ethical, non-PHI synthetic speech collection for Phase 1A ASR benchmarking (50 recordings).

---

## 1. Consent & Privacy Requirements

- **Zero Real Patient Audio / PHI:** Recordings must be **100% synthetic scenarios** spoken by consenting adult volunteers (team members or recruited volunteers). Never record real patients or real clinical encounters.
- **Explicit Written Consent:** Each volunteer signs a lightweight consent record confirming voluntary participation, synthetic scenario usage, and permission to store the 50-clip benchmark locally (excluded from git if containing identifiable voices, or anonymized speaker IDs `spk_01`, `spk_02`, ...).
- **No Personal Identifiers in Transcripts:** Do not include real names, phone numbers, addresses, or hospital identifiers in the spoken scenarios.

---

## 2. Scenario Matrix (50 Recordings)

| Language Bucket | Count | Target Duration | Scenario Coverage |
|---|---|---|---|
| **English (`en`)** | 10 | 5–20 s each | Routine outpatient complaints, duration expressions (*"since 3 days"*), explicit negations (*"no chest pain, no fever"*), red-flag phrasing, mild/moderate qualifiers. |
| **Malayalam (`ml`)** | 20 | 5–20 s each | Natural spoken Malayalam (not stiff news-reader prose), colloquial regional variations, negations (*"പനി ഇല്ല"*, *"ശ്വാസതടസ്സം ഇല്ല"*), durations (*"മൂന്ന് ദിവസമായി"*, *"രണ്ട് ആഴ്ച"*), red-flag & routine symptoms. |
| **Code-Mixed (`ml-en`)** | 20 | 5–20 s each | Natural Kerala outpatient speech mixing English clinical nouns/adjectives with Malayalam grammar (e.g., *"രണ്ട് ദിവസമായി chest pain ഉണ്ട്"*, *"BP high ആണ്, പക്ഷെ fever ഇല്ല"*, *"walking ചെയ്യുമ്പോൾ knee pain വരുന്നു"*). |

---

## 3. Recording & Manifest Standards

- **Recording Conditions:** Quiet indoor environment + at least 5–10 clips with mild ambient room noise (simulating mobile/clinic intake) using standard laptop/phone microphones.
- **Audio Format:** Export or convert to **16 kHz, mono, 16-bit PCM `.wav`** (via `soundfile` / Audacity / Python `wave`/`scipy` if `ffmpeg` is absent).
- **Manifest Schema (`dataset/manifest.jsonl` or `manifest.json`):**
  - `id`: unique clip ID (e.g., `ml_en_001`)
  - `audio_path`: relative path to `.wav`
  - `language_bucket`: `"en"` | `"ml"` | `"ml-en"`
  - `speaker_id`: anonymized ID (`spk_01`)
  - `duration_sec`: float
  - `reference_text`: verbatim ground-truth transcript (UTF-8 NFC; mixed Malayalam + Latin script for `ml-en`)
  - `clinical_concepts`: list of expected key concepts (e.g., `["chest pain", "2 days"]`)
  - `expected_negations`: list of negated concepts (e.g., `["fever"]`)
  - `expected_durations`: list of duration strings (e.g., `["2 days"]`)
  - `is_red_flag_scenario`: boolean
