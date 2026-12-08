# Phase 0.5 verification results

## Final run

| Scope | Collected | Passed | Failed | Skipped | Errors | Duration |
|---|---:|---:|---:|---:|---:|---|
| Phase 0 backend baseline, rerun before code changes | 396 | 385 | 1 | 10 | 0 | 21.55 s |
| Phase 0.5 backend | 416 | 406 | 0 | 10 | 0 | 25.62 s |
| Phase 0 frontend baseline, rerun before code changes | 155 | 155 | 0 | 0 | 0 | 1.70 s |
| Phase 0.5 frontend | 159 | 159 | 0 | 0 | 0 | 0.83 s |
| TypeScript | — | exit 0 | — | — | — | — |

The suite collected 20 additional backend and four additional frontend cases. Ten opt-in Gemini tests were skipped. Backend warnings were the existing Starlette and synthetic HS256 fixture warnings. Node emitted a module-type warning. The pre-change backend failure was the admin CLI dry-run DB fixture; it now passes without modifying the production security rules.

## Coverage and methods

- SAFE-01 through SAFE-06. New backend coverage in backend/tests/api/test_phase05_triage_invariants.py includes confirmed emergency and refresh, model escalation, unresolved/contradictory evidence, persistence across a new database session, cap and refusal, grounded versus unmentioned negative evidence, controlled correction, stale revision, exact retry and conflicting retry, concurrent SQLite writes, injected message and assessment failures, provider timeout/quota/malformed response, missing catalog, and insufficient completion.
- SAFE-04, SEC-02. Direct triage-linked matching and booking attempts are exercised with a blocked session. Tests cover successful direct booking and successful current-version linked booking, stale ID/revision, and other-patient access. Existing report tests now verify linked clinician access and denial for an unassigned same-hospital role. Frontend tests in tests/frontend/phase05_triage_safety.test.mjs verify presentation, the draft handoff, refresh and linkage. Node is source/logic verification, not browser automation.
- TEST-01 and TEST-02. The CLI dry-run regression reuses the isolated schema via an injected factory and verifies no row was inserted. JWT timing checks explicitly use a synthetic signing fixture.
- DIS-02. A runtime import constructed OpenAPI and verified no prediction route and 223 indexed evidence records. The app and operational requirements reference none of the classifier packages. Docker packaging inspection verified exclusion of ml/ and research/ from build context. No Docker or PostgreSQL client tools are available.
- Migration 24d87e5b981a. The full Alembic chain upgraded on an in-memory SQLite engine. The migration regression in backend/tests/unit/test_phase05_migration.py verified conservative legacy mappings and downgrade on disposable data. PostgreSQL SQL generation passed offline. Live PostgreSQL application, locking and migration remain pending.

## Reproduction commands

The backend command reuses the offline runner recorded in the original audit, with local fixture configuration enforced in backend/tests/conftest.py. It creates its own in-memory SQLite and temporary test data, permits Windows loopback transport only, and uses inert provider credentials.

~~~powershell
$report = Get-Content -Raw -Encoding UTF8 docs/phase0_audit/07_TEST_AND_SECURITY_REPORT.md
$command = [regex]::Match($report, '(?s)~~~powershell\r?\n(.*?)\r?\n~~~').Groups[1].Value
Push-Location backend
try { & ([scriptblock]::Create($command)); exit $LASTEXITCODE } finally { Pop-Location }
~~~

~~~powershell
$testFiles = Get-ChildItem tests/frontend -Filter '*.test.mjs' | ForEach-Object { $_.FullName }
node --experimental-test-isolation=none --test $testFiles
node node_modules/typescript/bin/tsc --noEmit --incremental false
~~~

From backend/, SQLite migration verification:

~~~powershell
$env:DEBUG='false'
$env:DATABASE_URL='sqlite:///:memory:'
python -m alembic upgrade head
~~~

From backend/, offline SQL generation only:

~~~powershell
$env:DEBUG='false'
$env:DATABASE_URL='postgresql://127.0.0.1/phase05_offline'
python -m alembic upgrade 37d676368ea4:head --sql
~~~

## Interim failures and external gates

The first focused backend run found an import cycle, followed by tests tied to the old emergency and report behavior. After correcting the package boundary, incompatible fixtures were expanded to assert the new safety invariants. An intermediate full suite run identified replay timezone mismatch, an invalid synthetic address, and shortened approved urgency wording. A later run exposed report heading compatibility assertions. The final run includes the fixes and a stricter regression for unrelated negation. These were reported as they occurred in [the append-only log](log.txt).

Neither SQLite concurrency results nor local provider doubles verify production PostgreSQL locking, live model behavior, tenant staging settings or clinical validity. PostgreSQL concurrency and deploy-image verification, a managed Supabase integration check, browser execution and qualified clinical review remain open.
