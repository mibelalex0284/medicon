# CareRoute-X — Decision Log

| Date | Decision | Rationale | Status |
|---|---|---|---|
| 2026-12-03 | **Analysis-only before live DB touch** | Existing Supabase DB is connected and reported working; classify environment and verify schema/revision read-only before any migration or test workload. | Approved (current task) |
| 2026-12-03 | **Recommended Verification Strategy: Approved Read-Only Inspection of Existing Supabase + Separate Disposable PG/Staging for Write/Concurrency Tests** | Read-only catalog inspection (`pg_catalog`/`information_schema`/`alembic_version`) verifies live state with zero mutation risk; `test_phase06a_postgresql.py` creates/drops random databases and must run only on a disposable PG (Docker/local PG or separate Supabase staging), never on the existing app DB. | Proposed (pending user approval) |
| 2026-12-03 | **Preserve `D:\medcon5` only** | `D:\medcon4` is strictly out of scope. | Active invariant |
