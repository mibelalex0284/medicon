"""Add authoritative disposition, turn receipts and booking provenance."""
from alembic import op
import sqlalchemy as sa

revision = "24d87e5b981a"
down_revision = "37d676368ea4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("triage_sessions", sa.Column(
        "disposition", sa.String(40), nullable=False, server_default="IN_PROGRESS",
    ))
    op.add_column("triage_sessions", sa.Column("revision", sa.Integer(), nullable=False, server_default="1"))
    op.add_column("triage_sessions", sa.Column(
        "critical_ambiguities", sa.JSON(), nullable=False, server_default=sa.text("'[]'"),
    ))
    op.execute(sa.text("""
        UPDATE triage_sessions
        SET disposition = CASE
            WHEN EXISTS (SELECT 1 FROM triage_assessments a
                WHERE a.triage_session_id = triage_sessions.id AND a.red_flag_detected = true)
                THEN 'EMERGENCY_ESCALATION'
            WHEN status <> 'IN_PROGRESS'
                OR EXISTS (SELECT 1 FROM triage_assessments a WHERE a.triage_session_id = triage_sessions.id)
                OR EXISTS (SELECT 1 FROM triage_messages m WHERE m.session_id = triage_sessions.id)
                THEN 'HUMAN_REVIEW_REQUIRED'
            ELSE 'IN_PROGRESS'
        END
    """))
    op.create_table(
        "triage_turn_receipts",
        sa.Column("session_id", sa.String(36), sa.ForeignKey("triage_sessions.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("request_id", sa.String(36), primary_key=True),
        sa.Column("turn_index", sa.Integer(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("payload_hash", sa.String(64), nullable=False),
        sa.Column("response", sa.JSON(), nullable=False),
        sa.UniqueConstraint("session_id", "turn_index", name="uq_triage_turn_index"),
    )
    # Keep a historical reference even if a patient later exercises deletion of the session.
    op.add_column("appointments", sa.Column("triage_session_id", sa.String(36), nullable=True))
    op.add_column("appointments", sa.Column("triage_assessment_id", sa.String(36), nullable=True))
    op.add_column("appointments", sa.Column("triage_revision", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("appointments", "triage_revision")
    op.drop_column("appointments", "triage_assessment_id")
    op.drop_column("appointments", "triage_session_id")
    op.drop_table("triage_turn_receipts")
    op.drop_column("triage_sessions", "critical_ambiguities")
    op.drop_column("triage_sessions", "revision")
    op.drop_column("triage_sessions", "disposition")
