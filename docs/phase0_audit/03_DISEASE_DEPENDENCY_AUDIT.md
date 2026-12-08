# 03 — Disease prediction dependency audit

## Runtime call graph

~~~text
Patient chat → /api/v1/triage/sessions/{id}/messages
  → ConversationalTriageOrchestrator.process_patient_turn
      → raw-text deterministic red flags
      → Gemini structured symptom extraction / exact answer shortcut
      → DDXPlus evidence ID and value validation
      → deterministic present-evidence red flags
      → information-completeness selector + Gemini question proposal + stopping policy
      → rule-based acuity and specialty by evidence, symptoms and presentation wording
      → TriageAssessment and deterministic patient guidance
  → /api/v1/doctors/recommend → assessment, hospital/specialty eligibility and MCDA
Questionnaire path → TriageService.assess_session → rules and presentation categories
~~~

| Decision surface | Source and observed dependency |
|---|---|
| Adaptive questions | `backend/app/services/triage/question_selector.py:69–122,358–521` uses information gaps, evidence definitions, safety questions, proposal validation and fallback logic. No runtime condition posterior was found. |
| Stopping | `backend/app/services/triage/stopping_policy.py:111–202` uses emergency state, turn count, completeness and provider proposal status. An LLM proposal can influence stopping and escalation. See [04](04_TRIAGE_AND_SAFETY_AUDIT.md). |
| Emergency and urgency | `backend/app/services/triage/orchestrator.py:152–249,572–580,697–764` uses English raw-text rules and mapped symptom codes, then deterministic acuity factors. The questionnaire uses `triage_service.py:182–261,266–439`. |
| Specialty and doctor matching | `backend/app/services/triage/orchestrator.py:951–999` and `triage_service.py:441–488` resolve symptom/anatomical categories to specialties. `doctor_recommendation_service.py:94–154,239–255` loads the assessment and ranks eligible doctors. |
| Patient response and clinician output | `backend/app/schemas/triage.py:46–134` contains urgency, guidance, specialty, observations and report fields. `orchestrator.py:766–949,1002–1082` renders care guidance and the structured report. `backend/app/schemas/consultation.py:18–33` and `services/consultation_service.py:103–142` accept clinician-entered diagnosis and orders. |

## Findings

| ID | Severity · status | Evidence, observed behavior and method | Test evidence and limitations | Remediation |
|---|---|---|---|---|
| DIS-01 | INFORMATIONAL · NOT_IMPLEMENTED | No active classifier service or prediction endpoint surfaced in source, OpenAPI or runtime imports. `backend/app/api/v1/router.py:39–42` has a commented registry entry. `backend/ml/__init__.py:1–8` records decommissioning. Traced API, service, schema, model and UI calls. | The local triage/report tests exercise the active path, including report forbidden-field checks at `backend/tests/api/test_pre_consultation_report.py:226–242`. Source and local runtime cover this revision. Provider output quality remains unverified live. | Preserve an OpenAPI and response contract excluding patient-facing disease scores, diagnoses and differentials. |
| DIS-02 | MEDIUM · PARTIALLY_IMPLEMENTED | `backend/ml/training/train.py:125–224,420–470` uses Symptom2Disease, TF-IDF, logistic regression, calibration and joblib serialization. Tracked artifacts include the CSV, evaluation metrics, and `ml/archive/{inference.py.bak,symptom_classifier.joblib.bak,ddxplus_simulator.py.bak}`. Inspected filenames, training serialization and archived code without deserializing a pickle. `backend/requirements.txt:15–17` installs sklearn, joblib and pandas. `backend/Dockerfile:12–13,29–30` copies the build context. `backend/.dockerignore:24` excludes the archive but includes training assets and metrics by default. | No app imports of the research packages found by tracked source search. Image contents inferred from build instructions. No image build or training run. | Move training, datasets, historical outputs and ML dependencies to an isolated research build in a later phase. Retain archival attribution and keep serialized models out of the application image. Verify by comparing image and runtime imports. |
| DIS-03 | INFORMATIONAL · VERIFIED_WORKING | Active DDXPlus use is an evidence catalog. `backend/app/services/triage/evidence_provider.py:61–143,152–264` reads evidence definitions, language strings, values and relations; `gemini.py:476–532,817–825` maps symptom terminology. `backend/ml/archive/evaluation/inspect_conditions.py:7` reads condition data in an archived tool, and `audit_stage4b2.py:108–122,202–226` uses simulator diagnoses/posteriors offline. | The local provider loads 223 indexed file entries, with two additional application definitions available through a separate lookup registry. See [05](05_RAG_AND_LLM_AUDIT.md) and [07](07_TEST_AND_SECURITY_REPORT.md). No historical dataset was downloaded or executed. | Retain the evidence-only runtime surface and document the exact dataset revision and attribution. |
| DIS-04 | HIGH · PARTIALLY_IMPLEMENTED | Diagnostic language exists in prompt prohibitions, heuristic detectors and historical docs. `backend/app/services/llm/gemini.py:533–571,714–737,1445–1471` and `question_selector.py:237–259` constrain diagnostic assertions. Conversational question wording remains model-authored and uses heuristic validation. The clinician's consultation diagnosis is a separate field. | Fake-provider regression `backend/tests/unit/test_triage_orchestrator.py:471` checks one disease-inference sequence, and report tests check forbidden fields. General multilingual diagnostic leakage remains UNKNOWN. | Constrain patient-facing output to validated question intents and approved wording for high-risk or final responses. Keep clinician notes and educational content outside model authority. |

No active disease-prediction implementation was identified for migration. The active indirect package dependency is the deployment install/copy path described in DIS-02. The runtime evidence terminology and clinician-record fields have separate uses.
