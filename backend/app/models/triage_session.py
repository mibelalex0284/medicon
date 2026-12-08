import datetime
import enum
import uuid
from typing import TYPE_CHECKING, List, Optional
from sqlalchemy import DateTime, Enum, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.patient import Patient
    from app.models.triage_answer import TriageAnswer
    from app.models.triage_assessment import TriageAssessment
    from app.models.triage_message import TriageMessage



class TriageSessionStatus(str, enum.Enum):
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    ESCALATED = "ESCALATED"
    ABANDONED = "ABANDONED"


class TriageDisposition(str, enum.Enum):
    IN_PROGRESS = "IN_PROGRESS"
    CLARIFICATION_REQUIRED = "CLARIFICATION_REQUIRED"
    HUMAN_REVIEW_REQUIRED = "HUMAN_REVIEW_REQUIRED"
    EMERGENCY_ESCALATION = "EMERGENCY_ESCALATION"
    OUTPATIENT_NAVIGATION_ALLOWED = "OUTPATIENT_NAVIGATION_ALLOWED"


class TriageSession(Base, TimestampMixin):
    """Represents a structured patient triage interaction."""

    __tablename__ = "triage_sessions"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    patient_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("patients.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status: Mapped[TriageSessionStatus] = mapped_column(
        Enum(TriageSessionStatus, name="triage_session_status", native_enum=False),
        default=TriageSessionStatus.IN_PROGRESS,
        nullable=False,
        index=True,
    )
    disposition: Mapped[TriageDisposition] = mapped_column(
        Enum(TriageDisposition, native_enum=False, length=40),
        default=TriageDisposition.IN_PROGRESS, nullable=False,
    )
    revision: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    critical_ambiguities: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)

    __mapper_args__ = {"version_id_col": revision}

    @property
    def effective_disposition(self) -> TriageDisposition:
        assessment = self.assessment
        if self.disposition == TriageDisposition.EMERGENCY_ESCALATION:
            return TriageDisposition.EMERGENCY_ESCALATION
        if assessment and assessment.red_flag_detected:
            # Any inconsistent historical record must fail closed.
            return TriageDisposition.HUMAN_REVIEW_REQUIRED
        if self.disposition == TriageDisposition.OUTPATIENT_NAVIGATION_ALLOWED:
            if (
                self.status == TriageSessionStatus.COMPLETED
                and assessment and assessment.recommended_specialty_id
                and not assessment.needs_escalation
                and all(item.get("resolved") is True for item in self.critical_ambiguities or [])
            ):
                return self.disposition
        elif self.status == TriageSessionStatus.IN_PROGRESS and assessment is None and self.disposition in (
            TriageDisposition.IN_PROGRESS, TriageDisposition.CLARIFICATION_REQUIRED,
        ):
            return self.disposition
        return TriageDisposition.HUMAN_REVIEW_REQUIRED

    def apply_disposition(self, disposition: TriageDisposition) -> None:
        self.disposition = disposition
        if disposition in (TriageDisposition.IN_PROGRESS, TriageDisposition.CLARIFICATION_REQUIRED):
            self.status = TriageSessionStatus.IN_PROGRESS
            self.completed_at = None
        else:
            self.status = (
                TriageSessionStatus.COMPLETED
                if disposition == TriageDisposition.OUTPATIENT_NAVIGATION_ALLOWED
                else TriageSessionStatus.ESCALATED
            )
            self.completed_at = datetime.datetime.now(datetime.timezone.utc)

    original_input: Mapped[str] = mapped_column(Text, nullable=False)
    confirmed_input: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    language: Mapped[str] = mapped_column(String(10), default="en", nullable=False)
    started_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.datetime.now(datetime.timezone.utc),
        nullable=False,
    )
    completed_at: Mapped[Optional[datetime.datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Relationships
    patient: Mapped["Patient"] = relationship("Patient")
    answers: Mapped[List["TriageAnswer"]] = relationship(
        "TriageAnswer", back_populates="triage_session", cascade="all, delete-orphan"
    )
    messages: Mapped[List["TriageMessage"]] = relationship(
        "TriageMessage", back_populates="session", cascade="all, delete-orphan", order_by="TriageMessage.turn_index"
    )
    assessment: Mapped[Optional["TriageAssessment"]] = relationship(
        "TriageAssessment", back_populates="triage_session", uselist=False, cascade="all, delete-orphan"
    )

