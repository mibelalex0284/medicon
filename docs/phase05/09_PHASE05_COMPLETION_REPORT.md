# Phase 0.5 completion report

## Engineering changes

- SAFE-03 and SAFE-04. The owned session stores one disposition and revision. A model concern leads to human review. Confirmed emergency responses clear the automated specialty. Refresh, matching and triage-linked booking use the stored decision. Legitimate standalone appointments still work.
- SAFE-02 and SAFE-06. Critical ambiguity and its source survive replay. Controlled answers update or resolve the relevant record. Unresolved and contradictory evidence cannot unlock outpatient navigation. The provider schema and evidence journal retain original polarity, supported text offsets, and temporal context when available.
- SAFE-05. Patient and assistant messages, evidence, assessment and receipt commit together. Tests cover duplicate and conflicting request IDs, stale revisions, concurrent SQLite writers and injected write failures. A known emergency still produces guidance if the turn cannot be saved. When storage works after rollback, the emergency marker blocks outdated authorization.
- SAFE-01. Independent text screening runs before Gemini. Provider errors, unsupported escalation/completion, and missing evidence lead to a blocked or inconclusive result. Actual upstream behavior awaits separate verification.
- SEC-02, SEC-04 and SEC-05. Clinician reports require ownership or a treatment relationship. URL and unnecessary browser health-text storage are removed and operational diagnostics no longer include the reviewed sensitive strings. Administrative report access requires an approved policy. Clinician-entered clinical records are preserved.
- TEST-01 and TEST-02. CLI dry run and JWT signing fixtures are isolated. DIS-02. Historical classifier assets and dependencies are retained for offline research and taken out of the operational build input. Application startup confirmed no prediction route and 223 evidence concepts.

## Schema and API

Migration 24d87e5b981a adds session disposition, revision and ambiguity storage, a turn receipt table, and appointment linkage columns. It maps known historical emergencies and routes uncertain historical decisions to review. The Phase 0.5 migration upgrade/downgrade and full SQLite upgrade were verified, and PostgreSQL SQL was generated offline. No production database migration was performed.

The existing messages endpoint accepts an optional request UUID and returns disposition, revision and whether the turn was saved. The browser sends a stable UUID for each in-page retry. Session details return the same canonical disposition. Linked matching carries the assessment ID and revision, and linked booking rejects stale or blocked decisions. The existing routes for standalone appointments stay separate. See [schema and transaction details](03_TRANSACTION_AND_IDEMPOTENCY.md) and [navigation enforcement](04_MATCHING_AND_BOOKING_ENFORCEMENT.md).

## Verification and pending gates

See [test results](08_TEST_RESULTS.md) for the final local run and commands. Real PostgreSQL locking and migration behavior, a Docker image build, real provider behavior and qualified clinical review remain external gates. Provider source matching is limited to grounded lexical/structured checks. A total database outage prevents durable recording of a recognized warning, so recovery still requires reconciliation at the operational level. No voice, retrieval or advanced research component was implemented.

The next phase should verify the migration, emergency concurrency and authorization in disposable PostgreSQL/Supabase staging and obtain independent bilingual clinical review before deploying affected patient pathways.

## Phase documents

1. [Implementation plan](00_IMPLEMENTATION_PLAN.md)
2. [Disposition architecture](01_DISPOSITION_ARCHITECTURE.md)
3. [Critical ambiguity](02_CRITICAL_AMBIGUITY.md)
4. [Transactions and idempotency](03_TRANSACTION_AND_IDEMPOTENCY.md)
5. [Matching and booking](04_MATCHING_AND_BOOKING_ENFORCEMENT.md)
6. [Frontend and provider safety](05_FRONTEND_AND_PROVIDER_SAFETY.md)
7. [Security and privacy](06_SECURITY_AND_PRIVACY.md)
8. [Research baseline and data policy](07_RESEARCH_BASELINE_AND_DATA_POLICY.md)
9. [Verification results](08_TEST_RESULTS.md)
10. [Implementation log](log.txt)
