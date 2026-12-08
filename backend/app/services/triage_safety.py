"""Triage safety-state persistence and compatibility guidance."""
import re
import uuid
from datetime import timezone

from app.models.triage_session import TriageDisposition
from app.schemas.patient_state import PatientState

EMERGENCY_GUIDANCE = (
    "Emergency warning signs were detected. Seek immediate emergency medical attention "
    "or proceed to the nearest emergency department."
)
HUMAN_REVIEW_GUIDANCE = (
    "This intake could not establish an appropriate outpatient pathway. "
    "Please contact a healthcare professional directly for review."
)

# These cues open clarification only. Emergency rules stay in TriageService.
CLARIFICATION_CUES = {
    "RED_FLAG_CHEST_PAIN_SEVERE": r"\bchest\b",
    "RED_FLAG_BREATHING_DIFFICULTY": r"\b(?:breath|breathing)\b",
    "RED_FLAG_SUDDEN_NEUROLOGICAL_DEFICIT": r"\b(?:weakness on one side|facial droop|slurred speech|numbness on one side)\b",
}

CLARIFICATION_QUESTIONS = {
    "RED_FLAG_CHEST_PAIN_SEVERE": "Are you experiencing chest pain or pressure in your chest now?",
    "RED_FLAG_BREATHING_DIFFICULTY": "Are you having significant difficulty breathing now?",
    "RED_FLAG_SUDDEN_NEUROLOGICAL_DEFICIT": "Are you experiencing sudden slurred speech, facial droop, or weakness on one side now?",
    "RED_FLAG_LOSS_OF_CONSCIOUSNESS": "Did you lose consciousness during this episode?",
    "RED_FLAG_SEVERE_BLEEDING": "Are you experiencing severe bleeding or coughing up blood now?",
    "RED_FLAG_ANAPHYLAXIS": "Are you experiencing swelling of your throat, lips, or tongue now?",
}

CONCEPT_CODES = {
    "RED_FLAG_CHEST_PAIN_SEVERE": "E_54_@_V_180",
    "RED_FLAG_BREATHING_DIFFICULTY": "E_66",
    "RED_FLAG_LOSS_OF_CONSCIOUSNESS": "E_159",
    "RED_FLAG_SEVERE_BLEEDING": "E_45",
}


def note_ambiguity(
    state: PatientState, code: str, source_message_id: str, text: str,
    *, kind: str = "AMBIGUOUS",
) -> None:
    existing = next(
        (item for item in state.critical_ambiguities if item["code"] == code and not item["resolved"]),
        None,
    )
    if existing:
        existing.update(last_updated_turn=state.conversation_turn)
        if kind == "CONTRADICTORY":
            existing.update(kind=kind)
        return
    cue = CLARIFICATION_CUES.get(code)
    match = re.search(cue, text, re.IGNORECASE) if cue else None
    state.critical_ambiguities.append({
        "id": str(uuid.uuid4()), "code": code, "evidence_id": CONCEPT_CODES.get(code),
        "source_message_id": source_message_id,
        "source_span": list(match.span()) if match else [0, len(text)],
        "kind": kind, "critical": True, "resolved": False,
        "created_turn": state.conversation_turn, "last_updated_turn": state.conversation_turn,
        "resolution_reason": None, "resolution_evidence": None,
        "decision": TriageDisposition.CLARIFICATION_REQUIRED.value,
    })


def resolve_ambiguity(state: PatientState, code: str, source_message_id: str, answer: str) -> None:
    for item in state.unresolved_critical:
        if item["code"] == code:
            item.update(
                resolved=True, last_updated_turn=state.conversation_turn,
                resolution_reason="explicit_answer_to_safety_question",
                resolution_evidence={"source_message_id": source_message_id, "span": [0, len(answer)]},
                decision=(TriageDisposition.EMERGENCY_ESCALATION.value if answer.strip().lower().strip(".!?") == "yes"
                          else TriageDisposition.IN_PROGRESS.value),
            )


def assessment_response(assessment, disposition, *, rationale=None):
    """Project compatibility fields from the authoritative disposition."""
    from app.schemas.triage import TriageAssessmentResponse

    outpatient = disposition == TriageDisposition.OUTPATIENT_NAVIGATION_ALLOWED
    emergency = disposition == TriageDisposition.EMERGENCY_ESCALATION
    return TriageAssessmentResponse(
        id=assessment.id, triage_session_id=assessment.triage_session_id,
        disposition=disposition, urgency=assessment.urgency, confidence=assessment.confidence,
        needs_escalation=not outpatient, red_flag_detected=emergency,
        red_flag_codes=assessment.red_flag_codes if emergency else [],
        recommended_specialty_id=assessment.recommended_specialty_id if outpatient else None,
        recommended_specialty_name=assessment.recommended_specialty_name if outpatient else None,
        rationale=assessment.rationale if rationale is None else rationale,
        guidance=EMERGENCY_GUIDANCE if emergency else (assessment.guidance if outpatient else HUMAN_REVIEW_GUIDANCE),
        assessed_at=(assessment.assessed_at.replace(tzinfo=timezone.utc)
                     if assessment.assessed_at.tzinfo is None else assessment.assessed_at),
    )
