import hashlib
import json
from copy import deepcopy
from uuid import uuid4
import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from app.core.exceptions import (
    ConflictError,
    TriageLLMUnavailableError,
    InvalidStateTransitionError,
    NotFoundError,
)
from app.models.specialty import Specialty
from app.models.triage_assessment import TriageAssessment, TriageUrgency
from app.models.triage_message import TriageMessage, TriageTurnReceipt
from app.models.triage_session import TriageDisposition, TriageSession
from app.repositories.patient_repository import patient_repo
from app.repositories.specialty_repository import specialty_repo
from app.repositories.triage_repository import triage_repo
from app.schemas.patient_state import PatientState
from app.schemas.triage import (
    PreConsultationReportResponse,
    SelectedQuestionSummary,
    TriageConversationalTurnResponse,
)
from app.services.llm import get_llm_provider
from app.services.llm.gemini import CONTROLLED_EVIDENCE_MAP
from app.services.llm.provider import (
    EvidenceStatus,
    ExtractedEvidenceItem,
    ExtractedEvidenceResult,
    LLMProvider,
)
from app.services.triage.evidence_provider import DDXPlusEvidenceProvider, ddxplus_provider
from app.services.triage.question_selector import (
    InformationCompletenessQuestionSelector,
    question_selector as default_question_selector,
)
from app.services.triage.stopping_policy import (
    TriageStoppingPolicy,
    stopping_policy as default_stopping_policy,
)
from app.services.triage_safety import (
    CLARIFICATION_CUES,
    CLARIFICATION_QUESTIONS,
    EMERGENCY_GUIDANCE,
    HUMAN_REVIEW_GUIDANCE,
    assessment_response,
    note_ambiguity,
    resolve_ambiguity,
)
from app.services.triage_service import TriageService

logger = logging.getLogger(__name__)


class ConversationalTriageOrchestrator:
    """Orchestrates adaptive multi-turn clinical triage interactions.

    Maintains safe hard gates:
    - Free-text & structured red-flag safety screening executes deterministically.
    - LLM (Gemini) is strictly an NLP extraction and question phrasing layer.
    - Questions are strictly chosen from the approved clinical evidence ontology.
    - Conversational triage fails safely with explicit 503 if Gemini is unavailable.
    - Does NOT predict, rank, or diagnose diseases. Focuses purely on structured clinical intake.
    """

    # Critical evidence codes that immediately trip red-flag escalation
    # VERIFIED against release_evidences.json:
    # E_66: "Are you experiencing shortness of breath or difficulty breathing in a significant way?"
    # E_159: "Did you lose consciousness?"
    # E_54_@_V_180: Severe / crushing chest pain characterization
    EMERGENCY_EVIDENCE_CODES = {
        "E_54_@_V_180": "RED_FLAG_CHEST_PAIN_SEVERE",
        "E_66": "RED_FLAG_BREATHING_DIFFICULTY",
        "E_159": "RED_FLAG_LOSS_OF_CONSCIOUSNESS",
        "E_45": "RED_FLAG_SEVERE_BLEEDING",
    }

    def __init__(
        self,
        db: Session,
        llm_provider: Optional[LLMProvider] = None,
        evidence_provider: Optional[DDXPlusEvidenceProvider] = None,
        question_selector: Optional[InformationCompletenessQuestionSelector] = None,
        stopping_policy: Optional[TriageStoppingPolicy] = None,
    ):
        self.db = db
        self.llm_provider = llm_provider or get_llm_provider()
        self.evidence_provider = evidence_provider or ddxplus_provider
        if question_selector is not None:
            self.question_selector = question_selector
        else:
            self.question_selector = InformationCompletenessQuestionSelector(
                llm_provider=self.llm_provider,
                evidence_provider=self.evidence_provider,
            )
        self.stopping_policy = stopping_policy or default_stopping_policy

    @property
    def llm(self) -> LLMProvider:
        return self.llm_provider

    @llm.setter
    def llm(self, provider: LLMProvider) -> None:
        self.llm_provider = provider
        if hasattr(self, "question_selector") and self.question_selector:
            self.question_selector.llm_provider = provider

    def process_patient_turn(
        self, session_id: str, patient_message_text: str, actor_auth_user_id: str,
        request_id: Optional[str] = None,
    ) -> TriageConversationalTurnResponse:
        request_id = request_id or str(uuid4())
        payload_hash = hashlib.sha256(patient_message_text.encode("utf-8")).hexdigest()
        raw_flags, uncertain = TriageService._screen_red_flags_detailed(patient_message_text, [])
        response = None
        for attempt in range(2):
            try:
                session = TriageService.get_session(self.db, session_id)
                TriageService._assert_patient_ownership(self.db, session, actor_auth_user_id)
                receipt = self.db.get(TriageTurnReceipt, (session_id, request_id))
                if receipt:
                    return self._replay_turn(session, receipt, payload_hash)
                if session.effective_disposition not in (
                    TriageDisposition.IN_PROGRESS, TriageDisposition.CLARIFICATION_REQUIRED,
                ) and not (raw_flags and session.effective_disposition != TriageDisposition.EMERGENCY_ESCALATION):
                    raise InvalidStateTransitionError(
                        message="This triage session has ended", code="SESSION_NOT_IN_PROGRESS",
                    )
                history = triage_repo.get_session_messages(self.db, session_id)
                turn_count = max((m.turn_index for m in history), default=0) + 1
                state = self._reconstruct_patient_state(session, history, turn_count)
                response = self._evaluate_turn(
                    session, state, history, patient_message_text, str(uuid4()), raw_flags, uncertain,
                )
                session.revision += 1
                response.revision = session.revision
                stored = response.model_dump(
                    mode="json", exclude={"patient_message", "assistant_message", "extracted_evidences", "assessment"},
                )
                self.db.add(TriageTurnReceipt(
                    session_id=session_id, request_id=request_id, turn_index=turn_count,
                    revision=session.revision, payload_hash=payload_hash, response=stored,
                ))
                self.db.commit()
                return response
            except (StaleDataError, IntegrityError):
                self.db.rollback()
                if attempt == 0:
                    receipt = self.db.get(TriageTurnReceipt, (session_id, request_id))
                    if receipt or raw_flags:
                        continue
                if raw_flags or (response and response.disposition == TriageDisposition.EMERGENCY_ESCALATION):
                    self._block_after_unsaved_emergency(session_id, actor_auth_user_id)
                    return self._unsaved_turn(session_id, patient_message_text, emergency=True)
                raise ConflictError(
                    message="Triage changed while this turn was processing. Refresh before retrying.",
                    code="TRIAGE_REVISION_CONFLICT",
                ) from None
            except SQLAlchemyError:
                self.db.rollback()
                emergency = bool(raw_flags or (response and response.disposition == TriageDisposition.EMERGENCY_ESCALATION))
                if emergency:
                    self._block_after_unsaved_emergency(session_id, actor_auth_user_id)
                return self._unsaved_turn(session_id, patient_message_text, emergency=emergency)
        raise ConflictError(code="TRIAGE_REVISION_CONFLICT")

    def _unsaved_turn(self, session_id: str, text: str, *, emergency: bool) -> TriageConversationalTurnResponse:
        return TriageConversationalTurnResponse(
            session_id=session_id, conversation_turn=0, is_complete=True, persisted=False,
            disposition=(TriageDisposition.EMERGENCY_ESCALATION if emergency
                         else TriageDisposition.HUMAN_REVIEW_REQUIRED),
            stop_reason="PERSISTENCE_UNAVAILABLE",
            patient_message=text,
            assistant_message=EMERGENCY_GUIDANCE if emergency else HUMAN_REVIEW_GUIDANCE,
        )

    def _block_after_unsaved_emergency(self, session_id: str, actor: str) -> None:
        try:
            session = TriageService.get_session(self.db, session_id)
            TriageService._assert_patient_ownership(self.db, session, actor)
            session.apply_disposition(TriageDisposition.EMERGENCY_ESCALATION)
            if session.assessment:
                session.assessment.needs_escalation = True
                session.assessment.red_flag_detected = True
                session.assessment.recommended_specialty = None
            self.db.commit()
        except (SQLAlchemyError, NotFoundError):
            self.db.rollback()

    def _replay_turn(self, session: TriageSession, receipt: TriageTurnReceipt, payload_hash: str):
        if receipt.payload_hash != payload_hash:
            raise ConflictError(message="This request ID was already used with different text.", code="TURN_ID_REUSED")
        if receipt.revision != session.revision:
            raise ConflictError(message="Triage has changed since this turn. Refresh the session.", code="TRIAGE_REVISION_CONFLICT")
        messages = self.db.query(TriageMessage).filter_by(
            session_id=session.id, turn_index=receipt.turn_index,
        ).all()
        by_sender = {item.sender: item for item in messages}
        patient = by_sender["patient"]
        payload = json.loads(patient.extracted_evidence or "{}")
        return TriageConversationalTurnResponse(
            **receipt.response, patient_message=patient.content,
            assistant_message=by_sender["assistant"].content,
            extracted_evidences=payload.get("items", []),
            assessment=assessment_response(session.assessment, session.effective_disposition) if session.assessment else None,
        )

    def _evaluate_turn(self, session, state, history, text, message_id, raw_flags, uncertain):
        active = next((m for m in reversed(history) if m.sender == "assistant"), None)
        try:
            active_meta = json.loads(active.extracted_evidence or "{}") if active else {}
        except (ValueError, TypeError):
            active_meta = {}
        if not isinstance(active_meta, dict):
            active_meta = {}
        safety_code = active_meta.get("clarification_code")
        short_reply = text.strip().lower().strip(".!?")
        if raw_flags:
            return self._emergency(session, state, text, message_id, raw_flags, [])
        if safety_code and short_reply in {"yes", "no"} and any(
            item["code"] == safety_code for item in state.unresolved_critical
        ):
            resolve_ambiguity(state, safety_code, message_id, text)
            if short_reply == "yes":
                return self._emergency(session, state, text, message_id, [safety_code], [])

        initial_text = session.confirmed_input or session.original_input
        if not history and initial_text != text:
            initial_flags, initial_uncertain = TriageService._screen_red_flags_detailed(initial_text, [])
            if initial_flags:
                return self._emergency(session, state, text, message_id, initial_flags, [])
            for code in self._clarification_codes(initial_text, initial_uncertain):
                note_ambiguity(state, code, session.id, initial_text)
                state.critical_ambiguities[-1]["source_field"] = "initial_input"
        for code in self._clarification_codes(text, uncertain):
            note_ambiguity(state, code, message_id, text)

        context = {
            "chief_complaint": state.chief_complaint,
            "known_present": list(state.known_present_evidence.keys()),
            "known_absent": state.known_absent_evidence,
            "active_question_text": active.content if active else None,
            "active_evidence_id": active_meta.get("selected_evidence_id"),
            "session_id": session.id,
            "turn_index": state.conversation_turn,
        }
        if not self.evidence_provider.is_loaded:
            return self._finalize_session(session, state, text, state.conversation_turn,
                                          "EVIDENCE_UNAVAILABLE", True, [], message_id=message_id)
        direct = self._try_deterministic_answer_extraction(text, context)
        try:
            extracted = direct or self._extract_evidence(text, context)
            if not isinstance(extracted, ExtractedEvidenceResult):
                extracted = ExtractedEvidenceResult.model_validate(extracted)
        except Exception as exc:
            if not state.unresolved_critical:
                if isinstance(exc, TriageLLMUnavailableError):
                    raise
                raise TriageLLMUnavailableError(message=HUMAN_REVIEW_GUIDANCE) from None
            return self._finalize_session(session, state, text, state.conversation_turn,
                                          "EVIDENCE_UNAVAILABLE", True, [], message_id=message_id)

        items = self._record_extraction(state, text, message_id, extracted, direct is not None)
        post_flags = self._screen_post_extraction_flags(state)
        if post_flags:
            return self._emergency(session, state, text, message_id, post_flags, items)
        state.completeness_score = self.question_selector.compute_completeness_score(state)
        if state.unresolved_critical and re.fullmatch(
            r"(?:stop|stop asking|no more questions|i don't want to answer|just find me a doctor)[.!]?",
            text.strip(), re.IGNORECASE,
        ):
            state.declined_to_continue = True
        stop, reason, review = self.stopping_policy.should_stop_pre_question(state)
        if stop:
            return self._finalize_session(session, state, text, state.conversation_turn,
                                          str(reason), review, items, message_id=message_id)

        if state.unresolved_critical:
            code = state.unresolved_critical[0]["code"]
            question = CLARIFICATION_QUESTIONS[code]
            session.apply_disposition(TriageDisposition.CLARIFICATION_REQUIRED)
            self._stage_turn(session, state, text, question, message_id, items, {"clarification_code": code})
            return self._turn_response(session, state, text, question, items)

        selector_context = {
            "latest_message": text,
            "past_question_texts": [msg.content for msg in history if msg.sender == "assistant"],
            "conversation_history": [
                {"sender": msg.sender, "content": msg.content} for msg in history
            ] + [{"sender": "patient", "content": text}],
        }
        try:
            question, proposal, _ = self.question_selector.select_next_adaptive_question(state, selector_context)
        except TriageLLMUnavailableError:
            raise
        except Exception:
            raise TriageLLMUnavailableError(message=HUMAN_REVIEW_GUIDANCE) from None
        stop, reason, review = self.stopping_policy.should_stop(state, question, proposal)
        if stop or question is None:
            return self._finalize_session(session, state, text, state.conversation_turn,
                                          str(reason), review, items, message_id=message_id)

        session.apply_disposition(TriageDisposition.IN_PROGRESS)
        self._stage_turn(session, state, text, question.question_text, message_id, items, {
            "selected_evidence_id": question.evidence_id, "intent": question.intent,
            "target_information": question.target_information, "reason": question.reason,
        })
        response = self._turn_response(session, state, text, question.question_text, items)
        response.selected_question = SelectedQuestionSummary(
            evidence_id=question.evidence_id, question_text=question.question_text,
            data_type=question.data_type, possible_values=question.possible_values,
            category=question.category, is_antecedent=question.is_antecedent,
            expected_information_gain=question.expected_information_gain,
        )
        return response

    def _clarification_codes(self, text, uncertain):
        codes = set(uncertain)
        for code, cue in CLARIFICATION_CUES.items():
            match = re.search(cue, text, re.IGNORECASE)
            if match and not self._is_keyword_negated_in_text(text, match.group()):
                codes.add(code)
        return sorted(codes)

    def _record_extraction(self, state, text, message_id, extracted, deterministic):
        items = []
        critical_statuses = {}
        for item in extracted.items:
            code = item.evidence_code
            critical = self.EMERGENCY_EVIDENCE_CODES.get(code) or self.EMERGENCY_EVIDENCE_CODES.get(code.split("_@_")[0])
            if critical:
                critical_statuses.setdefault(critical, set()).add(item.status)
        for item in extracted.items:
            code = item.evidence_code
            valid, _ = self.evidence_provider.validate_evidence(code, item.value)
            if not valid:
                continue
            critical = self.EMERGENCY_EVIDENCE_CODES.get(code) or self.EMERGENCY_EVIDENCE_CODES.get(code.split("_@_")[0])
            status = item.status.value
            quote = item.source_quote
            offset = text.find(quote) if quote else -1
            source_span = [offset, offset + len(quote)] if offset >= 0 else None
            historical = item.temporality == "HISTORICAL"
            if critical and (
                len(critical_statuses[critical]) > 1
                or item.status in (EvidenceStatus.UNKNOWN, EvidenceStatus.AMBIGUOUS, EvidenceStatus.CONTRADICTORY)
                or (item.status == EvidenceStatus.PRESENT and not deterministic)
            ):
                kind = "CONTRADICTORY" if len(critical_statuses[critical]) > 1 or status == "CONTRADICTORY" else "AMBIGUOUS"
                if not historical or kind == "CONTRADICTORY":
                    note_ambiguity(state, critical, message_id, text, kind=kind)
                status = kind
            if status == "ABSENT" and not (deterministic or self._supported_absence(text, code)):
                status = "UNKNOWN"
            provenance = "CONTROLLED_ANSWER" if deterministic else (
                "SOURCE_SPAN" if source_span else "MODEL_PROPOSED"
            )
            record = {
                "evidence_code": code, "status": status, "value": item.value,
                "proposed_status": item.status.value,
                "confidence": item.confidence, "source_message_id": message_id,
                "source_span": source_span, "temporality": item.temporality,
                "provenance": provenance,
            }
            items.append(record)
            if historical or (critical and not deterministic):
                continue
            name = self.evidence_provider.get_evidence_name(code)
            if status == "PRESENT":
                state.mark_present(code, item.value if item.value is not None else True, name=name)
            elif status == "ABSENT":
                state.mark_absent(code, name=name)
            elif status in ("UNKNOWN", "AMBIGUOUS", "CONTRADICTORY"):
                state.mark_unknown(code, name=name)
            if code == "adaptive_functional_impact" and status in ("PRESENT", "ABSENT"):
                state.functional_impact = str(item.value) if item.value is not None else (
                    "Significant interference with daily activities or sleep" if status == "PRESENT"
                    else "No significant functional impact reported"
                )
        if extracted.duration:
            state.symptom_duration = extracted.duration
        if extracted.severity is not None:
            state.symptom_severity = extracted.severity
        for measurement in extracted.measurements:
            state.measurements[measurement.name] = measurement.value
        state.declined_to_continue |= extracted.declined_to_continue
        for correction in extracted.corrections:
            state.record_correction(correction)
        return items

    @staticmethod
    def _supported_absence(text: str, code: str) -> bool:
        terms = [phrase for phrase, evidence_id in CONTROLLED_EVIDENCE_MAP.items()
                 if evidence_id == code and phrase != "can't breathe"]
        clauses = re.split(r"[.!?;,]|\b(?:but|however|although|except)\b", text.lower())
        for clause in clauses:
            if re.search(r"\b(?:not sure|unsure|maybe|uncertain|don't know)\b", clause):
                continue
            for term in terms:
                negated_term = r"\b(?:no|not|without|never|denies|don't|didn't)\s+(?:\w+\s+){0,4}" + re.escape(term) + r"\b"
                if re.search(negated_term, clause):
                    return True
        return False

    def _stage_turn(self, session, state, text, assistant, message_id, items, assistant_meta):
        for ambiguity in state.unresolved_critical:
            ambiguity["decision"] = session.disposition.value
        session.critical_ambiguities = state.critical_ambiguities
        triage_repo.add_message(
            self.db, session.id, "patient", text, state.conversation_turn,
            json.dumps({
                "items": items, "duration": state.symptom_duration,
                "severity": state.symptom_severity, "functional_impact": state.functional_impact,
                "measurements": state.measurements, "corrections": state.corrections,
                "declined": state.declined_to_continue,
                "critical_ambiguities": state.critical_ambiguities,
            }), commit=False, message_id=message_id,
        )
        triage_repo.add_message(
            self.db, session.id, "assistant", assistant, state.conversation_turn,
            json.dumps({**assistant_meta, "disposition": session.disposition.value}), commit=False,
        )

    def _turn_response(self, session, state, text, assistant, items, reason=None, assessment=None):
        return TriageConversationalTurnResponse(
            session_id=session.id, conversation_turn=state.conversation_turn, is_complete=assessment is not None,
            disposition=session.disposition, stop_reason=reason, patient_message=text, assistant_message=assistant,
            extracted_evidences=items, completeness_score=state.completeness_score,
            uncertainty_score=round(1 - state.completeness_score, 2),
            safety_flags=state.safety_flags + [f"UNCERTAIN_{i['code']}" for i in state.unresolved_critical],
            assessment=assessment_response(assessment, session.disposition) if assessment else None,
        )

    def _emergency(self, session, state, text, message_id, flags, items):
        state.emergency_detected = True
        state.safety_flags = flags
        return self._finalize_session(session, state, text, state.conversation_turn,
                                      "EMERGENCY_RED_FLAG", True, items, message_id=message_id)

    def _reconstruct_patient_state(
        self,
        session: TriageSession,
        history: List[TriageMessage],
        turn_count: int,
    ) -> PatientState:
        state = PatientState(
            session_id=session.id,
            patient_id=session.patient_id,
            conversation_turn=turn_count,
            chief_complaint=session.confirmed_input or session.original_input,
            critical_ambiguities=deepcopy(session.critical_ambiguities or []),
        )

        # Seed from confirmed original input if no messages yet
        for msg in history:
            if msg.sender == "patient" and msg.extracted_evidence:
                try:
                    payload = json.loads(msg.extracted_evidence)
                    items = payload
                    if isinstance(payload, dict):
                        items = payload.get("items", [])
                        if payload.get("duration"):
                            state.symptom_duration = payload.get("duration")
                        if payload.get("severity") is not None:
                            state.symptom_severity = payload.get("severity")
                        if payload.get("functional_impact"):
                            state.functional_impact = payload.get("functional_impact")
                        if payload.get("declined"):
                            state.declined_to_continue = True
                        state.measurements.update(payload.get("measurements") or {})
                        if payload.get("corrections"):
                            for corr in payload.get("corrections"):
                                state.record_correction(corr)
                    elif isinstance(payload, list):
                        items = payload
                    if isinstance(items, list):
                        for item in items:
                            code = item.get("evidence_code")
                            critical = self.EMERGENCY_EVIDENCE_CODES.get(code) or self.EMERGENCY_EVIDENCE_CODES.get(code.split("_@_")[0])
                            if item.get("temporality") == "HISTORICAL" or (
                                critical and item.get("provenance") not in (None, "CONTROLLED_ANSWER")
                            ):
                                continue
                            st = item.get("status")
                            val = item.get("value", True)
                            msg_id_str = str(msg.id) if hasattr(msg, "id") and msg.id else None
                            if code == "adaptive_functional_impact":
                                if st == "PRESENT":
                                    state.functional_impact = str(val) if val is not None else "Significant interference with daily activities or sleep"
                                elif st == "ABSENT":
                                    state.functional_impact = str(val) if val is not None else "No significant functional impact reported"
                            if code and st == "PRESENT":
                                state.mark_present(code, val, source_message_id=msg_id_str)
                            elif code and st == "ABSENT":
                                state.mark_absent(code, source_message_id=msg_id_str)
                            elif code and st in ("UNKNOWN", "AMBIGUOUS", "CONTRADICTORY"):
                                state.mark_unknown(code, source_message_id=msg_id_str)
                except Exception as exc:
                    logger.warning("Failed to replay message evidence (%s)", type(exc).__name__)

            elif msg.sender == "assistant" and msg.extracted_evidence:
                try:
                    asst_meta = json.loads(msg.extracted_evidence)
                    if isinstance(asst_meta, dict) and "selected_evidence_id" in asst_meta:
                        state.record_question_asked(asst_meta["selected_evidence_id"])
                except Exception as exc:
                    logger.warning("Failed to replay assistant question (%s)", type(exc).__name__)

        return state

    def _try_deterministic_answer_extraction(
        self,
        patient_message_text: str,
        context: Optional[Dict[str, Any]],
    ) -> Optional[ExtractedEvidenceResult]:
        """Attempts deterministic extraction of unambiguous affirmative/negative replies to an active question.

        Bypasses Gemini API request ONLY when:
        1. An active controlled question exists.
        2. The question maps to exactly one known evidence identifier in the clinical ontology.
        3. The answer is an exact, unambiguous affirmative or negative.
        4. The answer contains no additional symptom, duration, severity, or narrative information.
        5. Emergency pre-screening has already cleared the text.
        """
        if not context:
            return None

        active_evidence_id = context.get("active_evidence_id")
        active_question_text = context.get("active_question_text")

        # Requirement 1: Active controlled question and evidence must exist
        if not active_evidence_id or not active_question_text:
            return None

        # Requirement 2: Question must map to exactly one known evidence identifier
        if not isinstance(active_evidence_id, str) or not active_evidence_id.strip():
            return None

        base_code = active_evidence_id.split("_@_")[0]
        ev_meta = self.evidence_provider.get_evidence(active_evidence_id) or self.evidence_provider.get_evidence(base_code)
        if not ev_meta:
            return None

        # Do not use shortcut if question text is compound or asks multiple questions
        if active_question_text.count("?") > 1:
            return None

        raw = patient_message_text.strip()
        cleaned = raw.lower().strip(".!?, \t\r\n")

        # Disallow digits (severity or duration like "8/10", "3 days")
        if any(char.isdigit() for char in raw):
            return None

        # Disallow connectors, correction markers, or symptom words indicating additional information
        disallowed_clause_markers = {
            "but", "and", "also", "except", "with", "however", "although", "plus",
            "besides", "because", "since", "felt", "feel", "feeling", "started",
            "pain", "severe", "fever", "cough", "vomit", "vomiting", "nausea",
            "dizzy", "dizziness", "rash", "bleeding", "ache", "swelling", "days", "hours",
            "trouble", "shortness", "headache", "chest", "actually", "earlier", "correction",
            "mistake", "wait", "instead", "changed", "mean",
        }
        words = re.findall(r"\b\w+\b", cleaned)
        if any(w in disallowed_clause_markers for w in words):
            return None

        # Exact unambiguous affirmatives
        EXACT_AFFIRMATIVES = {
            "yes", "yeah", "yep", "yup", "definitely", "sure", "correct",
            "true", "i do", "i have", "affirmative",
        }

        # Exact unambiguous negatives
        EXACT_NEGATIVES = {
            "no", "nope", "nah", "negative", "i don't", "i do not", "none",
            "not really", "never", "i don't have it", "i do not have it",
        }

        is_affirmative = cleaned in EXACT_AFFIRMATIVES
        is_negative = cleaned in EXACT_NEGATIVES

        # Must be strictly one or the other. Ambiguous answers like "not sure", "maybe", "idk" return None
        if not is_affirmative and not is_negative:
            return None

        # Validate semantic polarity support for the active evidence question
        if is_affirmative and not ev_meta.get("allow_affirmative", True):
            logger.info(
                f"Deterministic shortcut bypassed for evidence '{active_evidence_id}': "
                f"affirmative reply requires detailed LLM extraction."
            )
            return None

        if is_negative and not ev_meta.get("allow_negative", True):
            logger.info(
                f"Deterministic shortcut bypassed for evidence '{active_evidence_id}': "
                f"negative reply requires detailed LLM extraction."
            )
            return None

        if is_affirmative:
            target_status = EvidenceStatus.PRESENT
            target_value = ev_meta.get("affirmative_value", True)
        else:
            target_status = EvidenceStatus.ABSENT
            target_value = ev_meta.get("negative_value", False)

        logger.info(
            f"Deterministic extraction applied for evidence '{active_evidence_id}': "
            f"status={target_status.value} (Gemini bypassed)"
        )

        return ExtractedEvidenceResult(
            chief_complaint=context.get("chief_complaint") or "",
            duration=None,
            severity=None,
            measurements=[],
            items=[
                ExtractedEvidenceItem(
                    evidence_code=active_evidence_id,
                    status=target_status,
                    value=target_value,
                    confidence=1.0,
                )
            ],
        )

    def _extract_evidence(
        self, message_text: str, context: Optional[Dict[str, Any]] = None
    ) -> Any:
        """Invokes the runtime LLMProvider (Gemini) directly.

        Fails fast with TriageLLMUnavailableError (HTTP 503) if Gemini is unavailable.
        No MockLLM fallback is permitted.
        """
        return self.llm_provider.extract_patient_evidence(
            message=message_text,
            context=context,
        )

    def _phrase_question(
        self,
        controlled_question: str,
        evidence_id: str,
        context: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Returns the controlled clinical question directly from the ontology.

        Eliminates unnecessary external LLM request while strictly preserving
        clinically reviewed wording.
        """
        return controlled_question

    def _screen_post_extraction_flags(self, state: PatientState) -> List[str]:
        flags: List[str] = []
        for ev_code in state.known_present_evidence.keys():
            base_id = ev_code.split("_@_")[0]
            if ev_code in self.EMERGENCY_EVIDENCE_CODES:
                flags.append(self.EMERGENCY_EVIDENCE_CODES[ev_code])
            elif base_id in self.EMERGENCY_EVIDENCE_CODES:
                flags.append(self.EMERGENCY_EVIDENCE_CODES[base_id])
        return list(set(flags))

    @staticmethod
    def _is_keyword_negated_in_text(text: str, keyword: str) -> bool:
        """Determines if a keyword is explicitly negated within its local clause.

        Prevents negated words (e.g. 'no severe pain', 'without vomiting') from
        inflating acuity scores.
        """
        if not text or not keyword:
            return False
        clauses = re.split(r"[.!?;,]|\bbut\b|\bhowever\b|\balthough\b|\bexcept\b", text.lower())
        for clause in clauses:
            if keyword in clause:
                tokens = clause.strip().split()
                neg_indices = [
                    i for i, t in enumerate(tokens)
                    if t in {"no", "not", "without", "never", "denies", "denied", "negative", "none", "don't", "dont", "didn't", "didnt"}
                ]
                kw_indices = [i for i, t in enumerate(tokens) if keyword in t]
                for kw_i in kw_indices:
                    for neg_i in neg_indices:
                        if 0 < (kw_i - neg_i) <= 5:
                            return True
        return False

    def _calculate_acuity_and_urgency(
        self, state: PatientState, stop_reason: str = ""
    ) -> Tuple[TriageUrgency, float, str]:
        """Calculates clinical urgency and confidence from patient presentation and reported severity.

        Does NOT predict diseases or use disease severity ratings.
        """
        # Deterministic emergency override
        if state.emergency_detected:
            return TriageUrgency.HIGH, 1.0, "Immediate emergency red-flag detected during clinical intake."

        score = 0
        input_text = (state.chief_complaint or "").lower()

        # 1. Non-negated symptom keywords in chief complaint
        symptom_kws = ["fever", "pain", "swelling", "vomiting", "dizziness"]
        active_symptom_kws = [
            w for w in symptom_kws
            if w in input_text and not self._is_keyword_negated_in_text(input_text, w)
        ]
        if active_symptom_kws:
            score += 2

        # 2. Non-negated severity keywords in chief complaint
        severity_kws = ["severe", "intense", "worsening", "unbearable", "acute"]
        active_sev_kws = [
            w for w in severity_kws
            if w in input_text and not self._is_keyword_negated_in_text(input_text, w)
        ]
        if active_sev_kws:
            score += 3

        # 3. Patient-reported numerical severity (1-10)
        reported_sev = (
            state.patient_reported_severity
            if state.patient_reported_severity is not None
            else state.symptom_severity
        )
        if reported_sev is not None:
            if reported_sev >= 8:
                score += 5
            elif reported_sev >= 5:
                score += 2

        # 4. Present symptoms count and category weights (deduplicated by base evidence ID)
        # Group by base code to prevent double-counting compound subcodes (e.g. E_54 and E_54_@_V_180)
        base_codes = {ev_code.split("_@_")[0] for ev_code in state.known_present_evidence.keys()}
        for base_code in base_codes:
            if any(base_code.startswith(prefix) for prefix in ["E_53", "E_124", "E_181"]):
                score += 3  # Cardio/respiratory symptom
            else:
                score += 1

        # 5. Determine Urgency tier (preserving documented system thresholds)
        if score >= 5:
            urgency = TriageUrgency.HIGH
            rationale_summary = "Reported symptom severity and acuity factors indicate elevated clinical urgency."
        elif score >= 2:
            urgency = TriageUrgency.MODERATE
            rationale_summary = "Presenting symptoms indicate moderate clinical urgency requiring timely outpatient evaluation."
        else:
            urgency = TriageUrgency.LOW
            rationale_summary = "Reported symptoms indicate standard outpatient presentation suitable for routine scheduling."

        # Confidence: directly reflects interview completeness score
        confidence = max(0.40, min(0.95, state.completeness_score))

        return urgency, round(confidence, 2), rationale_summary

    def _finalize_session(
        self, session: TriageSession, state: PatientState, patient_message_text: str,
        turn_count: int, stop_reason: str, needs_escalation: bool,
        extracted_data: List[Dict[str, Any]], *, message_id: Optional[str] = None,
    ) -> TriageConversationalTurnResponse:
        urgency, confidence, _ = self._calculate_acuity_and_urgency(state, stop_reason)
        disposition = TriageDisposition.HUMAN_REVIEW_REQUIRED
        specialty = None
        if state.emergency_detected:
            disposition = TriageDisposition.EMERGENCY_ESCALATION
        elif not (needs_escalation or state.requires_human_review or state.unresolved_critical
                  or stop_reason == "PATIENT_DECLINED"
                  or confidence < TriageService.CONFIDENCE_THRESHOLD):
            specialty = self._determine_specialty(state)
            if specialty:
                disposition = TriageDisposition.OUTPATIENT_NAVIGATION_ALLOWED
        session.apply_disposition(disposition)
        assessment = session.assessment
        if assessment is None:
            assessment = TriageAssessment(id=str(uuid4()), triage_session_id=session.id)
        assessment.urgency = urgency
        assessment.confidence = confidence
        assessment.needs_escalation = disposition != TriageDisposition.OUTPATIENT_NAVIGATION_ALLOWED
        assessment.red_flag_detected = disposition == TriageDisposition.EMERGENCY_ESCALATION
        assessment.red_flag_codes = state.safety_flags if assessment.red_flag_detected else []
        assessment.recommended_specialty = specialty
        assessment.recommended_specialty_id = specialty.id if specialty else None
        assessment.assessed_at = session.completed_at
        guidance = assessment_response(assessment, disposition, rationale="").guidance
        assessment.rationale = self._build_pre_consultation_report(
            session, state, urgency, specialty.name if specialty else "No automated specialty", guidance,
        )
        self.db.add(assessment)
        if specialty:
            assistant = f"Your intake indicates {specialty.name} with {urgency.value} urgency. {guidance}"
        else:
            assistant = guidance
        state.conversation_turn = turn_count
        self._stage_turn(session, state, patient_message_text, assistant, message_id or str(uuid4()),
                         extracted_data, {"stop_reason": stop_reason, "red_flag_codes": assessment.red_flag_codes})
        return self._turn_response(session, state, patient_message_text, assistant, extracted_data,
                                   stop_reason, assessment)

    def _determine_specialty(self, state: PatientState) -> Optional[Specialty]:
        """Maps presenting symptoms and chief complaint directly to a database Specialty.

        Does NOT match disease names. Operates on anatomical and clinical presentation categories.
        """
        complaint = (state.chief_complaint or "").lower()
        present_codes = set(state.known_present_evidence.keys())

        def word_match(words: List[str]) -> bool:
            return any(bool(re.search(rf"\b{re.escape(w)}\b", complaint)) for w in words)

        # 1. Cardiology (Chest tightness, palpitations, heart)
        cardio_codes = {"E_53", "E_124"}
        cardio_words = ["heart", "cardio", "palpitation", "palpitations", "chest tightness"]
        if any(c in present_codes or c.split("_@_")[0] in present_codes for c in cardio_codes) or word_match(cardio_words):
            spec = specialty_repo.get_by_code(self.db, "CARDIO") or specialty_repo.get_by_name(self.db, "Cardiology")
            if spec:
                return spec

        # 2. Dermatological (Skin, rash, itching, hives, eczema)
        derm_codes = {"E_170", "E_171", "E_116", "E_211"}
        derm_words = ["rash", "skin", "itch", "itching", "mole", "acne", "eczema", "hive", "hives", "lesion", "peel", "blister", "bite"]
        if any(c in present_codes or c.split("_@_")[0] in present_codes for c in derm_codes) or word_match(derm_words):
            spec = specialty_repo.get_by_code(self.db, "DERM") or specialty_repo.get_by_name(self.db, "Dermatology")
            if spec:
                return spec

        # 3. Musculoskeletal / Orthopedics (Joints, bones, back, sprains)
        ortho_codes = {"E_155", "E_130", "E_131"}
        ortho_words = ["joint", "joints", "bone", "bones", "knee", "back", "ankle", "sprain", "fracture", "stiff", "stiffness", "neck", "shoulder", "hip", "ligament"]
        if any(c in present_codes or c.split("_@_")[0] in present_codes for c in ortho_codes) or word_match(ortho_words):
            spec = specialty_repo.get_by_code(self.db, "ORTHO") or specialty_repo.get_by_name(self.db, "Orthopedics")
            if spec:
                return spec

        # 4. ENT (Ear, nose, throat, sinus)
        ent_codes = {"E_173", "E_77"}
        ent_words = ["ear", "ears", "throat", "sinus", "nasal", "nose", "tonsil", "tonsils", "swallow", "hoarse", "hearing"]
        if any(c in present_codes or c.split("_@_")[0] in present_codes for c in ent_codes) or word_match(ent_words):
            spec = specialty_repo.get_by_code(self.db, "ENT") or specialty_repo.get_by_name(self.db, "ENT")
            if spec:
                return spec

        # 5. Default / Fallback to General Medicine
        return (
            specialty_repo.get_by_code(self.db, "GEN")
            or specialty_repo.get_by_code(self.db, "GEN-MED")
            or specialty_repo.get_by_name(self.db, "General Medicine")
            or self.db.query(Specialty).filter(Specialty.is_active.is_(True)).first()
        )

    def _build_pre_consultation_report(
        self,
        session: TriageSession,
        state: PatientState,
        urgency: TriageUrgency,
        specialty_name: str,
        guidance: str,
    ) -> str:
        """Constructs an objective, structured Pre-Consultation Intake Report for the physician.

        Contains NO disease predictions, NO differential diagnoses, and NO speculative pathology.
        Distinguishes PRESENT symptoms, ABSENT/DENIED negatives, duration, severity, and safety status.
        """
        now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        lines = [
            "=" * 60,
            "PRE-CONSULTATION INTAKE SUMMARY",
            "=" * 60,
            f"Session ID: {session.id}",
            f"Patient ID: {session.patient_id}",
            f"Date / Time: {now_str}",
            "",
            f"Chief Complaint:\n  {state.chief_complaint or 'Not specified'}",
            "",
            f"Duration:\n  {state.symptom_duration or 'Not reported'}",
            "",
            f"Patient-Reported Severity (1-10):\n  {state.patient_reported_severity if state.patient_reported_severity is not None else 'Not reported'}",
            "",
            "Present Findings Extracted from Intake:",
        ]

        if state.known_present_evidence:
            for code, val in state.known_present_evidence.items():
                ev_name = self.evidence_provider.get_evidence_name(code)
                val_str = f" (Value: {val})" if val not in (True, 1, "1") else ""
                lines.append(f"  • [{code}] {ev_name}{val_str}")
        else:
            lines.append("  (None recorded beyond chief complaint)")

        lines.extend([
            "",
            "Pertinent Negative Findings:",
        ])
        if state.known_absent_evidence:
            for code in sorted(state.known_absent_evidence):
                ev_name = self.evidence_provider.get_evidence_name(code)
                lines.append(f"  • [{code}] {ev_name} (negative in intake)")
        else:
            lines.append("  (None recorded)")

        lines.extend([
            "",
            "Safety Screening:",
        ])
        if state.emergency_detected:
            lines.append("  Confirmed emergency screening trigger.")
        elif state.unresolved_critical:
            lines.append("  Unresolved critical evidence requires review.")
        elif state.safety_screenings:
            for flag, outcome in state.safety_screenings.items():
                lines.append(f"  • {flag}: {outcome}")
        else:
            lines.append("  • No confirmed emergency finding recorded by these rules")

        lines.extend([
            "",
            "Triage & Care Navigation:",
            f"  Urgency Level: {urgency.value}",
            f"  Recommended Specialty: {specialty_name}",
            f"  Intake Completeness: {int(state.completeness_score * 100)}%",
            f"  Clinical Guidance: {guidance}",
            "",
            "Conversation Summary:",
            f"  Patient presented with chief complaint '{state.chief_complaint or 'unspecified symptoms'}'. "
            f"Completed {state.conversation_turn} structured intake turns with {len(state.known_present_evidence)} affirmed symptoms "
            f"and {len(state.known_absent_evidence)} pertinent negatives documented.",
            "",
            "NOTICE:",
            "  This summary is based strictly on patient-reported intake information.",
            "  It is not a diagnosis. Final clinical assessment and diagnostic decisions",
            "  remain the responsibility of the treating physician.",
            "=" * 60,
        ])
        return "\n".join(lines)

    def get_pre_consultation_report(self, session_id: str) -> PreConsultationReportResponse:
        """Generates a structured PreConsultationReportResponse for an intake session."""
        session = triage_repo.get_session(self.db, session_id)
        if not session:
            raise NotFoundError(
                message=f"Triage session '{session_id}' not found",
                code="TRIAGE_SESSION_NOT_FOUND",
            )
        assessment = (
            self.db.query(TriageAssessment)
            .filter(TriageAssessment.triage_session_id == session.id)
            .first()
        )
        messages = triage_repo.get_session_messages(self.db, session.id)
        turn_count = sum(1 for m in messages if m.sender == "patient")
        state = self._reconstruct_patient_state(session, messages, turn_count)

        present_list = []
        for code, val in state.known_present_evidence.items():
            name = self.evidence_provider.get_evidence_name(code)
            val_str = f" ({val})" if val not in (True, 1, "1") else ""
            present_list.append(f"{name}{val_str}")

        absent_list = [
            f"{self.evidence_provider.get_evidence_name(code)} (Denied)"
            for code in sorted(state.known_absent_evidence)
        ]

        urgency = assessment.urgency if assessment else TriageUrgency.LOW
        disposition = session.effective_disposition
        authorized_assessment = assessment_response(assessment, disposition) if assessment else None
        spec_id = authorized_assessment.recommended_specialty_id if authorized_assessment else None
        spec_name = authorized_assessment.recommended_specialty_name if authorized_assessment else None
        # Preserve the clinical narrative only when it agrees with the current decision.
        state.emergency_detected = disposition == TriageDisposition.EMERGENCY_ESCALATION
        assessed_at = assessment.assessed_at if assessment else None
        if authorized_assessment and disposition == TriageDisposition.OUTPATIENT_NAVIGATION_ALLOWED:
            formatted_report = assessment.rationale
        else:
            guidance = (
                authorized_assessment.guidance if authorized_assessment else
                EMERGENCY_GUIDANCE if state.emergency_detected else
                HUMAN_REVIEW_GUIDANCE if disposition == TriageDisposition.HUMAN_REVIEW_REQUIRED else
                "Intake is awaiting a decision."
            )
            formatted_report = self._build_pre_consultation_report(
                session, state, urgency, spec_name or "No automated specialty", guidance,
            )

        return PreConsultationReportResponse(
            session_id=session.id,
            patient_id=session.patient_id,
            assessed_at=assessed_at,
            urgency=urgency,
            recommended_specialty_id=spec_id,
            recommended_specialty_name=spec_name,
            chief_complaint=state.chief_complaint or "Unspecified complaint",
            symptom_duration=state.symptom_duration,
            patient_reported_severity=state.patient_reported_severity,
            present_symptoms=present_list,
            absent_symptoms=absent_list,
            unknown_symptoms=[self.evidence_provider.get_evidence_name(code)
                              for code in sorted(state.unknown_evidence)],
            safety_screenings=state.safety_screenings or {"Triage disposition": disposition.value},
            conversation_summary=(
                f"Patient reported chief complaint: '{state.chief_complaint or 'unspecified'}'. "
                f"Collected {len(state.known_present_evidence)} symptoms and {len(state.known_absent_evidence)} pertinent negatives."
            ),
            formatted_report=formatted_report,
        )

