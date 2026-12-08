"""Shared authorization for triage-linked outpatient navigation."""
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.models.doctor import Doctor
from app.models.triage_session import TriageDisposition, TriageSession
from app.repositories.triage_repository import triage_repo
from app.schemas.triage import TriageNavigationRequest


def doctor_matches_specialty(doctor: Doctor, specialty_id: str) -> bool:
    specialties = doctor.specialties or []
    primary = next((item for item in specialties if item.is_primary), None)
    return (
        any(item.specialty_id == specialty_id for item in specialties)
        and (primary is None or primary.specialty_id == specialty_id)
    )


def load_navigation_session(
    db: Session, request: TriageNavigationRequest, patient_id: str, *, lock: bool = False,
) -> TriageSession:
    if not request.triage_session_id:
        raise ConflictError(message="A triage session is required.", code="TRIAGE_LINK_REQUIRED")
    if lock:
        # Lock only the session row, never joined rows or during external provider calls.
        db.query(TriageSession.id).filter_by(id=request.triage_session_id).with_for_update().first()
    session = triage_repo.get_session(db, request.triage_session_id)
    if not session:
        raise NotFoundError(message="Triage session was not found.", code="TRIAGE_SESSION_NOT_FOUND")
    if session.patient_id != patient_id:
        raise ForbiddenError(message="This triage session belongs to another patient.", code="FORBIDDEN_TRIAGE_SESSION_ACCESS")
    if request.triage_assessment_id is not None and (
        not session.assessment or session.assessment.id != request.triage_assessment_id
    ):
        raise ConflictError(message="The triage assessment has changed. Refresh triage.", code="STALE_TRIAGE_ASSESSMENT")
    if request.triage_revision is not None and request.triage_revision != session.revision:
        raise ConflictError(message="The triage decision has changed. Refresh triage.", code="STALE_TRIAGE_ASSESSMENT")
    return session


def require_outpatient_navigation(session: TriageSession):
    if session.effective_disposition != TriageDisposition.OUTPATIENT_NAVIGATION_ALLOWED:
        raise ConflictError(message="This triage session does not authorize outpatient navigation.",
                            code="TRIAGE_NAVIGATION_BLOCKED")
    return session.assessment
