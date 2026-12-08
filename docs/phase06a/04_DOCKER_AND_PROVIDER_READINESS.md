# Docker and external provider readiness

## Container packaging

**PARTIALLY_VERIFIED.** Static inspection used backend/Dockerfile, backend/.dockerignore and backend/requirements.txt. The multi-stage image uses Python 3.12 slim, installs declared dependencies, copies the backend context and launches Uvicorn. The backend build context excludes tests, environment files, local DBs, ml/ and research/. backend/data/release_evidences.json remains in scope. The runtime requirements contain neither scikit-learn, pandas nor joblib. Neither a local build nor an image size was available because Docker is absent.

**Verified defect and localized correction.** With the DB check forced down, the real health endpoint returned HTTP 200 with status degraded and database disconnected. The Dockerfile's old curl -f command accepted that response. The Docker probe now runs backend/scripts/container_healthcheck.py and requires healthy plus connected. The probe uses the configured port and a bounded request. Local regression tests cover connected, disconnected HTTP 200 and transport failure. Public health response semantics remain compatible.

When Docker is available, run from the repository root:

~~~powershell
docker build -t careroute-phase06a -f backend/Dockerfile backend
docker image inspect --format '{{.Size}}' careroute-phase06a
docker run --rm --detach --name careroute-phase06a --publish 127.0.0.1:58000:8000 --env DATABASE_URL=sqlite:///:memory: --env ENVIRONMENT=development careroute-phase06a
Invoke-RestMethod http://127.0.0.1:58000/api/v1/health
docker inspect --format '{{.State.Health.Status}}' careroute-phase06a
docker exec careroute-phase06a python -c "from pathlib import Path; from app.main import app; from app.services.triage.evidence_provider import ddxplus_provider as p; assert p.is_loaded and not any('/predict' in k for k in app.openapi()['paths']); assert not Path('/app/ml').exists() and not Path('/app/research').exists()"
docker stop careroute-phase06a
~~~

Allow the configured probe interval before checking its state. This example checks container readiness and package content using disposable SQLite. The separately gated tests target actual PostgreSQL.

## Gemini

**PARTIALLY_VERIFIED.** backend/app/services/llm/gemini.py initializes the SDK client lazily and reuses it. Required extraction and adaptive question calls have bounded application-level attempts. The adapter separates transient 503/network failures from permanent quota/auth failures and bounds retry waits. It classifies timeouts and returns an inconclusive or blocked outcome where required. The application does not pass an explicit transport timeout in genai.Client. Its actual request deadline and any SDK retries are governed by the installed SDK. Mocked timeout tests therefore do not establish a production per-turn deadline.

The existing provider mock tests were included in the full backend run. Live execution was NOT_EXECUTED. If disposable credentials and spend are approved, use an explicitly selected staging project/model and synthetic input, set a small request/token budget, run one structured-output smoke case, and record latency, outcome and quota telemetry without logging content. See [test results](06_TEST_RESULTS.md).
