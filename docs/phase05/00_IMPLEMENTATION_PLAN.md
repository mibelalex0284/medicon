# Phase 0.5 implementation plan

## Baseline

HEAD is c72b28b0fd57ac55d8b673c221426c5b2ec863c3 on main. The only pre-existing workspace changes are the ten Phase 0 reports. The audit describes a Next.js App Router with a FastAPI, SQLAlchemy and Alembic backend. Conversation and questionnaire routes share sessions and assessments. The Next.js client guide was reviewed for browser-only draft state.

Local synthetic reproduction confirmed SAFE-03: a model ESCALATE proposal returned EMERGENCY_RED_FLAG with a false stored emergency boolean and a specialty. SAFE-02 reproduction returned an uncertainty flag for a recognized uncertain phrase and lost it during replay. A first probe used an out-of-vocabulary phrase and confirmed the separate coverage gap. No live service was involved.

Pre-change isolated pytest collected 396 cases in 21.55 s, with 385 passed, one admin CLI fixture failure and ten live Gemini skips. Node collected and passed 155 tests in 1.70 s. TypeScript passed.

## Design and sequence

1. Persist a canonical session disposition, durable ambiguity records and a revision. Centralize the legacy output projections. Reuse the existing questionnaire and conversational entry points. Preserve ordinary scoring, and make emergency and unresolved critical ambiguity higher-priority gates.
2. Store a versioned turn receipt and flush both messages, disposition and assessment in the same transaction. Use optimistic version checks with a uniqueness backstop. Keep database locks away from provider calls. Lock the session only during linked booking validation and insertion.
3. Carry session and assessment revision across the triage UI, matching and booking. Keep standalone appointment entry points distinct. Remove browser health-text duplication and restrict clinical reports to an evidenced care relationship.
4. Repair test isolation, isolate deployment from historical classifier artifacts, add targeted regression tests, and run the complete local suites.

Modify backend triage models, schemas, repositories, services, routers and Alembic revisions, plus doctor and appointment validation and their existing clients. Use the existing patient pages and shared authentication. Clinical wording changes are limited to clarification and guidance; independent clinical review remains pending.

## Migration and compatibility

Use an additive reversible migration for session revision, disposition and ambiguity state, plus receipt and optional booking linkage. Legacy positive red flags remain emergencies. Other historical terminal decisions are conservatively blocked pending review. Legacy workflow flags remain compatibility projections. Request UUIDs are additive for old conversational clients; the browser will send one per draft. Linked booking requires a current session/assessment revision. Existing standalone bookings continue without triage linkage. PostgreSQL behavior needs separate disposable integration verification.

## Frozen baseline

See completeness-baseline.json. No thresholds were selected from evaluation data. Source is the audited question selector and stopping policy, with the default turn limit from backend configuration.
