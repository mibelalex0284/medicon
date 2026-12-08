# Phase 0.6A test results

**VERIFIED for local regression execution.** Provider and PostgreSQL live cases were gated. Test collection and passing totals are actual, with Phase 0.5 figures taken from its existing report.

| Run | Collected | Passed | Failed | Skipped | Errors | Duration |
|---|---:|---:|---:|---:|---:|---:|
| Phase 0.5 backend, reported baseline | 416 | 406 | 0 | 10 | 0 | 25.62 s |
| Phase 0.6A backend | 433 | 413 | 0 | 20 | 0 | 28.98 s |
| Focused provider/infra/PostgreSQL module subset | 97 | 87 | 0 | 10 | 0 | 8.39 s |
| Phase 0.5 frontend, reported baseline | 159 | 159 | 0 | 0 | 0 | 0.83 s |
| Phase 0.6A frontend | 159 | 159 | 0 | 0 | 0 | 1.60 s |
| TypeScript | — | exit 0 | — | — | — | 10.38 s |

New tests account for seven local passes and ten PostgreSQL skips. Ten additional skips were the existing opt-in Gemini tests. The full run emitted four known warnings from Starlette status-name deprecation and short synthetic JWT fixtures. Node emitted its existing module-type warning. No existing assertions were changed. An earlier full run, before the standalone database URL guard case was added, passed 412 and skipped 20.

## Exact suite commands

Run from the repository root. This reuses the Phase 0 runner and fixture guards with SQLite in memory, external network disabled for Python clients, and PostgreSQL explicitly unselected.

~~~powershell
$env:PHASE06A_PG_ADMIN_URL=''
$report = Get-Content -Raw -Encoding UTF8 docs/phase0_audit/07_TEST_AND_SECURITY_REPORT.md
$command = [regex]::Match($report, '(?s)~~~powershell\r?\n(.*?)\r?\n~~~').Groups[1].Value
Push-Location backend
try { & ([scriptblock]::Create($command)); exit $LASTEXITCODE } finally { Pop-Location }
~~~

The focused run used the same runner, adding these files to its pytest arguments:

~~~text
tests/unit/test_llm_provider.py
tests/unit/test_gemini_optimization.py
tests/unit/test_gemini_retry_hardening.py
tests/unit/test_phase_3b_6_efficiency.py
tests/api/test_phase06a_infrastructure.py
tests/integration/test_phase06a_postgresql.py
~~~

~~~powershell
$testFiles = Get-ChildItem tests/frontend -Filter '*.test.mjs' | ForEach-Object { $_.FullName }
node --experimental-test-isolation=none --test $testFiles | Select-Object -Last 12
node node_modules/typescript/bin/tsc --noEmit --incremental false
~~~

## Migration and startup commands

From backend/:

~~~powershell
$env:DEBUG='false'
$env:PYTHONDONTWRITEBYTECODE='1'
$env:DATABASE_URL='sqlite:///:memory:'
python -m alembic upgrade head
$env:DATABASE_URL='postgresql://127.0.0.1/phase06a_offline'
python -m alembic upgrade head --sql
python -m alembic downgrade 24d87e5b981a:37d676368ea4 --sql
~~~

The local startup smoke ran FastAPI TestClient with in-memory SQLite and an inert Gemini setting. It confirmed healthy HTTP startup, 223 loaded evidence entries, and no prediction route in OpenAPI. No real PostgreSQL, Docker build, Supabase, Gemini or production database was used. The opt-in PostgreSQL procedure is in [environment readiness](00_ENVIRONMENT_READINESS.md).
