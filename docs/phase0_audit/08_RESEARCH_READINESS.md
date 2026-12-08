# 08 — Research evaluation readiness

## Existing evaluation evidence

| Task | What can be evaluated now | What is still missing |
|---|---|---|
| Evidence extraction, negation, duration, severity and unsupported evidence | `backend/tests/unit/{test_llm_provider.py,test_gemini_live.py,test_gemini_optimization.py,test_gemini_retry_hardening.py}` cover schema, mocked errors and curated cases. `test_triage_safety_regression.py` covers negation and replay. The archived live audit has category metrics. | A blinded, source-span-labelled holdout with English, Malayalam and code-mixed strata. Detect known-but-unsupported codes, omitted evidence and incorrect polarity independently. |
| Emergency detection, appropriate clarification and abstention | `test_conversational_triage_api.py`, `test_adaptive_triage_engine.py:484–650` and `test_stopping_policy.py` cover explicit emergency and hand-coded uncertainty/correction scenarios. | A repeatable benchmark for ambiguity, history, contradiction, service failure, refusal, safe final disposition, and ambiguous vs explicit emergency. False reassurance and inappropriate escalation require review criteria. |
| Adaptive efficiency and provider budget | `test_question_selector.py`, `test_phase_3b_6_efficiency.py` and `test_gemini_optimization.py` exercise selection, skipped calls and retries. `backend/ml/archive/evaluation/audit_stage4b2.py` reports older simulator turns, duplication and entropy. | Paired runs on the same intake cases, with turns to completion, redundant questions, prevented unsafe stops, latency and rate limits grouped by strategy. |
| Clinical retrieval | `test_evidence_provider.py` verifies dictionary lookup and malformed inputs. | Reviewed corpus, masked relevance judgments, multilingual retrieval queries, no-answer cases and human evidence-grounding scores. |
| Healthcare navigation | `tests/api/test_end_to_end_integration.py` and `test_operational_workflow.py` exercise synthetic booking/queue/consultation. `test_doctor_recommendation.py` covers specialty and eligibility. | Adjudicated care pathway and specialty appropriateness, completion and handoff success. No prospective outcomes or measured clinical accuracy. |

| ID · severity · status | Evidence and verified behavior | Limitation and recommendation |
|---|---|---|
| RES-01 · HIGH · PARTIALLY_IMPLEMENTED | `backend/ml/training/train.py:149–178,331–352` detects duplicates but splits by stratified rows. The bundled historical metrics record 1,200 rows, 24 labels, 43 distinct repeated texts, exact overlap of 11 train/validation, 9 train/test and 1 validation/test. Verified by inspecting saved metrics and counting CSV rows. | Historical disease-classification accuracy does not validate navigation. Any use for research must group normalized duplicates and related templates or scenarios before splits. No evidence establishes overlap between provider pretraining and this repository. |
| RES-02 · HIGH · PARTIALLY_IMPLEMENTED | `backend/ml/archive/evaluation/audit_results.json` has 1,000 historical simulator cases. `audit_stage4b3b_results.json` records 46 cases, 40 live calls, 6 planned safety checks, and 25 pass/21 fail. `audit_stage4b2.py:71–122,202–226` relies on archived simulator/disease APIs and an external dataset. Counts were read from artifacts. | These are historical outputs, without a reproducible current commit/provider/dataset record or fresh clinical verification. The old scripts were not run. Track provenance and exclude diagnostic metrics from current safety claims. |
| RES-03 · HIGH · PARTIALLY_IMPLEMENTED | `backend/app/services/llm/gemini.py:476–532,707–737,1455–1467` embeds phrase-to-code examples, clinical case/complaint language, negation, uncertainty and correction examples. `triage_service.py:33–84` embeds safety phrase rules. `test_gemini_live.py` and `audit_stage4b3b_gemini.py:24–124` are visible curated cases. | These examples may overlap development or evaluation contexts. Exact overlap with an independent final corpus is UNKNOWN. Record context, prompt and augmentation lineage, and compare normalized text, scenarios and paraphrase groups before locking splits. |
| RES-04 · HIGH · NOT_IMPLEMENTED | Test inventory, `backend/ml/archive/evaluation/` and tracking files showed no locked, independent bilingual/navigation holdout or patient-facing current semantic retrieval benchmark. | Use independent review and release gates. Raw audio or real patient data need explicit consent and controlled access. No collection was performed in Phase 0. |

## Freeze the existing policy baseline

Use commit `c72b28b0fd57ac55d8b673c221426c5b2ec863c3` and record configuration values including `TRIAGE_MAX_TURNS`, default 7. `question_selector.py:69–100` weights chief complaint 0.25, duration 0.20, severity 0.20, safety coverage 0.15 and characterization 0.20 with a 0.10 partial contribution. `stopping_policy.py:101–109,125–201` defaults to minimum completeness 0.65 and minimum two turns on the ordinary heuristic path. Decline, cap, explicit provider status and safety logic can take independent branches. Materialize these settings in an offline evaluation config alongside provider/model revision, prompt hash, corpus/evidence digest, random seed, runtime versions and cost budget.

## Offline evaluation matrix

| Variant | Enabled mechanisms |
|---|---|
| A | LLM-only output on de-identified/synthetic offline cases |
| B | Structured evidence extraction |
| C | B plus existing completeness-based questioning and stopping |
| D | C plus basic semantic RAG |
| E | D plus ontology and source-grounding evidence validation |
| F | E plus uncertainty-aware clarification, abstention and human handoff |
| G | Complete proposed system, with locale-aware gates, approved outputs, and voice/transcript variants |

Use a standalone offline runner and isolated data/provider configuration. No variant without release-grade safety belongs in the patient-facing FastAPI routing or deployment. Use the same case IDs across variants and run a separate paired audio-versus-gold-transcript condition to isolate ASR effects. Archive sanitized case-level decisions, stop and evidence provenance, retrieval decisions, failures, and model versions.

### Annotation, splits and reporting

- Separate prompt/training material, development cases and a locked final holdout by scenario family, normalized duplicates, source, patient/speaker and translation or paraphrase lineage. Assign mixed-language variants with their source family. Keep final holdout out of prompt authoring, lexicon tuning, retrieval indexing and threshold selection.
- Have at least two independent qualified reviewers label emergency and negation with evidence spans, source uncertainty, history, a required action and acceptable clarification. Adjudicate disagreements, document agreement and review ambiguous cases with Malayalam-capable clinicians. Use independent review for the locked set.
- Report numerator/denominator and 95% intervals for safety sensitivity, false escalation, missed escalation, critical unsupported evidence and confirmation failures. Use binomial Wilson or exact intervals for independent counts, and clustered bootstrap by case/speaker for correlated turns or repeated outputs. Use paired comparisons across variants. Zero observed failures still has an upper uncertainty bound.
- Report evidence precision/recall, polarity and duration retention, clarification appropriateness, abstention/coverage, turns, retrieval Recall@k and source support, disposition correctness, ASR WER/CER plus critical concept error, median/p95 latency and provider failures. Present denominators and intervals by language, modality and critical-risk stratum. Operational software tests and independent clinical validation answer different questions.
