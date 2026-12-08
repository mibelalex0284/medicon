# Concurrency verification

**BLOCKED for live PostgreSQL.** The opt-in tests were collected. The tests requiring a live database were skipped because PHASE06A_PG_ADMIN_URL was unset. Existing SQLite concurrency and rollback checks were rerun. These do not establish PostgreSQL behavior.

## Implementation reviewed

- backend/app/models/triage_session.py enables SQLAlchemy version_id_col. The orchestrator's final commit writes the versioned session, assessment, messages and receipt together. A conditional version update is intended to reject a writer that evaluated an older snapshot.
- backend/app/services/triage/orchestrator.py checks a request hash and current revision on replay. Receipt constraints provide a second guard against duplicate request IDs and turn indexes. After optimistic failure the turn is rolled back before receipt lookup and possible replay. Provider evaluation occurs before the commit path, without an explicit session row lock.
- backend/app/services/triage_navigation.py acquires FOR UPDATE on the linked session in the booking transaction before reading its authoritative assessment. Appointment creation commits while that lock is held. Confirmed emergency uses the same session row through its revisioned update. A booking committed before escalation is a historical booking requiring normal operational review. A booking waiting behind an emergency must see the new decision and be rejected.

## Opt-in cases

| Test scenario | Assertions when run on PostgreSQL |
|---|---|
| Same request UUID/content | Two workers use separate sessions and synchronize during extraction. They receive a single committed receipt and the same result. |
| Different UUIDs or conflicting UUID reuse | One committed pair and receipt. Competing revision yields TRIAGE_REVISION_CONFLICT. Conflicting payload reuse yields TURN_ID_REUSED. |
| Duplicate receipt index | Direct constraint check expects PostgreSQL unique violation 23505 and no duplicate. |
| Ordinary update versus confirmed emergency | Pause the ordinary evaluation on its old version, commit the emergency through another connection, then release the ordinary writer. It must fail with a revision conflict and leave emergency disposition intact. |
| Booking versus emergency in both orders | Pause the first committed writer after flush. A third connection observes pg_blocking_pids for the second. Booking-first preserves the earlier appointment. Emergency-first rejects the waiting booking and any later attempt using that revision. |
| Atomic rollback and recovery | After both messages and receipt are flushed, inject a pre-commit failure. Verify no rows or revision changes survived and the same ID can retry. In a separate test, terminate only the connection opened by the test and verify fallback emergency persistence and stale booking rejection after reconnection. |

Source is [the PostgreSQL test module](../../backend/tests/integration/test_phase06a_postgresql.py). It accepts a loopback IP, explicit port/user and maintenance database only. It does not use the project's configured database. See [setup](00_ENVIRONMENT_READINESS.md).
