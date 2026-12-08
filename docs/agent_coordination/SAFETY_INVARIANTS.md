# CareRoute-X — Safety & Security Invariants

## Clinical & Triage Safety Invariants (Phase 0.5)

1. **No Disease Prediction:** CareRoute-X is a care-navigation and triage-routing system, never a disease prediction or diagnosis system.
2. **Single Authoritative Disposition:** `triage_sessions.disposition` (`TriageDisposition`) + `effective_disposition` is the sole authority for routing. Confirmed emergencies (`EMERGENCY_ESCALATION`) clear automated specialty routing.
3. **Fail-Closed Ambiguity:** Unresolved `critical_ambiguities` or inconsistent historical records (`red_flag_detected = true` without `EMERGENCY_ESCALATION`) must resolve to `HUMAN_REVIEW_REQUIRED` or `EMERGENCY_ESCALATION`—never `OUTPATIENT_NAVIGATION_ALLOWED`.
4. **Atomic Turn & Idempotency:** Patient/assistant `triage_messages`, `triage_assessments`, `triage_sessions.revision`, and `triage_turn_receipts` `(session_id, request_id)` commit together. Conflicting `payload_hash` or stale revisions fail with `TRIAGE_REVISION_CONFLICT`.
5. **Triage-Linked Booking Enforcement:** Triage-linked appointments require matching `triage_session_id`, `triage_assessment_id`, `triage_revision`, `OUTPATIENT_NAVIGATION_ALLOWED`, and row locks (`with_for_update()`) on `TriageSession` and `Doctor`.

## Authentication & Database Safety Invariants

1. **Authoritative DB Role Resolution:** Backend `get_current_user()` resolves `sub` against `profiles.auth_user_id` in PostgreSQL; JWT role claims are never trusted for authorization.
2. **Hospital Tenant Isolation:** `verify_hospital_access()` enforces hospital boundaries for doctors and hospital-scoped admins.
3. **No Destructive Operations on Existing Supabase DB:** Do not run migrations, `DELETE`/`UPDATE`/`INSERT`, RLS changes, or user mutations against the configured Supabase database without explicit owner approval.
4. **No PHI / Credential Exposure:** Never retrieve or log patient records during database inspection, and never print credentials, tokens, or connection strings.
