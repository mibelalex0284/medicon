# CareRoute-X — Current State

**Last Updated:** 2026-12-03 (Analysis-only review; no code or live DB modifications performed)

## Verified Local State

- **Backend Test Suite (per `docs/phase06a/07_COMPLETION_REPORT.md`):** 413 passed, 20 skipped (including 10 PostgreSQL-dependent integration cases in `backend/tests/integration/test_phase06a_postgresql.py`), 0 failed.
- **Frontend Test Suite & TypeScript (per `docs/phase06a/07_COMPLETION_REPORT.md`):** 159 passed, TypeScript exit 0.
- **Alembic Migration Chain (in repo):**
  1. `9c073ec69495` — `initial_schema` (15 tables)
  2. `51187874a08b` — `add_triage_messages_table`
  3. `62991874a08c` — `add_system_settings_table`
  4. `37d676368ea4` — `add_consultation_notes_fields`
  5. `24d87e5b981a` — `Add authoritative disposition, turn receipts and booking provenance.` (HEAD)
- **Configured Environment (`backend/.env` & `.env.local`, non-secret metadata only):**
  - `ENVIRONMENT=development`
  - `DATABASE_URL` points to a Supabase Session Pooler host (`*pooler*.supabase.*:5432`), scheme `postgresql` (normalized to `postgresql+psycopg2`), no query parameters (`sslmode` not explicitly set in URL).
  - `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY` are configured (non-placeholder); frontend and backend `SUPABASE_URL` match.
  - `SUPABASE_JWT_ALGORITHM=ES256`, `SUPABASE_JWT_AUDIENCE` unset, `SUPABASE_JWT_SECRET` unset.
- **Local Tooling Gaps (per `docs/phase06a/00_ENVIRONMENT_READINESS.md`):**
  - No native PostgreSQL (`psql`, `postgres`, `pg_ctl`, `initdb`) installed locally.
  - No Docker / Podman / WSL2 subsystem installed locally.

## Unknown / Pending Live Verification

- Live Supabase PostgreSQL version, current `alembic_version`, and whether `24d87e5b981a` is applied.
- Whether the configured Supabase project is development, staging, or production in practice (cannot be inferred from `ENVIRONMENT=development` alone).
- Live RLS policies, table grants, role privileges, and pooler limits on Supabase PostgreSQL.
- Live PostgreSQL execution of `24d87e5b981a` upgrade/downgrade and concurrency tests.
- Live Gemini API and live Supabase Auth end-to-end smoke tests.
