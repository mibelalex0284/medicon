from datetime import datetime, timezone
import re
from typing import Dict, List, Optional, Tuple
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    InvalidStateTransitionError,
    NotFoundError,
)
from app.models.specialty import Specialty
from app.models.triage_answer import TriageAnswer
from app.models.triage_assessment import TriageAssessment, TriageUrgency
from app.models.triage_question import TriageQuestion
from app.models.triage_session import TriageDisposition, TriageSession, TriageSessionStatus
from app.repositories.patient_repository import patient_repo
from app.repositories.specialty_repository import specialty_repo
from app.repositories.triage_repository import triage_repo
from app.schemas.patient_state import PatientState
from app.services.triage_safety import CLARIFICATION_CUES, note_ambiguity
from app.schemas.triage import (
    TriageAnswerCreate,
    TriageSessionConfirm,
    TriageSessionCreate,
)


class TriageService:
    # Configurable confidence threshold for uncertainty escalation
    CONFIDENCE_THRESHOLD: float = 0.60

    # Deterministic red flag keyword patterns
    RED_FLAG_PATTERNS = {
        "RED_FLAG_CHEST_PAIN_SEVERE": [
            r"chest\s+pain",
            r"crushing\s+chest",
            r"heart\s+attack",
            r"pressure\s+in\s+chest",
        ],
        "RED_FLAG_BREATHING_DIFFICULTY": [
            r"can['’]?t\s+breathe",
            r"difficulty\s+breathing",
            r"shortness\s+of\s+breath",
            r"gasping",
            r"struggling\s+to\s+breathe",
            r"catch\s+(?:my\s+|one['’]?s\s+|their\s+)?breath",
            r"respiratory\s+distress",
        ],
        "RED_FLAG_LOSS_OF_CONSCIOUSNESS": [
            r"loss\s+of\s+consciousness",
            r"passed\s+out",
            r"fainted",
            r"blacked\s+out",
            r"unresponsive",
        ],
        "RED_FLAG_SEVERE_BLEEDING": [
            r"severe\s+bleeding",
            r"uncontrolled\s+bleeding",
            r"gushing\s+blood",
            r"coughing\s+up\s+blood",
        ],
        "RED_FLAG_SUDDEN_NEUROLOGICAL_DEFICIT": [
            r"facial\s+droop",
            r"slurred\s+speech",
            r"stroke",
            r"sudden\s+weakness\s+on\s+one\s+side",
            r"numbness\s+one\s+side",
        ],
        "RED_FLAG_ANAPHYLAXIS": [
            r"throat\s+swelling",
            r"lips\s+swelling",
            r"anaphylaxis",
            r"swollen\s+tongue",
        ],
    }

    # Mapping from red-flag questions to codes
    QUESTION_RED_FLAG_MAP = {
        "TQ_CHEST_PAIN_SEVERITY": "RED_FLAG_CHEST_PAIN_SEVERE",
        "TQ_BREATHING_DIFFICULTY": "RED_FLAG_BREATHING_DIFFICULTY",
        "TQ_CONSCIOUSNESS_FAINTING": "RED_FLAG_LOSS_OF_CONSCIOUSNESS",
        "TQ_BLEEDING_SEVERE": "RED_FLAG_SEVERE_BLEEDING",
        "TQ_NEURO_SUDDEN_DEFICIT": "RED_FLAG_SUDDEN_NEUROLOGICAL_DEFICIT",
        "TQ_ALLERGIC_ANAPHYLAXIS": "RED_FLAG_ANAPHYLAXIS",
    }

    @staticmethod
    def create_session(
        db: Session, obj_in: TriageSessionCreate, *, actor_auth_user_id: str
    ) -> TriageSession:
        patient = patient_repo.get_by_auth_user_id(db, actor_auth_user_id)
        if not patient:
            raise NotFoundError(
                message="Patient profile not found for authenticated user",
                code="PATIENT_NOT_FOUND",
            )

        triage_repo.ensure_default_questions(db)

        session = TriageSession(
            patient_id=patient.id,
            original_input=obj_in.original_input.strip(),
            confirmed_input=obj_in.original_input.strip(),
            language=obj_in.language,
            status=TriageSessionStatus.IN_PROGRESS,
        )
        db.add(session)
        TriageService._commit(db)
        db.refresh(session)
        return session

    @staticmethod
    def get_session(db: Session, session_id: str) -> TriageSession:
        session = triage_repo.get_session(db, session_id)
        if not session:
            raise NotFoundError(
                message=f"Triage session with id '{session_id}' not found",
                code="TRIAGE_SESSION_NOT_FOUND",
            )
        return session

    @staticmethod
    def confirm_input(
        db: Session, session_id: str, obj_in: TriageSessionConfirm, *, actor_auth_user_id: str
    ) -> TriageSession:
        session = TriageService.get_session(db, session_id)
        TriageService._assert_patient_ownership(db, session, actor_auth_user_id)

        if session.status != TriageSessionStatus.IN_PROGRESS:
            raise InvalidStateTransitionError(
                message="Cannot modify input for a completed or escalated session",
                code="SESSION_NOT_IN_PROGRESS",
            )

        TriageService._require_questionnaire(session)
        session.confirmed_input = obj_in.confirmed_input.strip()
        db.add(session)
        TriageService._commit(db)
        db.refresh(session)
        return session

    @staticmethod
    def get_next_question(
        db: Session, session_id: str, *, actor_auth_user_id: str
    ) -> Optional[TriageQuestion]:
        session = TriageService.get_session(db, session_id)
        TriageService._assert_patient_ownership(db, session, actor_auth_user_id)

        if session.status != TriageSessionStatus.IN_PROGRESS:
            return None

        return triage_repo.get_next_question(db, session_id)

    @staticmethod
    def answer_question(
        db: Session, session_id: str, obj_in: TriageAnswerCreate, *, actor_auth_user_id: str
    ) -> TriageAnswer:
        session = TriageService.get_session(db, session_id)
        TriageService._assert_patient_ownership(db, session, actor_auth_user_id)

        if session.status != TriageSessionStatus.IN_PROGRESS:
            raise InvalidStateTransitionError(
                message="Cannot record answers for a completed or escalated session",
                code="SESSION_NOT_IN_PROGRESS",
            )

        TriageService._require_questionnaire(session)

        # Validate question exists
        question = triage_repo.get_question_by_id(db, obj_in.question_id)
        if not question:
            raise NotFoundError(
                message=f"Question with id '{obj_in.question_id}' not found in question bank",
                code="QUESTION_NOT_FOUND",
            )

        session.revision += 1
        answer = triage_repo.add_answer(
            db,
            session_id=session_id,
            question_id=obj_in.question_id,
            answer_value=obj_in.answer_value,
            commit=False,
        )
        TriageService._commit(db)
        db.refresh(answer)
        return answer

    @staticmethod
    def assess_session(
        db: Session, session_id: str, *, actor_auth_user_id: str
    ) -> TriageAssessment:
        session = TriageService.get_session(db, session_id)
        TriageService._assert_patient_ownership(db, session, actor_auth_user_id)

        if session.assessment:
            return session.assessment
        TriageService._require_questionnaire(session)
        if session.effective_disposition != TriageDisposition.IN_PROGRESS:
            raise ConflictError(message="This triage session cannot be reassessed through the questionnaire.", code="TRIAGE_NAVIGATION_BLOCKED")

        now = datetime.now(timezone.utc)
        answers = triage_repo.get_session_answers(db, session_id)
        input_text = (session.confirmed_input or session.original_input).lower()

        # Step 1: Deterministic Red-Flag Screening
        red_flags_fired, uncertain = TriageService._screen_red_flags_detailed(input_text, answers)
        critical = set(uncertain)
        for code, cue in CLARIFICATION_CUES.items():
            if re.search(cue, input_text) and not re.search(r"\b(?:no|not|without|denies)\b[^.!?]{0,25}" + cue, input_text):
                critical.add(code)
        if critical and not red_flags_fired:
            state = PatientState(
                session_id=session.id, patient_id=session.patient_id,
                chief_complaint=input_text, conversation_turn=0,
            )
            for code in sorted(critical):
                note_ambiguity(state, code, session.id, input_text)
                state.critical_ambiguities[-1]["source_field"] = "confirmed_input"
                state.critical_ambiguities[-1]["decision"] = TriageDisposition.HUMAN_REVIEW_REQUIRED.value
            session.critical_ambiguities = state.critical_ambiguities

        if red_flags_fired:
            urgency, confidence = TriageUrgency.HIGH, 1.0
            needs_escalation = True
            rationale = (
                f"Emergency red-flag indicators detected: [{', '.join(red_flags_fired)}]. "
                "Immediate medical escalation is required."
            )
        else:
            urgency, confidence, rationale = TriageService._calculate_urgency_and_confidence(input_text, answers)
            needs_escalation = confidence < TriageService.CONFIDENCE_THRESHOLD

        recommended_specialty = None
        if red_flags_fired:
            disposition = TriageDisposition.EMERGENCY_ESCALATION
        else:
            if not (needs_escalation or critical):
                recommended_specialty = TriageService._determine_specialty(db, input_text, answers)
            disposition = (TriageDisposition.OUTPATIENT_NAVIGATION_ALLOWED if recommended_specialty
                           else TriageDisposition.HUMAN_REVIEW_REQUIRED)
        session.apply_disposition(disposition)

        assessment = TriageAssessment(
            triage_session_id=session.id,
            urgency=urgency,
            confidence=round(confidence, 2),
            needs_escalation=disposition != TriageDisposition.OUTPATIENT_NAVIGATION_ALLOWED,
            red_flag_detected=bool(red_flags_fired),
            recommended_specialty_id=recommended_specialty.id if recommended_specialty else None,
            rationale=rationale,
            assessed_at=now,
        )
        assessment.red_flag_codes = red_flags_fired

        db.add(assessment)
        db.add(session)
        TriageService._commit(db)
        db.refresh(assessment)
        return assessment

    @staticmethod
    def _require_questionnaire(session: TriageSession) -> None:
        if session.messages:
            raise ConflictError(
                message="Continue this intake in its existing conversation.",
                code="TRIAGE_CONVERSATION_ACTIVE",
            )

    @staticmethod
    def _commit(db: Session) -> None:
        try:
            db.commit()
        except StaleDataError:
            db.rollback()
            raise ConflictError(message="Triage changed. Refresh before retrying.", code="TRIAGE_REVISION_CONFLICT") from None

    @classmethod
    def _screen_red_flags_detailed(
        cls, input_text: str, answers: Optional[List[TriageAnswer]] = None
    ) -> Tuple[List[str], List[str]]:
        """Runs strictly deterministic rules on free text and structured question answers.

        Returns:
            Tuple[List[str], List[str]]: (affirmative_red_flags, uncertain_red_flags)
        """
        affirmative_flags: List[str] = []
        uncertain_flags: List[str] = []

        # Split text into clauses on punctuation and contrastive conjunctions
        # e.g., "I have chest pain, but I don't have breathing difficulty"
        clause_delimiters = r"[.!?;:]|\b(?:but|however|although|though|except|whereas|yet|while)\b"

        # Explicit uncertainty patterns preceding the symptom in the same clause
        UNCERTAINTY_PATTERNS = [
            r"\b(?:not\s+sure|not\s+certain|unsure|uncertain|hard\s+to\s+say|don['’]?t\s+know)\s+(?:if|whether|about)?\b",
            r"\b(?:wondering\s+if|wondering\s+whether|possibly|maybe|might\s+have|could\s+have)\b",
        ]

        # Multi-word negation patterns preceding the symptom in the same clause
        NEGATION_PREFIX_PATTERNS = [
            r"\b(?:no|not|none|never|without|denies|denying|ruled\s+out|free\s+of|negative\s+for)\b",
            r"\bdon['’]?t\s+(?:have|feel|experience|suffer|notice)\b",
            r"\bdo\s+not\s+(?:have|feel|experience|suffer|notice)\b",
            r"\bdoesn['’]?t\s+(?:have|feel|experience|suffer|notice)\b",
            r"\bdoes\s+not\s+(?:have|feel|experience|suffer|notice)\b",
            r"\bdidn['’]?t\s+(?:have|feel|experience|suffer|notice)\b",
            r"\bdid\s+not\s+(?:have|feel|experience|suffer|notice)\b",
            r"\bhaven['’]?t\s+(?:had|experienced|felt|noticed)\b",
            r"\bhave\s+not\s+(?:had|experienced|felt|noticed)\b",
            r"\bhasn['’]?t\s+(?:had|experienced|felt|noticed)\b",
            r"\bhas\s+not\s+(?:had|experienced|felt|noticed)\b",
        ]

        # Post-symptom negation indicators (e.g., "chest pain: none", "chest pain is absent")
        # Explicitly preserves symptom progression statements like "chest pain has not improved"
        POST_NEGATION_PATTERNS = [
            r"^\s*[:=-]?\s*(?:none|negative|absent|ruled\s+out|zero)\b",
            r"^\s+(?:is|was)\s+(?:absent|ruled\s+out|negative)\b",
        ]

        clauses = re.split(clause_delimiters, input_text or "", flags=re.IGNORECASE)

        for clause in clauses:
            clause_str = clause.strip()
            if not clause_str:
                continue

            for code, patterns in cls.RED_FLAG_PATTERNS.items():
                for pat in patterns:
                    for match in re.finditer(pat, clause_str, flags=re.IGNORECASE):
                        start, end = match.start(), match.end()
                        prefix = clause_str[:start].strip()
                        suffix = clause_str[end:].strip()

                        # 1. Check if prefix contains explicit clinical uncertainty
                        is_uncertain = False
                        for unc_pat in UNCERTAINTY_PATTERNS:
                            if re.search(unc_pat, prefix, re.IGNORECASE):
                                is_uncertain = True
                                break
                        if is_uncertain:
                            if code not in uncertain_flags and code not in affirmative_flags:
                                uncertain_flags.append(code)
                            continue

                        # 2. Check if prefix contains explicit negation within 6 words
                        is_negated = False
                        for neg_pat in NEGATION_PREFIX_PATTERNS:
                            neg_matches = list(re.finditer(neg_pat, prefix, re.IGNORECASE))
                            if neg_matches:
                                last_neg = neg_matches[-1]
                                intervening = prefix[last_neg.end():].strip()
                                words = intervening.split()
                                if len(words) <= 6:
                                    is_negated = True
                                    break

                        # 3. Check suffix for post-symptom negation ("chest pain: none")
                        if not is_negated:
                            for post_pat in POST_NEGATION_PATTERNS:
                                if re.search(post_pat, suffix, re.IGNORECASE):
                                    is_negated = True
                                    break

                        if is_negated:
                            continue

                        # If not negated and not uncertain, it is affirmative
                        if code not in affirmative_flags:
                            affirmative_flags.append(code)
                        # If previously recorded as uncertain in another clause, affirmative supersedes
                        if code in uncertain_flags:
                            uncertain_flags.remove(code)
                        break

        # 2. Screen answers to controlled questions
        if answers:
            for ans in answers:
                if not ans.question:
                    continue
                q_code = ans.question.code
                ans_val = ans.answer_value.strip().upper()

                if ans_val == "YES" and q_code in cls.QUESTION_RED_FLAG_MAP:
                    flag_code = cls.QUESTION_RED_FLAG_MAP[q_code]
                    if flag_code not in affirmative_flags:
                        affirmative_flags.append(flag_code)
                    if flag_code in uncertain_flags:
                        uncertain_flags.remove(flag_code)
                elif ans_val == "UNKNOWN" and q_code in cls.QUESTION_RED_FLAG_MAP:
                    flag_code = cls.QUESTION_RED_FLAG_MAP[q_code]
                    if flag_code not in affirmative_flags and flag_code not in uncertain_flags:
                        uncertain_flags.append(flag_code)

        return affirmative_flags, uncertain_flags

    @classmethod
    def _screen_red_flags(
        cls, input_text: str, answers: Optional[List[TriageAnswer]] = None
    ) -> List[str]:
        """Runs strictly deterministic rules on free text and structured question answers.

        Returns only confirmed affirmative red flags for backward compatibility.
        """
        affirmative_flags, _ = cls._screen_red_flags_detailed(input_text, answers)
        return affirmative_flags

    @classmethod
    def _calculate_urgency_and_confidence(
        cls, input_text: str, answers: List[TriageAnswer]
    ) -> Tuple[TriageUrgency, float, str]:
        """Calculates urgency score and confidence without generative LLM hallucination."""
        score = 0
        total_answers = len(answers)
        unknown_answers = sum(1 for a in answers if a.answer_value.strip().upper() == "UNKNOWN")

        # Keywords in input indicating moderate/high urgency
        if any(w in input_text for w in ["fever", "pain", "swelling", "vomiting", "dizziness"]):
            score += 2
        if any(w in input_text for w in ["severe", "intense", "worsening", "unbearable"]):
            score += 3

        # Add score from answers
        for ans in answers:
            val = ans.answer_value.strip().upper()
            if val == "YES":
                if ans.question and ans.question.category in ["CARDIO", "RESPIRATORY"]:
                    score += 3
                else:
                    score += 1

        # Determine Urgency
        if score >= 5:
            urgency = TriageUrgency.HIGH
            rationale = "Multiple prominent symptoms and risk factors present elevated clinical urgency."
        elif score >= 2:
            urgency = TriageUrgency.MODERATE
            rationale = "Presenting symptoms indicate moderate clinical urgency requiring timely outpatient evaluation."
        else:
            urgency = TriageUrgency.LOW
            rationale = "Symptoms indicate standard outpatient presentation suitable for routine scheduling."

        # Confidence: baseline 0.90, discounted if many questions are UNKNOWN or few answered
        if total_answers == 0:
            confidence = 0.50  # Low confidence when no controlled questions answered
        else:
            unknown_ratio = unknown_answers / total_answers
            confidence = max(0.30, 0.95 - (unknown_ratio * 0.50))

        return urgency, confidence, rationale

    @classmethod
    def _determine_specialty(
        cls, db: Session, input_text: str, answers: List[TriageAnswer]
    ) -> Optional[Specialty]:
        """Maps presentation to an existing Specialty entity. Falls back to General Medicine."""
        # 1. Check answers
        for ans in answers:
            if not ans.question:
                continue
            cat = ans.question.category
            if cat == "DERM" and ans.answer_value.strip().upper() == "YES":
                spec = specialty_repo.get_by_code(db, "DERM") or specialty_repo.get_by_name(db, "Dermatology")
                if spec:
                    return spec
            elif cat == "ENT" and ans.answer_value.strip().upper() == "YES":
                spec = specialty_repo.get_by_code(db, "ENT") or specialty_repo.get_by_name(db, "ENT")
                if spec:
                    return spec
            elif cat == "ORTHO" and ans.answer_value.strip().upper() == "YES":
                spec = specialty_repo.get_by_code(db, "ORTHO") or specialty_repo.get_by_name(db, "Orthopedics")
                if spec:
                    return spec

        # 2. Check input keywords
        if any(w in input_text for w in ["rash", "skin", "mole", "acne", "eczema"]):
            spec = specialty_repo.get_by_code(db, "DERM") or specialty_repo.get_by_name(db, "Dermatology")
            if spec:
                return spec
        if any(w in input_text for w in ["ear", "throat", "sinus", "nasal", "tonsil"]):
            spec = specialty_repo.get_by_code(db, "ENT") or specialty_repo.get_by_name(db, "ENT")
            if spec:
                return spec
        if any(w in input_text for w in ["bone", "joint", "knee", "back", "ankle", "sprain", "fracture"]):
            spec = specialty_repo.get_by_code(db, "ORTHO") or specialty_repo.get_by_name(db, "Orthopedics")
            if spec:
                return spec
        if any(w in input_text for w in ["heart", "cardio", "palpitations"]):
            spec = specialty_repo.get_by_code(db, "CARDIO") or specialty_repo.get_by_name(db, "Cardiology")
            if spec:
                return spec

        # 3. Fallback: General Medicine
        gen_med = (
            specialty_repo.get_by_code(db, "GEN-MED")
            or specialty_repo.get_by_name(db, "General Medicine")
            or db.query(Specialty).filter(Specialty.is_active.is_(True)).first()
        )
        return gen_med

    @staticmethod
    def _assert_patient_ownership(
        db: Session, session: TriageSession, actor_auth_user_id: str
    ) -> None:
        patient = patient_repo.get(db, session.patient_id)
        if not patient or patient.profile.auth_user_id != actor_auth_user_id:
            raise ForbiddenError(
                message="Access forbidden: you cannot access another patient's triage session",
                code="FORBIDDEN_TRIAGE_ACCESS",
            )


triage_service = TriageService()
