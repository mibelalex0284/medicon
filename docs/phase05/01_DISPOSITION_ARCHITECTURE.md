# Authoritative disposition

Findings SAFE-01 through SAFE-04. Originally, provider ESCALATE could return emergency text while saving an outpatient specialty and a false emergency boolean. The baseline synthetic reproduction confirmed the mismatch.

The canonical decision is TriageSession.disposition. TriageSession.effective_disposition checks terminal state, assessment coherence, and durable ambiguity before outpatient routing. TriageSession.apply_disposition updates legacy workflow status. The assessment response serializer in triage_safety.py projects compatibility booleans and omits specialty for blocked dispositions. The conversational orchestrator and questionnaire service use the same disposition enum. Confirmed deterministic emergency has precedence. A model escalation is a human-review outcome. A stale written emergency cannot be cleared by model output.

Precedence is confirmed emergency, unresolved critical ambiguity or explicit human review, provider/processing failure, continued clarification or intake, ordinary stopping, then explicitly authorized outpatient care. The original scoring weights, urgency boundaries and configured turn cap remain. The minimum ordinary sufficiency check also applies to a model completion proposal. Unknown is distinct from resolved safety evidence.

Files include models/triage_session.py, schemas/triage.py, services/triage_safety.py, services/triage/{orchestrator,stopping_policy,question_selector}.py, services/triage_service.py and api/v1/triage.py. Session reads now include disposition and revision. Terminal responses expose a derived assessment when available. Alembic revision 24d87e5b981a maps persisted historical positive flags to emergency. Historical sessions with a decision or transcript and insufficient evidence of a canonical safe outcome are blocked for review. Legacy facts remain for downgrade and audit.

Verification uses the focused emergency, proposal, unknown/ambiguity, and questionnaire tests in [test results](08_TEST_RESULTS.md). Clinical sign/wording review and live-provider validation remain pending.
