# 07 — Test execution, security and privacy

## Test isolation

Windows, Python 3.13.5 and Node 22.18.0, using installed dependencies. `backend/tests/conftest.py:14–43` creates an in-memory SQLite fixture engine and overrides the FastAPI request DB dependency. The bootstrap test opens its own service session via `backend/app/cli/admin.py:43`. Before starting pytest, the audit forced the application database to a separate in-memory SQLite database too, set nonproduction provider settings and disabled live Gemini. A Python audit hook blocked non-loopback connections and external DNS while allowing Windows local event-loop sockets. The test setup used synthetic records and did not contact the configured production database or live identity/LLM providers.

| Run | Collected | Passed | Failed | Skipped | Errors | Duration |
|---|---:|---:|---:|---:|---:|---:|
| Backend isolated Phase 0 run | 396 | 385 | 1 | 10 | 0 | 22.82 s |
| Backend intermediate run with alternate test key | 396 | 382 | 4 | 10 | 0 | 23.13 s |
| Frontend Node test suites | 155 | 155 | 0 | 0 | 0 | 0.924 s runner time |
| Initial backend isolation attempt, invalid harness | 396 | 289 | 6 | 10 | 91 | 45.47 s |

The initial wrapper blocked the local sockets required by AnyIO on Windows. Its 91 fixture errors are runner failures, and the corrected wrapper resolved them. A second run used a different synthetic signing value and produced three time-claim signature failures. The final run enabled the repository's built-in development fixture and those tests passed. All ten skips were opt-in Gemini live cases. TypeScript passed with exit code 0. A separate local smoke check constructed OpenAPI with eight triage paths, zero prediction paths and 223 active catalog entries. A synthetic provider escalation produced the emergency stop reason with no prior emergency flag, then persisted `red_flag_detected=false` and a specialty in the finalizer. See [04](04_TRIAGE_AND_SAFETY_AUDIT.md).

| ID · severity · status | Failure and source | Verification, limitation and remediation |
|---|---|---|
| TEST-01 · MEDIUM · BROKEN | `backend/tests/api/test_admin_registration_control.py:261–274` expects admin bootstrap dry run to succeed. `backend/app/cli/admin.py:43–71` opens global `SessionLocal` outside the overridden fixture. | Actual run failed with SQLite `no such table: profiles`. The safe global in-memory DB has no test schema. Provisioning against a migrated disposable database remains unverified. Make CLI tests bind the isolated schema. |
| TEST-02 · MEDIUM · PARTIALLY_IMPLEMENTED | Three time-claim tests at `backend/tests/unit/test_security.py:379–435` sign with a fixed development key while `backend/app/core/security.py:82–97` prefers configured signing material. | `test_clock_skew_iat_within_leeway_succeeds`, `test_clock_skew_iat_beyond_leeway_fails` and `test_expired_token_strictly_rejected_even_within_leeway` failed at signature verification under the separate synthetic runtime key and passed with the repository's development fixture. This verifies config sensitivity without showing a deployed time-claim defect. Make the test signing dependency explicit. |
| TEST-03 · HIGH · BLOCKED | `backend/tests/unit/test_gemini_live.py:26–40,88–202` is opt-in. Live Supabase/JWKS/provisioning is external. `test_database_config.py:74–80` tests engine construction without connection. | No live provider, PostgreSQL, browser audio or production build result. Use disposable configured staging and synthetic data for these checks. |

### Commands

`backend/README.md:80–85` documents `pytest -v`. The executed Phase 0 command follows. Secret material is excluded, including the inert test-only signing value.

From `D:\medcon5\backend`:

~~~powershell
$env:DATABASE_URL='sqlite:///:memory:'
$env:ENVIRONMENT='development'
$env:DEBUG='false'
$env:SUPABASE_URL='https://phase0-audit.invalid'
$env:SUPABASE_JWKS_URL='https://phase0-audit.invalid/auth/v1/.well-known/jwks.json'
$env:SUPABASE_ANON_KEY='phase0-test-only-anon'
$env:SUPABASE_SERVICE_ROLE_KEY='placeholder'
$env:SUPABASE_JWT_SECRET=' '
$env:GEMINI_API_KEY='placeholder'
$env:RUN_LIVE_GEMINI_TESTS='false'
$env:PYTHONDONTWRITEBYTECODE='1'
@'
import sys
import pytest

loopback = ("127.0.0.1", "::1", "localhost")

def prevent_external_network(event, args):
    if event == "socket.connect":
        address = args[1]
        if not isinstance(address, tuple) or address[0] not in loopback:
            raise OSError("Phase 0 external network disabled")
    if event in ("socket.getaddrinfo", "socket.gethostbyname") and args[0] not in (None, *loopback):
        raise OSError("Phase 0 external DNS disabled")

sys.addaudithook(prevent_external_network)
raise SystemExit(pytest.main(["-q", "-ra", "--tb=short", "-p", "no:cacheprovider"]))
'@ | python -
~~~

In the final run, whitespace is normalized away so the application uses its built-in development signing fixture. The intermediate run set a distinct inert synthetic HMAC value instead. The first run used the same SQLite setup with `https://your-project.invalid`, its example JWKS path and a placeholder anon value. The initial command was:

~~~powershell
python -c "import socket, pytest; deny = lambda *args, **kwargs: (_ for _ in ()).throw(OSError('Phase 0 outbound sockets disabled')); socket.socket.connect = deny; socket.socket.connect_ex = deny; raise SystemExit(pytest.main(['-q','-ra','--tb=short','-p','no:cacheprovider']))"
~~~

From `D:\medcon5`:

~~~powershell
$testFiles = Get-ChildItem tests/frontend -Filter '*.test.mjs' | ForEach-Object { $_.FullName }; node --experimental-test-isolation=none --test $testFiles | Select-Object -Last 12; exit $LASTEXITCODE
node node_modules/typescript/bin/tsc --noEmit --incremental false
~~~

Node warned about an unspecified module type. Pytest warnings included deprecated Starlette status names and short test HMAC keys in fixtures. Historical reports and prior-turn runs are outside these counts. No production database, secrets or patient records were used.

## Security and privacy findings

| ID · severity · status | Source and observed behavior | Method, limits and remediation |
|---|---|---|
| SEC-01 · HIGH · PARTIALLY_IMPLEMENTED | `backend/app/core/security.py:28–166` verifies an algorithm allowlist, signatures, required `exp` and `sub`, issuer when Supabase is configured and audience when configured. `core/dependencies.py:33–137` resolves active roles and hospital membership from local profiles. | Static review and local auth/API tests, including passing expiry and clock-skew cases with the built-in fixture. Deployment issuer/audience policy and key rotation UNKNOWN. Pin expected claims and allowed algorithms, and retire legacy tokens when migration permits. Verify live identity only in staging. |
| SEC-02 · HIGH · PARTIALLY_IMPLEMENTED | `backend/app/api/v1/triage.py:162–229` enforces patient ownership. Report access for doctors/admins uses hospital membership and does not require an assigned encounter. The fallback references `patient_repo` without import at line 207 if the patient relationship is missing. `patients.py:68–106` likewise allows some hospital-wide access. | Authorization trace and `test_pre_consultation_report.py:245–315`. The missing-relation fallback is a static finding, and actual tenant policy is unverified. Enforce treatment relationship or permitted admin purpose and audit accesses. |
| SEC-03 · HIGH · IMPLEMENTED_NOT_RUNTIME_VERIFIED | `backend/app/db/session.py:7–31` connects using an application account. The tracked Alembic schema does not establish row-level security, least-privilege grants or retention jobs. | Repository migration review and SQLite tests. Deployed roles, transport/storage encryption, backups and retention UNKNOWN. Verify least-privilege policy and deploy retention/deletion controls in staged PostgreSQL. |
| SEC-04 · HIGH · PARTIALLY_IMPLEMENTED | `src/app/patient/find-care/page.tsx:43–49` stores concerns in session storage and URL query. `triage/page.tsx:133–144,203–208` reads/caches concerns. `src/services/triage/index.ts:96–127` copies bearer tokens into browser storage. `backend/app/models/triage_message.py:27–41` persists concern and evidence text. | Static review and fake frontend/API tests. Actual browser retention, referrers and logs not measured. Keep concerns out of URLs, limit browser persistence, review token lifecycle and CSP, and set transcript retention. |
| SEC-05 · HIGH · PARTIALLY_IMPLEMENTED | `backend/app/services/llm/gemini.py:740–751,1474–1497` transmits supplied concerns/recent dialogue. `gemini.py:308–427` logs operational metadata and diagnostics. `orchestrator.py:526–528` logs shortcut text and `backend/app/cli/admin.py:70–96` can log identity details. | Static review and failure-log unit tests. Provider retention, region and production log configuration UNKNOWN. Minimize identifiers and history, remove patient/identity values from diagnostics, and document processing and secure decision provenance. |
| SEC-06 · HIGH · PARTIALLY_IMPLEMENTED | `backend/app/main.py:41–48` configures origins with credentials and all methods/headers. `backend/app/schemas/triage.py:9–11,74–75` bounds text but no app-level triage rate limiter surfaced. `core/config.py:113–150` checks production settings. `.env.example` and `backend/.env.example` separate browser and server configuration. | Static and API checks. Deployed CORS, TLS, throttling and secrets rotation UNKNOWN. Review production origins and gateway controls, cap per-patient/provider concurrency and validate credential separation. |
| SEC-07 · HIGH · NOT_IMPLEMENTED | No audio route or storage policy appears in `backend/app/api/v1/router.py` or `backend/app/schemas/triage.py`. Future ASR adds untrusted media, sensitive audio and possible provider transfer. | Source search and architecture review. No existing upload security tests. Authorize speech operations, bound size/duration and decode resources, validate actual media types and clean buffers on failure/cancel. Default to no raw audio retention. Research capture needs separate consent and controls. |
| SEC-08 · HIGH · PARTIALLY_IMPLEMENTED | `gemini.py:714–751,1445–1497` includes user text alongside system constraints and structured responses. `question_selector.py:123–269` applies heuristic validation. | Source review and provider-double tests. Broad injection resistance and confidence calibration UNKNOWN. Treat transcript and future retrieval as untrusted, enforce output intents, source-linked evidence and reviewed high-risk wording. |

Tests and application code were left unchanged. No dependencies, migrations or production writes were required.
