# 00 — CareRoute-X Phase 0 executive summary

**Decision:** Reuse the current conversational triage engine for text and voice. The operational backend works in local tests. The clinical disposition contract and uncertainty handling need hardening before multilingual or voice intake is used with patients.

**Snapshot:** 3 December 2026, `D:\medcon5`, `main`, commit `c72b28b0fd57ac55d8b673c221426c5b2ec863c3`. The tracked tree was clean at audit start. This phase added audit documentation only.

## Verified and reusable

- FastAPI role guards, synthetic patient/doctor/admin operations, scheduling, appointment booking, check-in, queue transitions, consultation, wait heuristics and deterministic MCDA executed in local tests. [Implementation matrix](02_IMPLEMENTATION_STATUS.md)
- The chat uses an owned triage session, persisted message replay, structured evidence, raw-text and mapped-evidence safety gates, adaptive questioning, stopping, specialty routing and a clinician intake report. The local API indexed 223 evidence records and exposed no prediction path. [Triage and safety](04_TRIAGE_AND_SAFETY_AUDIT.md)
- No active disease classifier or disease-prediction API was found. The deployment manifest still installs research libraries and can package historical training/data artifacts. Keep the active evidence catalog and isolate the classifier research assets in a later phase. [Disease dependency audit](03_DISEASE_DEPENDENCY_AUDIT.md)

## Critical findings

- A model-proposed emergency stop can create emergency text with `red_flag_detected=false` in the stored assessment. Doctor matching checks the persisted flag. Standalone booking has no triage linkage. Persist a single authoritative disposition and apply it consistently. [SAFE-03 and SAFE-04](04_TRIAGE_AND_SAFETY_AUDIT.md#safety-findings)
- Critical ambiguity can be lost between turns. Current raw-text screening and answer shortcuts are English-centered. The UI treats uncertainty flags as emergency alerts, and the flow can stop before resolving critical ambiguity. Provider failures also prevent screening that depends on extraction. [SAFE-01 and SAFE-02](04_TRIAGE_AND_SAFETY_AUDIT.md#safety-findings)
- Transcript/assessment writes can commit in pieces, and browser URLs and storage can contain health concerns. Stabilize turn transactions and review access, retention and external provider data before adding audio. [Safety](04_TRIAGE_AND_SAFETY_AUDIT.md) · [Security and privacy](07_TEST_AND_SECURITY_REPORT.md)
- The current knowledge layer is controlled vocabulary lookup. Basic semantic retrieval, versioned provenance, independent Malayalam/code-mix evaluation, ASR and TTS still require implementation. The Find Care microphone inserts a demo sentence. [RAG and LLM](05_RAG_AND_LLM_AUDIT.md) · [Voice readiness](06_VOICE_INTEGRATION_READINESS.md)

## Test result and boundaries

The isolated backend run collected **396** tests, with **385 passed, 1 failed, 10 skipped, and 0 setup errors** in 22.82 seconds. The admin CLI dry-run test failed because it used a separate SQLite session without the fixture schema. Three JWT time-claim tests failed under an earlier alternate key configuration and passed with the repository's built-in test fixture. All **155** frontend Node tests and the TypeScript check passed. No browser audio, live Gemini, live Supabase, PostgreSQL migrations/concurrency, production deployment or clinical safety validation was verified. The backend tests use SQLite and provider doubles. Model fit, deployed database permissions, source revision/redistribution rights and Malayalam safety/voice performance remain unverified. [Test report](07_TEST_AND_SECURITY_REPORT.md)

## Recommended next phase

Implement the safety and test foundations first. Use `/patient/triage` to capture/confirm transcripts, submit through the existing messages endpoint, handle locale before the first safety gate, and synthesize approved response text after canonical disposition. Benchmark speech candidates before selection and keep Malayalam text available when optional audio falls back to English. Establish a locked, independent bilingual holdout and verify staging with disposable identities and PostgreSQL data. [Roadmap](09_GAP_ANALYSIS_AND_ROADMAP.md) · [Research readiness](08_RESEARCH_READINESS.md)

## Report index

1. [Repository inventory](01_REPOSITORY_INVENTORY.md)
2. [Implementation status](02_IMPLEMENTATION_STATUS.md)
3. [Disease dependency audit](03_DISEASE_DEPENDENCY_AUDIT.md)
4. [Triage and safety audit](04_TRIAGE_AND_SAFETY_AUDIT.md)
5. [RAG and LLM audit](05_RAG_AND_LLM_AUDIT.md)
6. [Voice integration readiness](06_VOICE_INTEGRATION_READINESS.md)
7. [Test and security report](07_TEST_AND_SECURITY_REPORT.md)
8. [Research readiness](08_RESEARCH_READINESS.md)
9. [Gap analysis and roadmap](09_GAP_ANALYSIS_AND_ROADMAP.md)
