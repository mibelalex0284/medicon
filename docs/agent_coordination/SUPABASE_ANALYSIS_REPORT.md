# CareRoute-X — Supabase Architecture and Migration Analysis Report

**Date:** 2026-12-03  
**Workspace:** `D:\medcon5` (`D:\medcon4` untouched)  
**Mode:** Analysis-only (no source code modified, no live database connections, no migrations executed)

---

## Classification Legend

- **VERIFIED:** Directly observed in repository files, configuration structure, or local command output in this session.
- **INFERRED:** Reasoned from verified code/config/documentation without direct live execution.
- **UNKNOWN:** Live database or external service state not yet inspected.
- **BLOCKED:** Execution or verification gated by missing local tooling or required owner approval.

---

## 1. Verified Repository Architecture

### 1.1 Backend Database & Connection Layer (`VERIFIED`)
- **Configuration (`backend/app/core/config.py`):** Uses `pydantic-settings` (`Settings`) loading `backend/.env` and `.env`. `normalize_database_url()` rewrites `postgres://`, `postgresql://`, `postgresql+psycopg://`, and `postgresql+asyncpg://` to `postgresql+psycopg2://` for synchronous SQLAlchemy + Alembic execution.
- **Engine & Pooling (`backend/app/db/session.py`):** Creates a synchronous SQLAlchemy `Engine` with `pool_pre_ping=True` and default `QueuePool` (`pool_size=5`, `max_overflow=10` in SQLAlchemy 2.0), plus `SessionLocal(autocommit=False, autoflush=False)`.
- **Alembic (`backend/alembic/env.py`, `backend/alembic.ini`):** Dynamically injects `normalize_database_url(settings.DATABASE_URL)` at runtime, uses `pool.NullPool` in `run_migrations_online()`, and enables `compare_type=True`.
- **Non-Secret Environment Metadata (`backend/.env` & `.env.local`):**
  - `ENVIRONMENT=development` (`VERIFIED`).
  - `DATABASE_URL` uses scheme `postgresql` targeting a Supabase **Session Pooler** host (`*pooler*.supabase.*`, port `5432`) with no URL query parameters (`sslmode` not explicitly appended) (`VERIFIED`).
  - `SUPABASE_URL`, `SUPABASE_ANON_KEY`, and `SUPABASE_SERVICE_ROLE_KEY` are configured with non-placeholder values; frontend `NEXT_PUBLIC_SUPABASE_URL` matches backend `SUPABASE_URL` (`VERIFIED`).
  - `SUPABASE_JWT_ALGORITHM=ES256`, `SUPABASE_JWT_AUDIENCE` is unset, and `SUPABASE_JWT_SECRET` is unset (`VERIFIED`).
  - **Shell Env Gotcha (`VERIFIED`):** When the host OS shell defines `DEBUG=release`, `Settings()` raises a Pydantic `bool_parsing` `ValidationError` for `DEBUG: bool`.

### 1.2 Supabase Admin & Operational Scripts (`VERIFIED`)
- `backend/app/services/supabase_admin_service.py`: Uses `SUPABASE_SERVICE_ROLE_KEY` against Supabase Auth Admin REST endpoints (`/auth/v1/admin/users`, `/auth/v1/admin/generate_link`) for doctor onboarding, invite link generation, and rollback user deletion.
- `backend/app/db/seed_dev.py`: Seeds synthetic `pat_101` / `doc_202` profiles and mints dev HS256 tokens via `create_access_token()`.
- `backend/scripts/repair_doctor_schedules.py`: Idempotent CLI utility using `SessionLocal()` with `--dry-run` support.
- `backend/scripts/container_healthcheck.py`: Readiness probe requiring `database == "connected"` (fixed in Phase 0.6A).

---

## 2. Expected Database Schema (Repository-Derived vs. Live)

Full column, constraint, index, and relationship inventory is documented in [SUPABASE_SCHEMA.md](file:///D:/medcon5/docs/agent_coordination/SUPABASE_SCHEMA.md).

- **Repository-Derived Schema (`VERIFIED`):** 18 application tables across 5 Alembic migrations (`9c073ec69495` -> `51187874a08b` -> `62991874a08c` -> `37d676368ea4` -> `24d87e5b981a`).
  - **Auth Linkage:** `profiles.auth_user_id` (`String(128)`, unique, indexed) maps Supabase `auth.users.id` to application roles (`user_role`: `PATIENT`, `DOCTOR`, `ADMIN`). No SQLAlchemy FK references `auth.users`.
  - **Org & Staff:** `hospitals` -> `departments` (`uq_department_hospital_code`), `specialties`, `doctors` (`ck_doctor_years_experience`, `ck_doctor_rating_range`, `ck_doctor_rating_count`), `doctor_specialties` (`uq_doctor_specialty`), `doctor_schedules` (`ck_schedule_day_of_week`, `ck_schedule_slot_duration`).
  - **Clinical Flow:** `patients` -> `appointments` -> `queue_entries` (1:1 `appointment_id` unique) -> `consultations` (1:1 `queue_entry_id` & `appointment_id` unique, plus clinical notes fields from `37d676368ea4`).
  - **Triage & Phase 0.5 Additions (`24d87e5b981a`):**
    - `triage_sessions`: adds `disposition` (`String(40)`, default `'IN_PROGRESS'`), `revision` (`Integer`, default `1`, `version_id_col`), `critical_ambiguities` (`JSON`, default `'[]'`).
    - `triage_turn_receipts`: composite PK `(session_id, request_id)`, `session_id` FK `ON DELETE CASCADE`, unique `uq_triage_turn_index(session_id, turn_index)`, `payload_hash`, `response` (`JSON`).
    - `appointments`: adds nullable `triage_session_id`, `triage_assessment_id`, `triage_revision` (intentionally without FKs to preserve booking provenance if a session is deleted).
  - **Enums:** All 6 enums (`user_role`, `question_response_type`, `appointment_status`, `triage_session_status`, `queue_status`, `triage_urgency`, `consultation_status`—plus `TriageDisposition`) use `native_enum=False` (`VARCHAR` + `CHECK`), avoiding PostgreSQL `CREATE TYPE` enum migration lock issues.
- **Live Database Schema (`UNKNOWN`):** Actual tables, columns, `alembic_version`, RLS policies, and constraints in the configured Supabase PostgreSQL instance have not been inspected.

---

## 3. Authentication & Authorization Architecture (`VERIFIED`)

1. **User Login:** Frontend `loginWithCredentials()` (`src/services/auth/index.ts`) calls `supabase.auth.signInWithPassword({ email, password })`.
2. **Supabase Session Creation:** `src/lib/supabase/client.ts` initializes `@supabase/supabase-js` with `persistSession: true`, `autoRefreshToken: true`, `detectSessionInUrl: true`.
3. **Access Token Retrieval:** `AuthService.getAuthToken()` queries `supabase.auth.getSession()` first, caches `access_token` in `localStorage("careroute_auth_token")`, and falls back to `localStorage`/`sessionStorage`.
4. **Backend JWT Validation:** `get_current_user()` (`backend/app/core/dependencies.py`) extracts `Bearer <token>` and calls `decode_jwt_token()` (`backend/app/core/security.py`), which inspects the unverified `alg` header:
   - `ES256`/`RS256` (current Supabase config): fetches public key via cached `PyJWKClient` (`effective_jwks_url`, 1-hour cache).
   - `HS256`: uses `SUPABASE_JWT_SECRET` or, when `ENVIRONMENT != "production"`, a hardcoded dev fallback secret.
   - Enforces `exp`, `sub`, and `iss` (`{SUPABASE_URL}/auth/v1`). `verify_aud` is `False` because `SUPABASE_JWT_AUDIENCE` is unset.
5. **Profile & Role Resolution:** `get_current_user()` queries `profiles` by `Profile.auth_user_id == sub`. Rejects inactive profiles (`403 ACCOUNT_INACTIVE`) and inactive doctors (`403 ACCOUNT_INACTIVE`). Unmapped `sub` receives `role="unregistered"`, `has_profile=False`.
6. **Role Authorization:** `require_patient` (`patient`, `admin`), `require_doctor` (`doctor`, `admin`), `require_admin` (`admin`) reject `has_profile=False` or mismatched roles with `403 INSUFFICIENT_ROLE_PERMISSIONS`.
7. **Hospital-Level Isolation:** `verify_hospital_access(hospital_id, user)` permits global admins (`is_admin and not hospital_id`) and blocks cross-hospital access (`403 CROSS_HOSPITAL_FORBIDDEN`) when `user.hospital_id` differs.
8. **Token Refresh & Logout:** `AuthContext.tsx` subscribes to `supabase.auth.onAuthStateChange`. `TOKEN_REFRESHED` updates `localStorage` and calls `restoreSession()` -> `GET /api/v1/auth/me`. `logout()` calls `supabase.auth.signOut()` and purges `localStorage` (`careroute_user_session`, `careroute_auth_token`) and `sessionStorage` (including triage keys).

### Inconsistencies & Duplications (`VERIFIED`)
- **Duplicated Token Lookup:** `src/services/doctors/index.ts` (lines 239–251) and `src/services/triage/index.ts` (lines 115–132) reimplement `getSupabaseClient().auth.getSession()` + `localStorage`/`sessionStorage` fallback instead of calling `authService.getAuthToken()`.
- **Fail-Open UI Registration Check:** `authService.getRegistrationStatus()` returns `{ patient_self_registration_enabled: true }` on network error (`src/services/auth/index.ts:324`), though `POST /api/v1/auth/complete-patient-profile` still enforces the DB setting server-side.

---

## 4. Migration `24d87e5b981a` Compatibility Analysis

- **Live Migration Status:** **UNKNOWN** (must be checked via `alembic_version` and column/table inspection).
- **Schema Changes (`VERIFIED`):** Adds `triage_sessions.disposition`, `triage_sessions.revision`, `triage_sessions.critical_ambiguities`, creates `triage_turn_receipts`, and adds 3 nullable columns to `appointments`.
- **Dependencies (`VERIFIED`):** `down_revision = "37d676368ea4"`. Requires `triage_sessions`, `triage_assessments`, `triage_messages`, and `appointments` from earlier revisions.
- **Historical Triage State Mapping (`VERIFIED`):**
  - `triage_assessments.red_flag_detected = true` -> `'EMERGENCY_ESCALATION'`
  - Non-`IN_PROGRESS` status, or any existing assessment/message -> `'HUMAN_REVIEW_REQUIRED'` (conservative fail-closed)
  - Untouched `IN_PROGRESS` sessions -> `'IN_PROGRESS'`
- **Existing Data Compatibility Risks (`INFERRED`):**
  - Low risk for `ALTER TABLE ... ADD COLUMN ... DEFAULT ...` on PostgreSQL 11+ (fast metadata-only operation for non-volatile defaults).
  - The `UPDATE triage_sessions SET disposition = CASE ...` backfills every existing row in `triage_sessions`. On a large live table, this acquires row-level `EXCLUSIVE` locks for the duration of the transaction.
  - Because `triage_sessions.critical_ambiguities` uses `sa.JSON()` (not `JSONB`), PostgreSQL stores `json` (re-parses on read, no GIN indexing). This is valid in PostgreSQL, though `JSONB` is generally preferred if querying inside JSON later.
- **Locking Behavior (`INFERRED`):**
  - `ALTER TABLE triage_sessions` and `ALTER TABLE appointments` acquire `ACCESS EXCLUSIVE` locks briefly during DDL, which will queue behind any long-running queries and block concurrent reads/writes until committed.
  - Runtime concurrency: `AppointmentService.book_appointment()` uses `.with_for_update()` on `TriageSession` and `Doctor`. Because `backend/.env` connects via Supabase **Session Pooler (port 5432)**, `SELECT ... FOR UPDATE` within transactions is supported (unlike Transaction Pooler port 6543 with prepared statements, though `FOR UPDATE` works in single transactions).
- **PostgreSQL-Specific Issues (`VERIFIED` / `INFERRED`):**
  - `a.red_flag_detected = true` in `24d87e5b981a` is valid PostgreSQL boolean syntax (`VERIFIED` in offline SQL generation per `docs/phase06a/01_POSTGRESQL_MIGRATION_REPORT.md`).
  - `backend/alembic/env.py` runs migrations over `DATABASE_URL` (currently Session Pooler `:5432`). For large migrations, Supabase recommends direct connection (`db.<ref>.supabase.co:5432`) to avoid pooler idle/statement timeouts (`INFERRED`).
- **Rollback Limitations (`VERIFIED`):** `downgrade()` drops `triage_turn_receipts`, `critical_ambiguities`, `revision`, `disposition`, and the 3 `appointments` columns. Any Phase 0.5 receipts, ambiguities, or booking provenance written after upgrade are **permanently lost** on downgrade.
- **Application Compatibility (`VERIFIED`):** Current backend models (`TriageSession`, `TriageTurnReceipt`, `Appointment`) **require** `24d87e5b981a`. If the live database is still at `37d676368ea4` or earlier, any query touching `TriageSession` or `Appointment` will fail with `UndefinedColumn` (`psycopg2.errors.UndefinedColumn`). Conversely, if the app is already "reportedly working" against Supabase, either `24d87e5b981a` is already applied, or the live app is running against a different DB/SQLite, or triage/appointment endpoints haven't been hit (`INFERRED` — **UNKNOWN** until verified).

---

## 5. Live Database Facts That Remain `UNKNOWN`

1. **Environment Classification (Dev vs. Staging vs. Production):** Cannot be determined solely from `ENVIRONMENT=development` in `backend/.env`. Requires owner confirmation and read-only inspection (e.g., whether real patient/clinical data or synthetic seed data exists—checked via aggregate counts only, never reading patient records).
2. **PostgreSQL Version & Server Settings:** Exact PG major/minor version, `ssl` status, `max_connections`, `statement_timeout`.
3. **Current `alembic_version`:** Whether live DB is at `24d87e5b981a`, `37d676368ea4`, earlier, or uninitialized (`alembic_version` missing).
4. **Live Schema Drift:** Whether all 18 tables, columns, `CHECK` constraints, `UNIQUE` constraints, and indexes match repository models.
5. **RLS & Role Permissions:** Whether RLS is enabled on `public.*` tables, what policies exist (especially since frontend uses `anon` key for Auth only, while backend connects via `DATABASE_URL` pooler role), and what privileges the `DATABASE_URL` role holds.
6. **Pooler Behavior:** Actual pooler mode/limits on the configured Supabase project.

---

## 6. Security Findings

| ID | Severity | Status | Finding | Location |
|---|---|---|---|---|
| **SEC-S1** | **High** | `VERIFIED` | **Hardcoded HS256 Dev Fallback Secret:** When `ENVIRONMENT != "production"` (current `.env` is `development`) and `SUPABASE_JWT_SECRET` is unset, `decode_jwt_token()` accepts `HS256` tokens signed with `"dev-insecure-test-signing-secret-32bytes-min"` based on the unverified `alg` header—even when Supabase `ES256` JWKS is configured. | `backend/app/core/security.py:81-86` |
| **SEC-S2** | **Medium** | `VERIFIED` | **Audience (`aud`) Validation Disabled:** `SUPABASE_JWT_AUDIENCE` is `None` in `config.py` and `backend/.env`, so `verify_aud` is `False`. | `backend/app/core/config.py:74`, `backend/app/core/security.py:69` |
| **SEC-S3** | **Medium** | `VERIFIED` | **Hardcoded Real Project URL in Defaults & Examples:** `https://rkyrzctczohppspnzfxp.supabase.co` appears as default in `config.py` and in `.env.example` / `backend/.env.example`. | `backend/app/core/config.py:68,73`, `.env.example:2`, `backend/.env.example:12,15` |
| **SEC-S4** | **Medium** | `VERIFIED` | **Explicit `sslmode` Missing in `DATABASE_URL`:** `backend/.env` has no query parameters (`sslmode=require`), relying on server/driver defaults. | `backend/.env` (non-secret metadata check) |
| **SEC-S5** | **Low** | `VERIFIED` | **JWT `exp` Leeway Contradiction:** `jwt.decode(..., leeway=60)` is immediately followed by `if payload["exp"] <= now_ts:` without leeway, silently negating `JWT_LEEWAY_SECONDS` for `exp`. | `backend/app/core/security.py:72-76,133-139` |
| **SEC-S6** | **Low** | `VERIFIED` | **Token Stored in `localStorage`:** `careroute_auth_token` in `localStorage` is readable by any XSS payload (standard for SPA `@supabase/supabase-js`, mitigated by CSP/XSS hygiene). | `src/services/auth/index.ts`, `src/context/AuthContext.tsx` |
| **SEC-S7** | **Unknown** | `UNKNOWN` | **Live RLS Policies & DB Role Grants:** If `anon`/`authenticated` Supabase roles have unguarded `SELECT`/`INSERT` on `public` tables via PostgREST, client-side `anon` key could bypass FastAPI. Must verify RLS is enabled or PostgREST access is revoked. | Live Supabase PostgreSQL |

---

## 7. Infrastructure Strategy Comparison

| Option | Cost | Hardware | Isolation | Security | Complexity | Verdict |
|---|---|---|---|---|---|---|
| **A. Existing Supabase DB (Read-Only Inspection ONLY)** | \$0 | None | None (shared with existing app) | High risk if mutated; safe **only** for approved read-only catalog queries | Very Low | **Recommended for Step 1 (Read-Only Inspection)** |
| **B. Separate Supabase Staging Project** | \$0 (Free tier) or \$25/mo (Pro) | None (cloud) | Full cloud project + Auth + RLS isolation | High (no prod/existing data exposure) | Low–Medium | **Recommended if testing live Supabase Auth + RLS + PG together** |
| **C. Local Native PostgreSQL** | \$0 | ~500 MB RAM, local disk | Local machine only | High (loopback only, synthetic data) | Medium (manual Windows installer + service setup) | Viable fallback if Docker cannot be installed |
| **D. Docker Disposable PostgreSQL (`postgres:16`)** | \$0 | ~500 MB RAM, Docker Desktop/Engine | Ephemeral container per test run (`--rm`) | Highest for `test_phase06a_postgresql.py` (random DBs, zero real data) | Low once Docker is installed (currently absent) | **Recommended for `test_phase06a_postgresql.py` & concurrency suite** |

**Recommendation:**
1. **Never** run destructive tests, `alembic upgrade/downgrade`, or `test_phase06a_postgresql.py` against the existing Supabase database.
2. Perform **Option A (Approved Read-Only Inspection)** on the existing Supabase database first to establish ground truth (`alembic_version`, schema, RLS, environment classification).
3. Use **Option D (Docker `postgres:16`)** (or **Option C** if Docker is unavailable) to run `backend/tests/integration/test_phase06a_postgresql.py` (migration + concurrency verification), and optionally **Option B** for end-to-end Supabase Auth + RLS staging verification.

---

## 8. Exact Proposed Read-Only Inspection Commands

> **Status:** `BLOCKED` pending explicit project owner approval.  
> **Safety Guarantees:** All queries below are strictly `SELECT` against `pg_catalog`, `information_schema`, `alembic_version`, and aggregate `COUNT(*)` metadata. **Zero** patient rows, clinical text, or PII are queried.

```sql
-- 1. PostgreSQL version, current database, current user, and SSL status
SELECT version() AS pg_version, current_database() AS db_name, current_user AS db_user;

-- 2. Current Alembic revision (safe if table exists)
SELECT version_num FROM alembic_version;

-- 3. Existing public tables
SELECT table_name, table_type
FROM information_schema.tables
WHERE table_schema = 'public'
ORDER BY table_name;

-- 4. Phase 0.5 (24d87e5b981a) target columns & table verification
SELECT table_name, column_name, data_type, is_nullable, column_default
FROM information_schema.columns
WHERE table_schema = 'public'
  AND (
    (table_name = 'triage_sessions' AND column_name IN ('disposition', 'revision', 'critical_ambiguities'))
    OR (table_name = 'appointments' AND column_name IN ('triage_session_id', 'triage_assessment_id', 'triage_revision'))
    OR (table_name = 'triage_turn_receipts')
  )
ORDER BY table_name, ordinal_position;

-- 5. Constraints (PK, FK, UNIQUE, CHECK) on public tables
SELECT tc.table_name, tc.constraint_name, tc.constraint_type
FROM information_schema.table_constraints tc
WHERE tc.table_schema = 'public'
ORDER BY tc.table_name, tc.constraint_type, tc.constraint_name;

-- 6. Indexes on public tables
SELECT tablename, indexname, indexdef
FROM pg_indexes
WHERE schemaname = 'public'
ORDER BY tablename, indexname;

-- 7. Row-Level Security (RLS) status & policies on public tables
SELECT c.relname AS table_name, c.relrowsecurity AS rls_enabled, c.relforcerowsecurity AS rls_forced
FROM pg_class c
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public' AND c.relkind = 'r'
ORDER BY c.relname;

SELECT schemaname, tablename, policyname, permissive, roles, cmd
FROM pg_policies
WHERE schemaname = 'public'
ORDER BY tablename, policyname;

-- 8. Role privileges for current_user and Supabase anon/authenticated roles
SELECT table_name, grantee, privilege_type
FROM information_schema.role_table_grants
WHERE table_schema = 'public'
  AND grantee IN (current_user, 'anon', 'authenticated', 'service_role')
ORDER BY table_name, grantee, privilege_type;

-- 9. Non-PII aggregate row counts (to help classify dev/staging vs. active data)
SELECT relname AS table_name, n_live_tup AS approx_rows
FROM pg_stat_user_tables
WHERE schemaname = 'public'
ORDER BY relname;
```

---

## 9. Implementation Tasks for Codex (Post-Approval)

1. **C1 (High — Security):** Disable the hardcoded `HS256` dev fallback secret in `backend/app/core/security.py` when `SUPABASE_JWT_ALGORITHM` is `ES256`/`RS256` (allow `HS256` only when explicitly passed `secret` in unit tests or when `SUPABASE_JWT_ALGORITHM` starts with `HS`).
2. **C2 (Medium — Security):** Set `SUPABASE_JWT_AUDIENCE="authenticated"` (or document/configure per Supabase project) and reconcile `JWT_LEEWAY_SECONDS` with the manual `payload["exp"] <= now_ts` check in `backend/app/core/security.py`.
3. **C3 (Medium — Config Hygiene):** Replace hardcoded `rkyrzctczohppspnzfxp.supabase.co` defaults in `backend/app/core/config.py`, `backend/.env.example`, and `.env.example` with generic placeholders, and document `sslmode=require` for Supabase `DATABASE_URL`.
4. **C4 (Low/Medium — Frontend Auth):** Refactor `src/services/doctors/index.ts` and `src/services/triage/index.ts` to call `authService.getAuthToken()` instead of duplicating Supabase session/storage lookups.
5. **C5 (High — PG Verification):** After owner supplies an approved disposable PG target (Docker `postgres:16` or local PG), execute `backend/tests/integration/test_phase06a_postgresql.py`. If read-only inspection shows `alembic_version` is behind `24d87e5b981a`, prepare a separate owner-approved migration plan.
6. **C6 (Medium — Pooler Readiness):** Review `QueuePool` sizing in `backend/app/db/session.py` against Supabase Session Pooler limits and confirm `alembic/env.py` connection strategy.

---

## 10. Risks, Blockers & Required User Approvals

### Blockers
- **Live DB Inspection Blocked:** Cannot connect to the configured Supabase PostgreSQL instance without explicit owner approval.
- **Disposable PG Integration Blocked:** No local PostgreSQL or Docker engine is installed on `D:\medcon5` host (`docs/phase06a/00_ENVIRONMENT_READINESS.md`).

### Required User Approvals
1. **Environment Classification:** Please confirm whether the configured Supabase project in `backend/.env` / `.env.local` is a **development**, **staging**, or **production** project.
2. **Read-Only Inspection Approval:** Please approve executing the exact read-only SQL queries in Section 8 against the configured Supabase database (zero mutations, zero patient data retrieval).
3. **Implementation Approval:** Confirm which Codex tasks (`C1`–`C6`) are approved for implementation after read-only inspection results are reviewed.
