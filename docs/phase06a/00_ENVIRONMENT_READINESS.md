# Phase 0.6A environment readiness

**PARTIALLY_VERIFIED.** Target is D:\medcon5. HEAD is c72b28b0fd57ac55d8b673c221426c5b2ec863c3 and Phase 0.5 remains in the working tree. Its migration, session disposition, optimistic versioning, receipt uniqueness and linked-booking rules were present. The prior reports and log were read and preserved.

| Component | Observed availability |
|---|---|
| Python and app dependencies | Python 3.13.5, FastAPI 0.138.1, Uvicorn 0.49.0, SQLAlchemy 2.0.52, pytest 9.1.1 |
| Frontend | Node 22.18.0, npm 11.6.0, Next 16.3.4, React 19.2.8, TypeScript 5.9.3, Supabase JS 2.116.0 |
| Alembic and PostgreSQL drivers | Alembic 1.19.2, psycopg2-binary 2.9.10, asyncpg 0.31.0. The application normalizes PostgreSQL URLs to sync psycopg2. |
| Native PostgreSQL | psql, postgres, pg_ctl, initdb and pg_isready were not found. No matching Windows service or standard install directory appeared, and discovery found no listener on 5432/5433. No independently designated disposable PG endpoint was provided. |
| Containers | Docker, Compose and Podman commands and matching services were not found. The WSL launcher is present, but reports that the subsystem is not installed. |
| Supabase | Backend configuration and effective JWKS settings are present. Audience validation is not configured locally. No explicitly designated disposable project was available. |
| Gemini | Google Gen AI SDK 2.10.0 and a non-example backend key setting were detected. This only establishes local configuration presence. No authorization, approved budget or designated key for a live smoke test was available. |

No credential values were printed. The configured application database and external providers were not contacted. Tool detection used Get-Command, service and standard-directory inspection, listener inspection, and the WSL list command.

## Minimum manual setup

Use a dedicated local PostgreSQL cluster or an approved local container engine. The test harness requires a role with CREATEDB against the local maintenance database and an explicit loopback port. It creates a new random database for each integration case and drops only that database during fixture cleanup.

If Docker is approved and running, the following is one disposable example from PowerShell. It will pull a PostgreSQL image if one is absent. Keep this listener isolated from any real environment.

~~~powershell
$env:POSTGRES_PASSWORD = [guid]::NewGuid().ToString('N')
docker run --rm --detach --name careroute-phase06a-pg --publish 127.0.0.1:55432:5432 --env POSTGRES_PASSWORD postgres:16
docker exec careroute-phase06a-pg pg_isready -U postgres
$env:PHASE06A_PG_ADMIN_URL = "postgresql://postgres:$($env:POSTGRES_PASSWORD)@127.0.0.1:55432/postgres"
Push-Location backend
try { python -m pytest -q -ra tests/integration/test_phase06a_postgresql.py } finally { Pop-Location }
Remove-Item Env:PHASE06A_PG_ADMIN_URL, Env:POSTGRES_PASSWORD
docker stop careroute-phase06a-pg
~~~

Do not substitute the application DATABASE_URL. For a native local installation, use the same test command and replace the generated URL with the dedicated cluster's loopback maintenance URL. See [Docker and provider readiness](04_DOCKER_AND_PROVIDER_READINESS.md) and [authorization staging setup](03_AUTHORIZATION_VERIFICATION.md).
