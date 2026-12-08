# 09 — Gap analysis and roadmap

Complexity estimates describe implementation and verification effort relative to this repository. **Low** is a localized change, **Medium** spans one layer plus contracts/tests, and **High** spans layers, evaluation, or clinical/localization review. Risk concerns user-facing safety, privacy, correctness or deployment. Existing status is evidence-based and refers to the snapshot in [01](01_REPOSITORY_INVENTORY.md).

## Core

| ID · requirement · current status | Reusable implementation | Missing functionality and dependency | Complexity · risk · order |
|---|---|---|---|
| CORE-01 · English/Malayalam text and push-to-talk · PARTIALLY_IMPLEMENTED | Chat composer, authenticated client, sessions, patient language, transcript history | Reviewed Malayalam UI/content, script rendering, mic capture/upload, final editable draft. Depends on canonical safety and session contract, selected speech adapter after benchmarking. [06](06_VOICE_INTEGRATION_READINESS.md) | High · HIGH · 2 text, 4 voice |
| CORE-02 · Code-mixed speech and confirmation · NOT_IMPLEMENTED | Editable text and existing send handler | Code-mixed benchmark, detection hints, polarity/duration/critical-term confirmation and text fallback. Depends on consented holdout and language safety rules. [06](06_VOICE_INTEGRATION_READINESS.md) | High · CRITICAL · 4 |
| CORE-03 · Dynamic multilingual conversation · PARTIALLY_IMPLEMENTED | Adaptive question proposals, evidence IDs and transcript replay | Locale-aware evidence extraction, validated language path through both gates, approved bilingual wording and session resume. Depends on disposition model, localization and bilingual reviewers. [04](04_TRIAGE_AND_SAFETY_AUDIT.md) | High · CRITICAL · 2 |
| CORE-04 · Structured clinical evidence · IMPLEMENTED_NOT_RUNTIME_VERIFIED | Typed provider, ontology, state and structured reporting | Ground claims to spans, polarity/temporality and conflicts. Verify bilingual behavior and provider constraints. [05](05_RAG_AND_LLM_AUDIT.md) | High · HIGH · 1–2 |
| CORE-05 · Basic semantic RAG · NOT_IMPLEMENTED | Evidence dictionary and provider context interfaces | Curated released corpus, embedding model, index, filtered retrieval and relevance tests. Depends on CORE-06. [05](05_RAG_AND_LLM_AUDIT.md) | High · HIGH · 3 |
| CORE-06 · Knowledge provenance · PARTIALLY_IMPLEMENTED | Catalog IDs and four education citations | Versioned source manifest with section, license, review evidence, locale and retrieval IDs. Depends on source rights and clinical review. [05](05_RAG_AND_LLM_AUDIT.md) | Medium · HIGH · 2–3 |
| CORE-07 · Missing knowledge handling · PARTIALLY_IMPLEMENTED | Unknown-code rejection, uncertainty state and provider errors | Distinguish no relevant source, uncertain extraction and provider unavailable. Verify abstention/clarification and fallback. Depends on canonical handoff and retrieval thresholds. [04](04_TRIAGE_AND_SAFETY_AUDIT.md) | Medium · HIGH · 1 then 3 |
| CORE-08 · Completeness-based questions · VERIFIED_WORKING | Completeness scorer, stopping policy, controlled and proposal-driven questions | Freeze baseline and ensure safety precedence at the turn cap and decline. Depends on revised disposition contract. [04](04_TRIAGE_AND_SAFETY_AUDIT.md) | Medium · HIGH · 1 |
| CORE-09 · Clarification, abstention and human handoff · PARTIALLY_IMPLEMENTED | Unknown evidence, flags, selected safety questions, in-person guidance | Persistent critical ambiguity state, explicit resolution criteria and verifiable human handoff. Review wording and integrate booking rules. [04](04_TRIAGE_AND_SAFETY_AUDIT.md) | High · CRITICAL · 1 |
| CORE-10 · Independent emergency engine · PARTIALLY_IMPLEMENTED | English pre-gate and deterministic mapped-code post-gate | Consistent durable emergency result, locale-aware pre-gate, safe fallback during service loss, and UI, matching and booking parity. Depends on evidence span and qualified clinical review. [04](04_TRIAGE_AND_SAFETY_AUDIT.md) | High · CRITICAL · 1–2 |
| CORE-11 · Multilingual TTS with fallback · NOT_IMPLEMENTED | Role-specific client, assistant message and emergency banner | Reviewed Malayalam text, optional English audio fallback, playback controls and intelligibility benchmark. Depends on stable approved response text and approved voice/provider. [06](06_VOICE_INTEGRATION_READINESS.md) | Medium · HIGH · 4 |
| CORE-12 · Specialty and doctor recommendation · VERIFIED_WORKING | Deterministic specialty mapping and MCDA service | Use canonical emergency/handoff state; verify language coverage and requested doctor language preference. Depends on CORE-10. [02](02_IMPLEMENTATION_STATUS.md) | Medium · HIGH · 1–2 |
| CORE-13 · Appointment and queue integration · VERIFIED_WORKING | Booking, check-in, queue and consultation APIs | Enforce triage-linked disposition and verify actual PostgreSQL concurrency, report linkage and authorized handoff. Depends on CORE-09/10. [04](04_TRIAGE_AND_SAFETY_AUDIT.md) | Medium · HIGH · 1 and 5 |
| CORE-14 · Independent safety evaluation · NOT_IMPLEMENTED | Offline fixtures, fake providers, historical metrics as context | Locked independent corpus, bilingual review, grouped splits, replayable baseline runner, confidence intervals and release criteria. Depends on consent and qualified reviewers. [08](08_RESEARCH_READINESS.md) | High · CRITICAL · begin 1, gate 5 |

## Stretch

| ID · requirement · current status | Reuse | Gap and dependency | Complexity · risk · order |
|---|---|---|---|
| STR-01 · Hybrid retrieval · NOT_IMPLEMENTED | Core semantic index and vetted corpus once available | Combine lexical and semantic candidates with measured relevance gains. | Medium · MEDIUM · 6 |
| STR-02 · BM25 · NOT_IMPLEMENTED | Source manifests and tokenizer inputs | Add lexical index with Malayalam segmentation, transliteration handling and normalized clinical terms. Depends on curated Core corpus. | Medium · MEDIUM · 6 before STR-01 experiments |
| STR-03 · Reciprocal Rank Fusion · NOT_IMPLEMENTED | Core retriever and future BM25 | Fuse ranks and tune on development queries, verify relevance and no-match handling. Depends on dense and lexical candidate streams. | Low · MEDIUM · 6 after STR-02 |
| STR-04 · Multilingual reranking · NOT_IMPLEMENTED | Core locale, source-aware candidates and evaluation masks | Benchmark multilingual reranker latency and meaningful relevance against Core retrieval. | Medium · MEDIUM · 6 |
| STR-05 · Utility-based question selection · PARTIALLY_IMPLEMENTED | Completeness, gap checks and fixed proposal scores | Design a utility function from measured value/cost; preserve hard safety precedence. Fixed `expected_information_gain` in `question_selector.py:497–506` is not a statistical estimate. | High · HIGH · 6 |
| STR-06 · Advanced uncertainty evaluation · NOT_IMPLEMENTED | Explicit uncertainty/abstention and Core holdout | Compare calibrated selective performance, ambiguity strata and confidence behavior after Core. | High · HIGH · 6 |
| STR-07 · Improved contradiction resolution · PARTIALLY_IMPLEMENTED | Correction/contradiction state and replay | Add richer fine-grained conflicting-source and temporal resolution beyond the Core critical-ambiguity requirement. Depends on source-linked state and evaluation. | High · HIGH · 6 |

## Conditional research

| ID · requirement · current status | Reuse | Gap and dependency | Complexity · risk · order |
|---|---|---|---|
| RESX-01 · Whisper LoRA · NOT_IMPLEMENTED | Benchmarked speech adapter | Requires an observed baseline gap, licensed consented train data, compute and independent holdout. | High · HIGH · 7, only if justified |
| RESX-02 · Extended clinical speech dataset · NOT_IMPLEMENTED | Core consent, annotation and provenance protocol | Requires separate consent, governance, representative collection and locked speaker splits. | High · HIGH · 7 |
| RESX-03 · Continuous streaming · NOT_IMPLEMENTED | Shared voice/text session and turn endpoint | Streaming transport, privacy controls, access, bounded buffers and finalization. Depends on completed push-to-talk and proven need. | High · HIGH · 7 |
| RESX-04 · Barge-in · NOT_IMPLEMENTED | Future playback cancellation and streaming transport | Interruptible playback and unambiguous turn boundaries, including urgent guidance handling. Depends on streaming and usability review. | High · HIGH · 7 |
| RESX-05 · Statistical information gain · NOT_IMPLEMENTED | Completeness dimensions and outcome instrumentation | Estimate value of information from a suitable navigation/evidence dataset. Keep disease-posterior experiments outside the application. | High · HIGH · 7 |
| RESX-06 · Advanced uncertainty calibration · NOT_IMPLEMENTED | Held-out labels, selective predictions and uncertainty logs | Requires adequate independent sample size, calibrated targets, subgroup reliability and drift monitoring. | High · HIGH · 7 |

## Sequence and release gates

1. **Next development phase — safety and test foundations.** Reconcile persisted emergency/human-review outcomes with chat, recommendation and booking. Preserve critical ambiguity, make turn commits idempotent, add disclosure and logging boundaries, and isolate a reproducible test environment. Start independent evaluation and approved clinical content work in parallel.
2. Wire English/Malayalam **text first** through one session and both safety gates. Gate on bilingual contradiction, historical mentions, negation, emergency and service-outage cases.
3. Add source provenance and minimal semantic retrieval with a missing-knowledge fallback. Check that retrieval-only changes cannot decide emergency or booking.
4. Benchmark the voice shortlist and only then implement push-to-talk and optional TTS behind the same chat turn. Require confirmation and safe fallback for ambiguous transcription.
5. Validate integrated operations in disposable PostgreSQL/Supabase staging and run the locked independent clinical and voice holdout with denominators and confidence intervals. Document release thresholds and residual risks.
6. Consider Stretch only after the Core release gates.
7. Start Research extensions only with explicit scope and evidence of benefit.

No Stretch or conditional research extension is required for Core completion. See [00](00_EXECUTIVE_SUMMARY.md) for current blockers and scope.
