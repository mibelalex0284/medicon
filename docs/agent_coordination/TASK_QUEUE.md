# CareRoute-X — Task Queue

## Priority 1 — Phase 1B Kaggle ASR benchmark

- [x] Implement and locally verify the [Kaggle notebook and isolated benchmark](../../backend/research/asr_benchmark/README.md), with four official checkpoints, frozen metrics, VAD comparison, resume support, and bilingual review exports.
- [ ] Owner and volunteers collect the private development set of 10 English, 20 Malayalam, 20 code-mixed, 5 silence, and 5 noise recordings using the [recording guide](../../backend/research/asr_benchmark/RECORDING_GUIDE.md).
- [ ] Owner runs the four models on Kaggle GPU and saves the checkpoints and real result exports.
- [ ] Bilingual reviewers adjudicate clinically meaningful errors and assess whether the pretrained results justify a separate fine-tuning experiment.

## Deferred — Supabase Live DB Inspection & Security Hardening (Preserved)
Reference: [SUPABASE_ANALYSIS_REPORT.md](file:///D:/medcon5/docs/agent_coordination/SUPABASE_ANALYSIS_REPORT.md)
- [ ] **Owner Approval Gate:** Confirm target Supabase environment classification (dev/staging/prod) and approve read-only SQL inspection commands.
- [ ] **Execute Read-Only Inspection:** Verify PG version, `alembic_version`, `24d87e5b981a` status, constraints, indexes, RLS policies, role grants, and pooler mode.
- [ ] **Task C1 (Security — High):** Remove hardcoded dev fallback `HS256` secret in `backend/app/core/security.py` when asymmetric `ES256`/`RS256` is configured (`SEC-S1`).
- [ ] **Task C2 (Security — Medium):** Configure/enforce `SUPABASE_JWT_AUDIENCE` (`SEC-S2`) and reconcile `JWT_LEEWAY_SECONDS` vs. manual `exp` check (`SEC-S5`).
- [ ] **Task C3 (Config Hygiene — Medium):** Remove hardcoded `rkyrzctczohppspnzfxp.supabase.co` defaults (`SEC-S3`) and document `sslmode=require` (`SEC-S4`).
- [ ] **Task C4 (Frontend Auth — Low/Medium):** Consolidate duplicated token lookup in `src/services/doctors/index.ts` and `src/services/triage/index.ts` to use `authService.getAuthToken()`.
- [ ] **Task C5 (PostgreSQL Verification — High):** Run `backend/tests/integration/test_phase06a_postgresql.py` against an approved disposable PG instance (Docker `postgres:16` or local PG).
- [ ] **Task C6 (Pooler Readiness — Medium):** Review `backend/app/db/session.py` `QueuePool` sizing against Supabase Session Pooler limits.
