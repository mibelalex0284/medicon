# Critical ambiguity and evidence provenance

Findings SAFE-02 and SAFE-06. The old raw-screen uncertainty flag was present in a turn response and lost when the next request reconstructed state. SOURCE/UNKNOWN could also be treated as a completed safety question.

The session now stores an ambiguity snapshot, and each committed patient turn stores that snapshot with evidence revisions. A record has a stable ID, critical code, optional concept ID, source ID and character span, decision, created/updated turn, and resolution metadata. A typed or scripted clarification updates a record only when its matching controlled prompt is answered explicitly. A duration correction or unrelated message leaves it open. A conflicting model result is recorded as contradictory instead of becoming present by item order. An ungrounded high-risk proposal triggers clarification or review. Hand-off wording communicates a need to contact care without implying a real referral.

The provider contract adds optional verbatim quote and temporality, plus AMBIGUOUS and CONTRADICTORY outputs. Extraction stores proposed versus accepted polarity, message IDs, validated literal offsets where available, and the provenance category. A literal source match does not establish semantic entailment. Historical evidence is kept in turn evidence rather than state treated as current. The questionnaire records unresolved critical uncertainty and can return human review without trying to reuse the conversation lane.

Changes are in schemas/patient_state.py, services/llm/{provider,gemini}.py, services/triage_safety.py, services/triage/{orchestrator,question_selector,stopping_policy}.py and services/triage_service.py. The safety threshold values were frozen before changes. Reviewers still need to evaluate conversational paraphrase, historical and third-party scope, nuanced corrections and non-English passages. Clinical phrase coverage remains limited to current English behavior and clarification cues. There is no clinical validation claim.

See [test results](08_TEST_RESULTS.md) for restart/replay, unrelated answers, contradiction, refusal, cap, and provider-failure checks.
