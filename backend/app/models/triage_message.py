from datetime import datetime, timezone
from typing import TYPE_CHECKING, Optional
import uuid
from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base

if TYPE_CHECKING:
    from app.models.triage_session import TriageSession


class TriageMessage(Base):
    """Represents a conversational message turn within a patient triage session."""

    __tablename__ = "triage_messages"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    session_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("triage_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sender: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        comment="patient or assistant",
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    turn_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    extracted_evidence: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="JSON-serialized extracted clinical evidence payload",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # Relationships
    session: Mapped["TriageSession"] = relationship("TriageSession", back_populates="messages")


class TriageTurnReceipt(Base):
    """Identifies an atomically committed turn and its retry result."""

    __tablename__ = "triage_turn_receipts"
    __table_args__ = (UniqueConstraint("session_id", "turn_index", name="uq_triage_turn_index"),)

    session_id: Mapped[str] = mapped_column(
        ForeignKey("triage_sessions.id", ondelete="CASCADE"), primary_key=True,
    )
    request_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    turn_index: Mapped[int] = mapped_column(Integer, nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    response: Mapped[dict] = mapped_column(JSON, nullable=False)
