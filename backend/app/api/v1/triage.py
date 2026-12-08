from typing import List, Optional
from fastapi import APIRouter, Depends, status
from sqlalchemy import or_
from sqlalchemy.orm import Session
from app.core.dependencies import AuthenticatedUser, get_current_user, require_patient
from app.core.exceptions import ForbiddenError
from app.db.session import get_db
from app.repositories.triage_repository import triage_repo
from app.repositories.patient_repository import patient_repo
from app.models.appointment import Appointment, AppointmentStatus
from app.models.doctor import Doctor
from app.models.consultation import Consultation, ConsultationStatus
from app.models.triage_session import TriageSession
from app.schemas.triage import (
    PreConsultationReportResponse,
    TriageAnswerCreate,
    TriageAnswerResponse,
    TriageAssessmentResponse,
    TriageConversationalTurnResponse,
    TriageMessageCreate,
    TriageMessageResponse,
    TriageQuestionResponse,
    TriageSessionConfirm,
    TriageSessionCreate,
    TriageSessionResponse,
)
from app.services.triage.orchestrator import ConversationalTriageOrchestrator
from app.services.triage_service import triage_service
from app.services.triage_safety import assessment_response

router = APIRouter(tags=["Triage"])


def session_response(session: TriageSession) -> TriageSessionResponse:
    details = TriageSessionResponse.model_validate(session)
    if session.assessment:
        details.assessment = assessment_response(session.assessment, session.effective_disposition)
    return details


@router.post(
    "/sessions",
    response_model=TriageSessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Start Triage Session",
    description="Initiates a new outpatient care-navigation triage interaction.",
)
def create_triage_session(
    session_in: TriageSessionCreate,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(require_patient),
) -> TriageSessionResponse:
    session = triage_service.create_session(
        db, session_in, actor_auth_user_id=current_user.id
    )
    return session_response(session)


@router.get(
    "/sessions/{session_id}",
    response_model=TriageSessionResponse,
    summary="Get Triage Session Details",
)
def get_triage_session(
    session_id: str,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(require_patient),
) -> TriageSessionResponse:
    session = triage_service.get_session(db, session_id)
    triage_service._assert_patient_ownership(db, session, current_user.id)
    return session_response(session)


@router.post(
    "/sessions/{session_id}/confirm",
    response_model=TriageSessionResponse,
    summary="Confirm Input Symptoms",
    description="Confirms or refines the patient's presenting symptom description.",
)
def confirm_triage_input(
    session_id: str,
    confirm_in: TriageSessionConfirm,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(require_patient),
) -> TriageSessionResponse:
    return session_response(triage_service.confirm_input(
        db, session_id, confirm_in, actor_auth_user_id=current_user.id
    ))


@router.get(
    "/sessions/{session_id}/next-question",
    response_model=Optional[TriageQuestionResponse],
    summary="Get Next Adaptive Question",
    description="Retrieves the next unanswered question from the clinical question bank.",
)
def get_next_triage_question(
    session_id: str,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(require_patient),
) -> Optional[TriageQuestionResponse]:
    return triage_service.get_next_question(
        db, session_id, actor_auth_user_id=current_user.id
    )


@router.post(
    "/sessions/{session_id}/answers",
    response_model=TriageAnswerResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Answer Triage Question",
    description="Submits an answer to a controlled question from the approved question bank.",
)
def answer_triage_question(
    session_id: str,
    answer_in: TriageAnswerCreate,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(require_patient),
) -> TriageAnswerResponse:
    return triage_service.answer_question(
        db, session_id, answer_in, actor_auth_user_id=current_user.id
    )


@router.post(
    "/sessions/{session_id}/assess",
    response_model=TriageAssessmentResponse,
    summary="Perform Triage Assessment",
    description="Executes deterministic red-flag screening, calculates urgency, evaluates uncertainty, and routes to appropriate clinical specialty.",
)
def assess_triage_session(
    session_id: str,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(require_patient),
) -> TriageAssessmentResponse:
    assessment = triage_service.assess_session(
        db, session_id, actor_auth_user_id=current_user.id
    )
    session = triage_service.get_session(db, session_id)
    return assessment_response(assessment, session.effective_disposition)


@router.post(
    "/sessions/{session_id}/messages",
    response_model=TriageConversationalTurnResponse,
    status_code=status.HTTP_200_OK,
    summary="Process Conversational Triage Turn",
    description="Processes a patient natural-language message, extracts clinical evidence, screens red flags, and selects the next adaptive question.",
)
def process_triage_message(
    session_id: str,
    message_in: TriageMessageCreate,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(require_patient),
) -> TriageConversationalTurnResponse:
    orchestrator = ConversationalTriageOrchestrator(db=db)
    return orchestrator.process_patient_turn(
        session_id=session_id,
        patient_message_text=message_in.content,
        request_id=str(message_in.request_id) if message_in.request_id else None,
        actor_auth_user_id=current_user.id,
    )


@router.get(
    "/sessions/{session_id}/messages",
    response_model=List[TriageMessageResponse],
    summary="Get Triage Session Messages",
    description="Retrieves the chronological message history for a conversational triage session.",
)
def get_triage_messages(
    session_id: str,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(require_patient),
) -> List[TriageMessageResponse]:
    session = triage_service.get_session(db, session_id)
    triage_service._assert_patient_ownership(db, session, current_user.id)
    return triage_repo.get_session_messages(db, session_id)


@router.get(
    "/sessions/{session_id}/report",
    response_model=PreConsultationReportResponse,
    summary="Get Pre-Consultation Intake Report",
    description="Retrieves the structured pre-consultation intake report for the physician or patient.",
)
def get_pre_consultation_report(
    session_id: str,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> PreConsultationReportResponse:
    session = triage_service.get_session(db, session_id)
    if current_user.is_patient:
        triage_service._assert_patient_ownership(db, session, current_user.id)
    elif current_user.is_doctor:
        patient = session.patient or patient_repo.get(db, session.patient_id)
        relationship = (
            db.query(Appointment.id)
            .join(Doctor, Appointment.doctor_id == Doctor.id)
            .filter(
                Doctor.profile_id == current_user.profile_id,
                Doctor.is_active.is_(True),
                Doctor.hospital_id == current_user.hospital_id,
                Appointment.patient_id == session.patient_id,
                Appointment.hospital_id == current_user.hospital_id,
                Appointment.status.in_([AppointmentStatus.BOOKED, AppointmentStatus.CONFIRMED]),
                or_(
                    Appointment.triage_session_id == session.id,
                    Appointment.consultation.has(Consultation.status == ConsultationStatus.IN_PROGRESS),
                ),
            )
            .first()
        )
        if not (patient and patient.profile and current_user.hospital_id
                and patient.profile.hospital_id == current_user.hospital_id and relationship):
            raise ForbiddenError(message="Access to this report requires an active care relationship",
                                 code="FORBIDDEN_REPORT_ACCESS")
    else:
        raise ForbiddenError(message="Access forbidden to triage report", code="FORBIDDEN_REPORT_ACCESS")
    orchestrator = ConversationalTriageOrchestrator(db=db)
    return orchestrator.get_pre_consultation_report(session_id)


