# Authorization verification

**PARTIALLY_VERIFIED.** Synthetic local API and JWT tests exercised the relevant controls. Live Supabase and deployed authorization are pending. No project was contacted.

| Boundary | Local evidence |
|---|---|
| Patient ownership | tests/api/test_phase05_triage_invariants.py and test_triage_api.py verify owner and cross-patient behavior for linked triage. The report tests also deny another patient. |
| Clinician and hospital boundary | tests/api/test_pre_consultation_report.py verifies same-hospital assigned clinician access, no-relationship clinician denial, and cross-hospital clinician denial. The report route requires an active clinician with a qualifying booking linked to the session or an in-progress consultation. |
| Administrator report access | Same- and cross-hospital synthetic administrators are denied by the existing report route. A broad administrative report purpose has not been configured. |
| Matching and booking | test_doctor_recommendation.py and the Phase 0.5 invariant suite verify ownership, emergency blocking and stale assessment/revision rejection. A new test in tests/api/test_phase06a_infrastructure.py specifically pairs a legitimate same-hospital patient's own booking identity with another patient's session. The linked endpoint returns 403. |
| Independent booking | Phase 0.5's emergency-linked enforcement test also verifies successful standalone booking. Automated triage linkage remains distinct. |

backend/app/core/security.py validates algorithm, signature, expiry, and subject. It uses effective JWKS for supported asymmetric algorithms and checks issuer for configured Supabase. Audience enforcement is optional and no explicit audience was present in local settings. backend/app/core/dependencies.py derives authoritative application role and activity from the DB profile. Local checks used synthetic tokens, patched JWKS where applicable, and SQLite profiles. They do not establish tenant configuration, real token rotation or production boundary behavior.

For staging, explicitly designate a disposable Supabase project, database, and synthetic users for patient owner, different patient, assigned clinician, unassigned clinician, cross-hospital clinician and administrator. Set the staging URL and key material, expected issuer/JWKS, expected audience, and application database in staging only. Test fresh/expired tokens, wrong issuer/audience, mismatched roles and refresh, then rerun the API matrix with both healthcare tenants. Verify intended admin policy with the organization before changing it. See [test results](06_TEST_RESULTS.md).
