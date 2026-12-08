# PostgreSQL migration report

**BLOCKED for live PostgreSQL.** No native server, container engine, or independently designated local disposable instance was available. No operation targeted the configured database.

**Executed offline:** Alembic generated PostgreSQL SQL for the full chain from base to 24d87e5b981a and for downgrade to 37d676368ea4. Inspected the generated DDL and migration source.

| Object | Evidence from SQL and source |
|---|---|
| triage_sessions | Non-null disposition String(40), revision Integer, and JSON critical_ambiguities with defaults. Initial migration provides patient and status indexes. |
| triage_turn_receipts | Composite primary key (session_id, request_id). A unique constraint covers (session_id, turn_index). The session foreign key uses ON DELETE CASCADE. PostgreSQL implements the PK and uniqueness backing indexes. |
| appointments | Three nullable reference/revision snapshot columns. The migration deliberately leaves them without FKs so they can record a historical decision even after a session is deleted. |
| Legacy data | True historic red flags map to EMERGENCY_ESCALATION. Existing terminal, assessed or conversational sessions without a confirmed flag map to HUMAN_REVIEW_REQUIRED. Only untouched in-progress sessions retain IN_PROGRESS. |
| Downgrade | Drops the added schema and receipts. Phase 0.5 evidence, receipts and linkage written only to the new columns will be lost on downgrade. The test verifies legacy rows and conservative mapping again after re-upgrading. |

The full upgrade also executed on in-memory SQLite. The existing SQLite migration regression verified conservative legacy mapping and downgrade. Neither confirms the PostgreSQL catalog or transaction behavior.

The opt-in test in backend/tests/integration/test_phase06a_postgresql.py starts at the previous revision, inserts synthetic legacy sessions and assessments, applies 24d87e5b981a, inspects catalog constraints and indexes, calls matching to verify a historic emergency blocks routing, downgrades and re-upgrades, and starts FastAPI with health bound to the scratch database. See [manual setup](00_ENVIRONMENT_READINESS.md).
