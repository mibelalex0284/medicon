# Database failure analysis

**PARTIALLY_VERIFIED.** Local SQLite fault injection verified fallback and navigation behavior. Real PostgreSQL recovery remains blocked.

| Failure mode | Observed local result |
|---|---|
| DB write fails after independent emergency recognition and fallback storage works | The response preserves emergency guidance, marks persisted=false and identifies PERSISTENCE_UNAVAILABLE. The incomplete turn rolls back. The separate safety update invalidates the prior authorization, and linked booking at the old revision returns a stale-assessment conflict. |
| DB becomes wholly inaccessible at the write | The recognition already performed in the orchestrator still produces emergency guidance with persisted=false. Matching and booking receive an HTTP server error while authoritative verification cannot read the database. The response does not expose the injected error details. |
| DB recovers after every write failed | The old authorized decision may still be present. There is no durable evidence of the failed turn to automatically invalidate it. The test reproduces the retained revision, resubmits the synthetic emergency, then verifies the old linked booking is stale. |
| DB loss before request authorization | The authenticated API may fail before reaching the emergency scanner. The guidance verified here is for an emergency already recognized by the orchestrator. |

Changed verification is in backend/tests/api/test_phase06a_infrastructure.py. No distributed state, application disposition rule or automated outage-reconciliation path was changed. Operational recovery must reconcile detected but unsaved emergencies before trusting an older booking authorization. Previously committed appointments are separate records that require normal operational review. The opt-in PostgreSQL test exercises a transient disconnect via its own scratch-database connection, which is distinct from a whole-server outage. See [test results](06_TEST_RESULTS.md).
