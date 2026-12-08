# Matching and booking enforcement

Findings SAFE-03 and SAFE-04. Earlier matching checked the assessment emergency boolean and could still compute or return ranked doctors. Earlier bookings carried no triage decision link. The doctor-selection page could substitute a stored specialty for the missing session.

The triage workflow now requests matching with navigation_source=triage and a session. Both presence of any linkage field and the explicit source invoke authorization checks, so omission of one field cannot convert that workflow into ordinary direct specialty discovery. Matching requires current patient ownership and an outpatient decision; its result includes assessment ID and revision. An omitted revision on matching means resolve the current assessment, while any supplied revision must match. Emergency and other blocked results contain zero candidates and no specialty.

Booking requires the current session ID, assessment ID and revision. Under a short session lock, the service repeats the disposition, ownership, hospital and specialty checks. The same primary specialty eligibility predicate is used for ranking and booking. The three booking linkage columns preserve the applied decision for auditing. Generic appointment requests without triage context remain separate. In the absence of linkage the server cannot infer that a standalone request originated elsewhere; such a request is never presented by the triage UI as approved navigation.

Changes include schemas/{triage,doctor_recommendation,appointment}.py, services/{triage_navigation,doctor_recommendation_service,appointment_service}.py, models/appointment.py, and src/app/patient/{triage,doctors}/page.tsx with their clients. Clinician report context now follows an authorized linked appointment into the consultation response.

Verification covers blocked direct linked requests, a standalone success, authoritative matching, stale assessment/revision and specialty invalidation. See [test results](08_TEST_RESULTS.md). PostgreSQL row locks and deployment policies are pending staging verification.
