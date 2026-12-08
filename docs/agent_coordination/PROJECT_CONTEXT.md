# CareRoute-X — Project Context

## Overview

CareRoute-X (also titled `MediLink API` in `backend/app/core/config.py` and `backend/app/main.py`) is an outpatient care-navigation, clinical triage, appointment scheduling, queue management, and consultation platform.

**Clinical Scope Boundary:** CareRoute-X is **not** a disease prediction or diagnosis system. No active disease classifier or prediction API is exposed (verified in `docs/phase0_audit/03_DISEASE_DEPENDENCY_AUDIT.md` and `docs/phase05/09_PHASE05_COMPLETION_REPORT.md`).

## Workspace & Boundaries

- **Authoritative Workspace:** `D:\medcon5`
- **Forbidden Workspace:** `D:\medcon4` (must not be accessed or modified)
- **Repository Snapshot:** `main` branch (`HEAD` `c72b28b0fd57ac55d8b673c221426c5b2ec863c3`, with Phase 0.5 / 0.6A changes in working tree per `docs/phase06a/00_ENVIRONMENT_READINESS.md`)

## Stack

- **Frontend:** Next.js `16.3.4`, React `19.2.8`, TypeScript `5.9.3`, `@supabase/supabase-js` `2.116.0` (`src/`)
- **Backend:** FastAPI `0.138.1`, Uvicorn `0.49.0`, SQLAlchemy `2.0.52`, Alembic `1.19.2`, `psycopg2-binary` `2.9.10` (`backend/`)
- **Auth & Database:** Supabase Auth (ES256 JWKS + Admin API) and Supabase PostgreSQL (configured via `backend/.env` and `.env.local`)
- **LLM Integration:** Google Gen AI SDK `2.10.0` (Gemini) for conversational triage extraction/questioning, gated by deterministic safety screening

## Authoritative Existing Reports

- **Phase 0 Audit:** `docs/phase0_audit/00_EXECUTIVE_SUMMARY.md`
- **Phase 0.5 Safety & Triage Hardening:** `docs/phase05/09_PHASE05_COMPLETION_REPORT.md`
- **Phase 0.6A Infrastructure & PG Readiness:** `docs/phase06a/07_COMPLETION_REPORT.md`
- **Supabase Auth Stage 2:** `reports/supabase_auth_stage2_report.md`
- **Next.js Agent Rules:** `AGENTS.md` (mirrored by `CLAUDE.md`)
