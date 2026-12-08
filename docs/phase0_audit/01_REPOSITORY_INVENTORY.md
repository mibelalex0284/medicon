# 01 — Repository inventory

Audit snapshot: 3 December 2026. Workspace `D:\medcon5`, branch `main`, commit `c72b28b0fd57ac55d8b673c221426c5b2ec863c3`. `git status --short` was empty before the report directory was created. The scope is the tracked repository and its local test tooling. Generated dependencies, caches, environment values, local database contents, and duplicate binary reports were excluded from detailed inspection. `D:\medcon4` was outside the scope.

## Architecture map

~~~text
Next.js App Router
  (auth) login / registration / account setup → Supabase Auth
  patient / doctor / admin layouts → AuthContext + role-specific pages
  src/services/* → bearer-authenticated HTTP calls
FastAPI app.main → /api/v1 router → auth dependencies and Pydantic contracts
  clinical intake → TriageService + ConversationalTriageOrchestrator
    → Gemini structured evidence and question proposal
    → DDXPlus evidence dictionary + deterministic safety / stopping / specialty
  operations → doctor ranking / appointments / queues / consultation / analytics
  persistence → repositories + SQLAlchemy → PostgreSQL configuration or SQLite default
  backend Auth administration → Supabase Auth Admin API
Offline and historical assets → backend/ml / archived evaluations / reports / public copies
~~~

| Area | Actual inventory and evidence |
|---|---|
| Frontend | Next 16.3.4 App Router, React 19.2.8, TypeScript, Tailwind 4, npm lockfile. `src/app/layout.tsx:2–31` loads Inter and providers. `src/app/(auth)` and `src/app/{patient,doctor,admin}` contain role-specific routes. UI components, hooks, auth context, contracts, and API clients live in `src/{components,hooks,context,types,services}`. `package.json:5–38` has development, build, start and lint scripts, plus Supabase JS and other dependencies. |
| Backend and API | `backend/app/main.py:12–55` assembles FastAPI, lifespan, CORS and API routing. `backend/app/api/v1/router.py:18–42` registers auth/admin/health and hospital, department, specialty, doctor, patient, appointment, queue and triage routers. `backend/app/{schemas,services,repositories,models}` contain validation, workflow and persistence. `backend/app/core` contains configuration, authentication, exceptions and logging. |
| Data model | `backend/app/db/session.py:7–37` uses a synchronous SQLAlchemy engine and request-scoped sessions. `backend/app/core/config.py:12–31,152–158` normalizes PostgreSQL URLs to the sync psycopg2 driver and defaults to SQLite. Alembic includes initial domain tables, triage messages, system settings and consultation notes. `backend/alembic/versions/` and `backend/app/models/` cover hospitals, departments, specialties, profiles, patients, doctors, schedules, appointments, queue entries, consultations, triage sessions/questions/answers/messages/assessments and settings. |
| Authentication | Browser Supabase client and AuthContext in `src/lib/supabase/client.ts` and `src/context/AuthContext.tsx`. Backend `core/security.py:28–166` verifies JWTs and `core/dependencies.py:33–137` resolves DB profiles, roles and hospital checks. `services/supabase_admin_service.py:21–29,75–160` provisions identities with a server-side service role when configured. |
| AI and ML | `backend/app/services/triage/` contains the orchestrator, evidence provider, question selector and stopping policy. `backend/app/services/llm/` contains the Gemini adapter and typed interface. `backend/app/ranking/` contains deterministic MCDA, explanations and wait estimation. `backend/ml/` contains inactive classifier training and research artifacts. See [03](03_DISEASE_DEPENDENCY_AUDIT.md). |
| Datasets and knowledge | Bundled `backend/data/release_evidences.json` is the active DDXPlus evidence file. `backend/ml/data/Symptom2Disease.csv` supports archived disease-classification research. `backend/ml/artifacts/evaluation_metrics.json` and `backend/ml/archive/` contain historical outputs, scripts and backups. `src/services/health/index.ts` is static education content with source and review fields. See [05](05_RAG_AND_LLM_AUDIT.md). |
| Tests | `backend/tests/{api,unit}` with pytest, FastAPI TestClient and SQLite fixtures in `backend/tests/conftest.py:14–42`. `tests/frontend/*.test.mjs` uses Node test assertions, mocked fetch and source checks. `backend/README.md:80–85` documents pytest. See [07](07_TEST_AND_SECURITY_REPORT.md). |
| Configuration and dependencies | Root `.env.example` lists browser-facing variables and `backend/.env.example` lists server-side keys. `backend/app/core/config.py` consumes environment and dotenv settings. `package-lock.json` pins the frontend dependency tree. `backend/requirements.txt` uses minimum-version bounds. Local settings and database files are excluded by ignore rules. |
| Deployment and documentation | `backend/Dockerfile:1–36` builds Python 3.12 and runs Uvicorn with a healthcheck. Next production scripts are in `package.json:5–12`, with generic Vercel instructions in `README.md:32–36`. No tracked CI workflow or deployment manifest surfaced in the tracked-file inventory. `backend/README.md`, `reports/` and root/public architecture reports document earlier phases. Remote deployment configuration and applied migration state were outside the evidence. |

## Findings

**INV-01 · INFORMATIONAL · IMPLEMENTED_NOT_RUNTIME_VERIFIED — Deployment configuration exists.** The Dockerfile and package scripts define startup. PostgreSQL URL configuration and a driver are present. Verification used file inventory and local execution in [07](07_TEST_AND_SECURITY_REPORT.md). A production container build, live database connection, and managed deployment inspection were outside this audit. Verify startup, migration head, and backup/restore with a disposable staging environment.

**INV-02 · MEDIUM · PARTIALLY_IMPLEMENTED — Backend builds can resolve different dependency versions.** `backend/requirements.txt:1–18` specifies lower bounds and `backend/Dockerfile:12–13` installs them at build time. Static manifest review supports the finding. Local tests cover installed versions, with no evidence for future resolution. Lock the deployable backend dependency set and isolate optional research packages after the audit.
