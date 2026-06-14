# Week 11: Deployment & Documentation Task Plan

> Milestone: Deployment & Documentation
> Timeline: 2026-05-11 ~ 2026-05-17
> Reporting: Pre-deployment client check

---

## 1. Deployment & Containerization

**Lead:** Junjie Sun

No Docker or CI/CD configuration exists yet. This week must deliver a runnable containerized environment.

### 1.1 Docker Containerization

| Priority | Task | Owner | Output | Description |
|----------|------|-------|--------|-------------|
| P0 | Backend Dockerfile | Junjie Sun | `backend/Dockerfile` | Python image, install deps from `requirements.txt`, expose port 8000, run uvicorn |
| P0 | Frontend Dockerfile | Junjie Sun | `frontend/Dockerfile` | Multi-stage: Node build + Nginx serve, or Vite preview |
| P0 | Docker Compose | Junjie Sun | `docker-compose.yml` | Orchestrate backend + frontend + PostgreSQL + Redis; define volumes, networks, env vars |
| P0 | Environment config | Junjie Sun | `.env.example` | Document all required env vars (DB URL, Redis URL, OpenAI key, APP_ENV, etc.) |
| P1 | Database init script | Junjie Sun | `docker-entrypoint-initdb.sh` or equivalent | Auto-run schema creation on first container start |
| P1 | Healthcheck config | Junjie Sun | docker-compose healthcheck | Verify backend `/` and DB readiness before marking containers healthy |
| P2 | Nginx reverse proxy | Junjie Sun | `nginx/default.conf` | Single-port entry: serve frontend + proxy `/api` to backend |

---

## 2. Documentation Tasks

### 2.1 Technical API Documentation (Remaining)

Only M6 and M7 exist. M1~M5 must be completed.

| Module | Owner | Status | Output File | Key Content |
|--------|-------|--------|-------------|-------------|
| M1 | Chenyang Li | TODO | `docs/api/M1_source_intake_api.md` | `sync-all` / `sync-country` CLI, parameters, error codes, mapping rules |
| M2 | Peisong Ma | TODO | `docs/api/M2_canonical_schema.md` | DB schema (ERD), table structures, field descriptions, country-partitioned model |
| M3 | Miao Sun | TODO | `docs/api/M3_orchestration_api.md` | Celery task list, event types, trigger conditions, Redis config |
| M4 | Yan Yan | TODO | `docs/api/M4_risk_analytics_api.md` | Scoring rules, fragility/confidence algorithms, config thresholds, artifact structure |
| M5 | Chulin Ma | TODO | `docs/api/M5_artifact_api.md` | Report generation pipeline, LLM provider config, guardrails policy, PDF output |
| M6 | Chang Lu | DONE | `docs/api/M6_delivery_api.md` | Review and finalize |
| M7 | Mona Wang | DONE | `docs/api/M7_foundations_api.md` | Review and finalize |

### 2.2 Module Design Specifications (Remaining)

Only M6 and M7 exist. M1~M5 must be completed.

| Module | Owner | Status | Output File | Key Content |
|--------|-------|--------|-------------|-------------|
| M1 | Chenyang Li | TODO | `docs/design/M1_design.md` | Data collection pipeline, market-cap partitioning strategy, Yahoo Finance connector architecture |
| M2 | Peisong Ma | TODO | `docs/design/M2_design.md` | Dynamic ORM generation, data normalization strategy, lineage tracking |
| M3 | Miao Sun | TODO | `docs/design/M3_design.md` | Event-driven architecture, incremental computation, Celery worker design |
| M4 | Yan Yan | TODO | `docs/design/M4_design.md` | Fragility score algorithm, rule engine, threshold config system, category/rule mapping |
| M5 | Chulin Ma | TODO | `docs/design/M5_design.md` | AI report pipeline, LLM provider abstraction, PDF rendering, guardrails mechanism |
| M6 | Chang Lu | DONE | `docs/design/M6_design.md` | Review and finalize |
| M7 | Mona Wang | DONE | `docs/design/M7_design.md` | Review and finalize |

### 2.3 User Guide

| Task | Owner | Output | Description |
|------|-------|--------|-------------|
| Installation & setup guide | Junjie Sun | `docs/user_guide/setup.md` | How to clone, configure `.env`, run `docker compose up`, verify services |
| Dashboard user guide | Chang Lu | `docs/user_guide/dashboard_guide.md` | How to use the dashboard: market view, company detail, risk constellation, PDF export |
| Data sync guide | Chenyang Li & Peisong Ma | `docs/user_guide/data_sync_guide.md` | How to run data collection, sync specific countries/years, troubleshoot common errors |
| Architecture overview | Junjie Sun | `docs/user_guide/architecture.md` | System architecture diagram, module responsibilities, data flow from Yahoo to dashboard |

---

## 3. Existing Documentation Reference

The following docs already exist and should be reviewed/updated as needed:

- `docs/audit_logging_plan.md` — M7 audit logging plan
- `docs/m4_to_m5_mapping.md` — M4 to M5 data mapping spec
- `docs/schema_contract _governance.md` — Schema contract governance
- `docs/week10_M1_test_documentation.md` — M1 test documentation
- `docs/week10_qa_documentation_plan.md` — Week 10 QA plan
- `dataCollection/DATA_COLLECTION_UNIFIED_GUIDE.md` — M1 & M2 module guide
- `backend/app/m4_analysis/README.md` — M4 module README
