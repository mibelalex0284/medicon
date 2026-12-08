from datetime import datetime, timezone
from typing import List, Optional
from sqlalchemy.orm import Session
from app.core.dependencies import AuthenticatedUser
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
)
from app.models.profile import Profile
from app.models.triage_assessment import TriageUrgency
from app.models.triage_session import TriageDisposition
from app.ranking.deterministic import (
    DeterministicDoctorRankingProvider,
    deterministic_ranking_provider,
)
from app.ranking.interfaces import DoctorRankingProvider, WaitEstimationProvider
from app.ranking.wait_provider import (
    BaselineWaitEstimationProvider,
    baseline_wait_provider,
)
from app.repositories.doctor_repository import doctor_repo
from app.repositories.hospital_repository import hospital_repo
from app.repositories.patient_repository import patient_repo
from app.repositories.specialty_repository import specialty_repo
from app.schemas.doctor_recommendation import (
    DoctorRecommendationRequest,
    DoctorRecommendationResponse,
)
from app.services.appointment_service import appointment_service
from app.services.system_setting_service import system_setting_service
from app.services.triage_navigation import doctor_matches_specialty, load_navigation_session, require_outpatient_navigation
from app.services.triage_safety import EMERGENCY_GUIDANCE, HUMAN_REVIEW_GUIDANCE


class DoctorRecommendationService:
    """Service orchestrating two-stage explainable doctor recommendation and ranking."""

    def __init__(
        self,
        ranking_provider: Optional[DoctorRankingProvider] = None,
        wait_provider: Optional[WaitEstimationProvider] = None,
    ):
        self.ranking_provider = ranking_provider or deterministic_ranking_provider
        self.wait_provider = wait_provider or baseline_wait_provider

    def recommend_doctors(
        self,
        db: Session,
        request: DoctorRecommendationRequest,
        current_user: AuthenticatedUser,
    ) -> DoctorRecommendationResponse:
        # 1. Resolve & Validate Hospital Boundary (Tenant Isolation)
        # Resolution Order:
        # 1. An explicitly selected hospital associated with the current recommendation request.
        # 2. A valid hospital affiliation on the authenticated user's application profile.
        # 3. If neither exists, return structured error indicating hospital selection is required.
        hospital_id = request.hospital_id
        if not hospital_id:
            if current_user.hospital_id:
                hospital_id = current_user.hospital_id
            elif current_user.is_patient:
                profile = db.query(Profile).filter(Profile.auth_user_id == current_user.id).first()
                if profile and profile.hospital_id:
                    hospital_id = profile.hospital_id

        if not hospital_id:
            raise ConflictError(
                message="Hospital ID must be specified in request or associated with user account",
                code="MISSING_HOSPITAL_CONTEXT",
            )

        # Ensure hospital exists and is active
        hospital = hospital_repo.get(db, hospital_id)
        if not hospital or not hospital.is_active:
            raise NotFoundError(
                message=f"Hospital with id '{hospital_id}' not found or is currently inactive",
                code="HOSPITAL_NOT_FOUND",
            )

        # Cross-hospital boundary check: patient cannot request doctors from a different hospital
        # if their profile is explicitly affiliated with a registered hospital
        if current_user.is_patient:
            profile = db.query(Profile).filter(Profile.auth_user_id == current_user.id).first()
            if (
                profile
                and profile.hospital_id
                and profile.hospital_id != hospital_id
            ):
                raise ForbiddenError(
                    message="Access forbidden: cannot request recommendations outside your registered hospital",
                    code="FORBIDDEN_CROSS_HOSPITAL_ACCESS",
                )

        # 2. Triage Session Integration & Safety
        target_specialty_id = request.specialty_id
        escalation_notice = None
        triage_urgency = None
        navigation = {}
        if request.is_triage_linked:
            patient = patient_repo.get_by_auth_user_id(db, current_user.id) if current_user.is_patient else None
            if not patient:
                raise ForbiddenError(message="Triage navigation is restricted to the patient.",
                                     code="FORBIDDEN_TRIAGE_SESSION_ACCESS")
            session = load_navigation_session(db, request, patient.id)
            disposition = session.effective_disposition
            if disposition != TriageDisposition.OUTPATIENT_NAVIGATION_ALLOWED:
                emergency = disposition == TriageDisposition.EMERGENCY_ESCALATION
                guidance = "EMERGENCY SAFETY NOTICE: " + EMERGENCY_GUIDANCE if emergency else HUMAN_REVIEW_GUIDANCE
                return DoctorRecommendationResponse(
                    recommendations=[], status="EMERGENCY_ESCALATION" if emergency else "TRIAGE_NAVIGATION_BLOCKED",
                    message=guidance, applied_hospital_id=hospital_id, total_eligible_doctors=0,
                    is_emergency_escalation=emergency, escalation_notice=guidance, disposition=disposition,
                    urgency=session.assessment.urgency if session.assessment else None,
                )
            assessment = require_outpatient_navigation(session)
            if target_specialty_id and target_specialty_id != assessment.recommended_specialty_id:
                raise ConflictError(message="The requested specialty does not match the triage decision.",
                                    code="TRIAGE_SPECIALTY_MISMATCH")
            target_specialty_id = assessment.recommended_specialty_id
            triage_urgency = assessment.urgency
            navigation = {"disposition": disposition, "triage_assessment_id": assessment.id,
                          "triage_revision": session.revision}
            if triage_urgency == TriageUrgency.HIGH:
                escalation_notice = (
                    "HIGH CLINICAL URGENCY: Your reported symptoms indicate elevated clinical urgency. "
                    "Please schedule a prompt / urgent consultation with the recommended clinical specialty. "
                    "Absence of red-flag symptoms does not guarantee safety. If your condition "
                    "worsens suddenly, seek immediate emergency medical care."
                )

        # Specialty is mandatory for recommendation
        if not target_specialty_id:
            raise ConflictError(
                message="Either specialty_id or a valid triage_session_id with a recommended specialty must be provided",
                code="MISSING_SPECIALTY_REQUIREMENT",
            )

        specialty = specialty_repo.get(db, target_specialty_id)
        if not specialty:
            raise NotFoundError(
                message=f"Specialty with id '{target_specialty_id}' not found",
                code="SPECIALTY_NOT_FOUND",
            )

        # 3. Stage A: Hard Eligibility Filtering
        # Doctor must be active, belong to the target hospital, and hold the required specialty
        candidate_doctors = doctor_repo.filter_doctors(
            db,
            hospital_id=hospital_id,
            specialty_id=target_specialty_id,
            is_active=True,
        )

        candidate_doctors = [doc for doc in candidate_doctors if doctor_matches_specialty(doc, target_specialty_id)]

        # Filter by clinic station intake status:
        # A physician whose clinic station is paused is not currently accepting new triage intakes.
        candidate_doctors = [
            d for d in candidate_doctors
            if system_setting_service.get_doctor_intake_status(db, d.id)
        ]

        # Filter by consultation mode if requested
        if request.consultation_mode:
            req_mode = request.consultation_mode.strip().lower()
            if req_mode in ["in_person", "teleconsultation"]:
                candidate_doctors = [
                    d
                    for d in candidate_doctors
                    if d.consultation_mode == "both" or d.consultation_mode == req_mode
                ]

        # Filter by availability if explicitly required
        if request.require_availability:
            target_date = request.appointment_date or datetime.now(timezone.utc).date()
            available_candidates = []
            for doc in candidate_doctors:
                try:
                    avail = appointment_service.get_doctor_availability(
                        db, doc.id, target_date
                    )
                    open_slots = [s for s in avail.slots if s.is_available]
                    if len(open_slots) > 0:
                        available_candidates.append(doc)
                except Exception:
                    pass
            candidate_doctors = available_candidates

        # Handle zero eligible doctors explicitly
        if not candidate_doctors:
            return DoctorRecommendationResponse(
                recommendations=[],
                status="NO_ELIGIBLE_DOCTORS",
                message="No eligible doctors were found matching the required specialty and consultation constraints.",
                applied_specialty_id=target_specialty_id,
                applied_specialty_name=specialty.name,
                applied_hospital_id=hospital_id,
                total_eligible_doctors=0,
                **navigation,
                escalation_notice=escalation_notice,
                urgency=triage_urgency,
            )

        # 4. Stage B: Explainable Scoring & Ranking
        ranked_recommendations = self.ranking_provider.rank_doctors(
            db=db,
            eligible_doctors=candidate_doctors,
            target_specialty_id=target_specialty_id,
            request=request,
            wait_provider=self.wait_provider,
        )

        return DoctorRecommendationResponse(
            recommendations=ranked_recommendations,
            status="SUCCESS",
            message=f"Successfully matched and ranked {len(ranked_recommendations)} doctor(s) for {specialty.name}.",
            applied_specialty_id=target_specialty_id,
            applied_specialty_name=specialty.name,
            applied_hospital_id=hospital_id,
            total_eligible_doctors=len(candidate_doctors),
            **navigation,
            escalation_notice=escalation_notice,
            urgency=triage_urgency,
        )


doctor_recommendation_service = DoctorRecommendationService()
