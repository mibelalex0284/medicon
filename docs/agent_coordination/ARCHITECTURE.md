# CareRoute-X — System Architecture

## High-Level Topology

```
[ Browser / Next.js 16 ]
   |-- Auth (Email/Password, Session, Refresh) --> [ Supabase Auth (/auth/v1) ]
   |-- REST API (Bearer <JWT>) ------------------> [ FastAPI Backend (/api/v1) ]
                                                        |-- JWKS (ES256) / Secret (HS256) verification
                                                        |-- Admin User Provisioning (service_role)
                                                        |-- SQLAlchemy 2.0 (psycopg2, pool_pre_ping)
                                                        v
                                                   [ Supabase PostgreSQL (Session Pooler :5432) ]
```

## Frontend (`src/`)

- **Supabase Client:** `src/lib/supabase/client.ts` (`createClient` with `persistSession: true`, `autoRefreshToken: true`, `detectSessionInUrl: true`; fails fast in `NODE_ENV === "production"` if env vars are missing/placeholder).
- **Auth State & Service:** `src/context/AuthContext.tsx` and `src/services/auth/index.ts`. Listens to `onAuthStateChange` (`SIGNED_IN`, `SIGNED_OUT`, `TOKEN_REFRESHED`), fetches authoritative role/profile from `GET /api/v1/auth/me`, and caches `careroute_auth_token` in `localStorage`.
- **Token Duplication Note:** `src/services/doctors/index.ts` and `src/services/triage/index.ts` duplicate `getSupabaseClient()` + `localStorage`/`sessionStorage` token lookup instead of delegating to `authService.getAuthToken()`.

## Backend (`backend/`)

- **Entrypoint:** `backend/app/main.py` (`lifespan` calls `settings.validate_production_configuration()` and initializes LLM provider).
- **Configuration:** `backend/app/core/config.py` (`Settings` via `pydantic-settings`). Normalizes PostgreSQL URLs (`postgres://`, `postgresql://`, `postgresql+psycopg://`, `postgresql+asyncpg://`) to `postgresql+psycopg2://`.
- **Database Session:** `backend/app/db/session.py` creates a synchronous SQLAlchemy `Engine` with `pool_pre_ping=True` and `SessionLocal` (`autocommit=False`, `autoflush=False`).
- **JWT & Role Resolution:**
  - `backend/app/core/security.py`: `decode_jwt_token()` verifies `ES256`/`RS256` via `PyJWKClient` (`effective_jwks_url`) or `HS256` via `SUPABASE_JWT_SECRET` (with a dev fallback secret when `ENVIRONMENT != "production"`). Enforces `exp`, `sub`, and `iss` (when `is_supabase_configured`). `SUPABASE_JWT_AUDIENCE` is currently unset (`verify_aud=False`).
  - `backend/app/core/dependencies.py`: `get_current_user()` resolves `sub` against `profiles.auth_user_id` in PostgreSQL, checks `profile.is_active` (and `doctor.is_active` for doctors), and returns `AuthenticatedUser` (defaulting to `role="unregistered"` if no `Profile` row exists).
- **Admin Provisioning:** `backend/app/services/supabase_admin_service.py` uses `SUPABASE_SERVICE_ROLE_KEY` against `/auth/v1/admin/users` and `/auth/v1/admin/generate_link` for doctor/patient onboarding and cleanup.
- **Triage & Booking:** `backend/app/services/triage/orchestrator.py` and `backend/app/services/appointment_service.py` enforce atomic turn persistence (`triage_turn_receipts`), optimistic locking (`triage_sessions.revision`), and triage-linked booking validation (`with_for_update()` on `TriageSession` and `Doctor`).
