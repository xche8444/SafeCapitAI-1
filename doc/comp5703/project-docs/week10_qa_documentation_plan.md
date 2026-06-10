# Week 10: QA & Documentation Task Plan

> Milestone: QA & System Integration (Sprint 4)
> Timeline: 2026-05-05 ~ 2026-05-13
> Reporting: Sprint 3 & 4 Review

---

## 1. Testing Tasks by Module

### 1.1 M1 Source Intake

**Lead:** Chenyang Li | **Support:** Peisong Ma

**Existing Coverage:**

- `tests/test_dataSourceConnector_partitioning.py` (347 lines) — market-cap partitioning logic only

**To-Do:**

| Priority | Test Target | Source File | Description |
|----------|-------------|-------------|-------------|
| P0 | `statementFetcher` concurrent fetch & retry | `dataCollection/services/statementFetcher.py` | Mock yfinance; verify retry mechanism and error classification |
| P0 | `itemNormalizer` naming normalization | `dataCollection/services/itemNormalizer.py` | CamelCase → snake_case correctness, override table coverage |
| P1 | `mappingEngine` formula computation | `dataCollection/services/mappingEngine.py` | `financial_mapping_rules.json` loading and computed field calculation |
| P1 | `financialTransformer` data validation | `dataCollection/services/financialTransformer.py` | Boundary values, null values, format exceptions |
| P1 | `financialRepository` upsert logic | `dataCollection/repositories/financialRepository.py` | Head row upsert, line item replace, missing-status tracking |
| P2 | `DataCollectionService` end-to-end | `dataCollection/dataCollectionService.py` | Integration test: fetch → normalize → transform → save |

---

### 1.2 M2 Canonical Data

**Lead:** Peisong Ma | **Support:** Chenyang Li

**Existing Coverage:** None

**To-Do:**

| Priority | Test Target | Source File | Description |
|----------|-------------|-------------|-------------|
| P0 | ORM model creation & constraints | `backend/app/db/models.py` | Table structure, field types, unique constraints |
| P0 | DB session factory & connection | `backend/app/db/session.py` | Session creation, error handling |
| P1 | DB client CRUD operations | `backend/app/db/db_client.py` | Read/write operation correctness |

---

### 1.3 M3 Orchestration

**Lead:** Miao Sun | **Support:** Junjie Sun

**Existing Coverage:**

- `backend/tests/test_m3_orchestration.py` (212 lines)

**To-Do:**

| Priority | Test Target | Source File | Description |
|----------|-------------|-------------|-------------|
| P0 | Event listener startup & registration | `backend/app/orchestration/start_event_listener.py` | Celery task registration correctness |
| P0 | `celery_config` configuration loading | `backend/app/celery_config.py` | Broker/backend connection config |
| P1 | Event trigger → task scheduling chain | `backend/app/orchestration/events.py` | Change event → recomputation task mapping |

---

### 1.4 M4 Risk Analytics

**Lead:** Yan Yan | **Support:** Chulin Ma

**Existing Coverage:**

- `backend/tests/test_m4_analysis.py` (573 lines)
- `backend/tests/test_m4_analysis_cache.py` (422 lines)
- `backend/tests/test_m4_artifact_store.py` (398 lines)
- `tests/test_m4_adapter.py` (5629 lines)

**To-Do:**

| Priority | Test Target | Source File | Description |
|----------|-------------|-------------|-------------|
| P0 | Fragility score calculation accuracy | `backend/app/m4_analysis/analysis.py` | Core algorithm regression tests covering edge-case scores |
| P0 | Confidence calculation logic | `backend/app/m4_analysis/analysis.py` | Confidence degradation under incomplete data scenarios |
| P1 | Config thresholds & rule mapping | `backend/app/m4_analysis/config.py` | Country/sector configuration correctness |
| P1 | Dashboard service data aggregation | `backend/app/services/dashboard_service.py` | Multi-company aggregation and filtering |
| P2 | Peer risk constellation service | `backend/app/services/peer_risk_constellation_service.py` | Current test is only 53 lines; needs significant expansion |

---

### 1.5 M5 Artifact & Explanation

**Lead:** Chulin Ma | **Support:** Yan Yan, Mona Wang

**Existing Coverage:**

- `backend/tests/test_m5_report_generation.py` (1364 lines)
- `backend/tests/test_m5_ai_enrichment_store.py` (216 lines)
- `backend/tests/test_m5_openai_live.py` (133 lines)
- `backend/tests/test_m5_rewrite_provider.py` (187 lines)
- `backend/tests/test_m5_similar_company_service.py` (214 lines)

**To-Do:**

| Priority | Test Target | Source File | Description |
|----------|-------------|-------------|-------------|
| P0 | **Guardrails adversarial testing** | `backend/app/m5/guardrails.py` | Hallucination detection, out-of-bounds output interception (core Week-10 task) |
| P0 | Generator output consistency | `backend/app/m5/generator.py` | Stability of repeated generation with same input |
| P1 | Report service integration | `backend/app/m5/report_generation/service.py` | Data → AI enrichment → PDF full pipeline |
| P1 | Similar company relevance | `backend/app/m5/similar_company_service.py` | Peer matching result reasonableness |

---

### 1.6 M6 Delivery

**Lead:** Chang Lu | **Support:** Junjie Sun, Miao Sun

**Existing Coverage:**

- `backend/tests/test_api.py` (509 lines)

**To-Do:**

| Priority | Test Target | Source File | Description |
|----------|-------------|-------------|-------------|
| P0 | API response schema consistency | `backend/app/api/routes.py` + `backend/app/schemas.py` | All endpoints return data matching Pydantic models |
| P0 | Cache layer hit/miss/expiry | `backend/app/cache.py` | Cache hit, expiration, manual refresh |
| P1 | Frontend component rendering (manual) | `frontend/src/components/*` | Chart component data binding correctness |

---

### 1.7 M7 Foundations — Security Testing

**Lead:** Mona Wang | **Support:** Junjie Sun

**Existing Coverage:** None

M7 this week focuses on comprehensive security testing, divided into static analysis and dynamic testing. The goal is to verify whether previously identified issues have been fixed and to discover any new vulnerabilities.

#### 1.7.1 Static Security Analysis

Perform code-level security review across the entire codebase:

| Priority | Area | Description |
|----------|------|-------------|
| P0 | Input validation audit | Review all API endpoints for proper parameter validation (type, length, format, range constraints) |
| P0 | Injection vulnerability scan | Check all database queries for SQL injection risks; verify ORM parameterization is used consistently |
| P0 | Sensitive data exposure | Scan for hardcoded secrets (API keys, DB passwords, tokens); verify production config disables debug endpoints and Swagger UI |
| P0 | Error handling review | Ensure exception responses do not leak stack traces, internal paths, or database schema details |
| P1 | Dependency vulnerability scan | Run `pip-audit` / `npm audit` against `requirements.txt` and `frontend/package.json` for known CVEs |
| P1 | CORS and security headers audit | Verify CORS policy is configured and not overly permissive; check for missing security headers |
| P1 | Access control review | Verify endpoint authorization model; check for unprotected sensitive operations |

#### 1.7.2 Dynamic Security Testing

Perform runtime security testing against the running API:

| Priority | Area | Description |
|----------|------|-------------|
| P0 | Injection payload testing | Test all user-facing parameters with SQL injection, XSS, and path traversal payloads |
| P0 | Input fuzzing | Send malformed inputs (overlong strings, special characters, boundary values) to all endpoints; verify proper 422 rejection |
| P0 | Guardrails adversarial testing | Test M5 AI guardrails with adversarial prompts (instruction override, hallucination injection, out-of-bounds requests) |
| P1 | HTTP method enforcement | Verify GET-only endpoints reject POST/PUT/DELETE with 405 |
| P1 | Error response consistency | Verify all error responses (404, 422, 500) follow the unified `ErrorResponse` schema |
| P1 | Endpoint enumeration | Verify undocumented or commented-out endpoints are not accessible at runtime |

#### 1.7.3 Historical Issue Verification

Check whether previously documented issues and plans have been properly addressed:

| Check Item | Reference | Description |
|------------|-----------|-------------|
| Audit logging implementation | `docs/audit_logging_plan.md` | Verify that the auditable events defined in the plan are actually implemented in code |
| Schema governance compliance | `docs/schema_contract _governance.md` | Confirm schema changes follow PR approval flow and version identifiers are maintained |

---

## 2. Documentation Tasks

### 2.1 Technical API Documentation

All documents go to `docs/api/`.

| Module | Owner | Scope | Output File |
|--------|-------|-------|-------------|
| M1 | Chenyang Li | `sync-all` / `sync-country` commands, parameters, return values, error codes | `docs/api/M1_source_intake_api.md` |
| M2 | Peisong Ma | Database schema: all table structures, field descriptions, ERD | `docs/api/M2_canonical_schema.md` |
| M3 | Miao Sun | Event types, trigger conditions, Celery task list | `docs/api/M3_orchestration_api.md` |
| M4 | Yan Yan | Risk analysis endpoints: input parameters, output structure, scoring rules | `docs/api/M4_risk_analytics_api.md` |
| M5 | Chulin Ma | Report generation pipeline, AI model config, guardrails policy | `docs/api/M5_artifact_api.md` |
| M6 | Chang Lu | All RESTful endpoints, request/response examples, frontend integration | `docs/api/M6_delivery_api.md` |
| M7 | Mona Wang | Auth mechanism, config management, deployment architecture | `docs/api/M7_foundations_api.md` |

### 2.2 Module Design Specifications

All documents go to `docs/design/`.

| Module | Owner | Scope | Output File |
|--------|-------|-------|-------------|
| M1 | Chenyang Li | Data collection pipeline, market-cap partitioning strategy, data source architecture | `docs/design/M1_design.md` |
| M2 | Peisong Ma | Data normalization strategy, dynamic ORM generation, data lineage tracking | `docs/design/M2_design.md` |
| M3 | Miao Sun | Event-driven architecture, incremental computation scheduling, Celery configuration | `docs/design/M3_design.md` |
| M4 | Yan Yan | Fragility score algorithm principles, rule engine design, threshold config system | `docs/design/M4_design.md` |
| M5 | Chulin Ma | AI report generation pipeline, LLM provider abstraction, PDF rendering flow, guardrails mechanism | `docs/design/M5_design.md` |
| M6 | Chang Lu | Frontend architecture, API routing design, caching strategy, data flow | `docs/design/M6_design.md` |
| M7 | Mona Wang | Auth & authorization design, schema governance, audit logging spec (extend from existing `docs/audit_logging_plan.md`) | `docs/design/M7_design.md` |

---

## 3. Existing Documentation Reference

The following docs already exist in `docs/` and should be referenced or extended:

- `docs/audit_logging_plan.md` — M7 audit logging plan (Mona Wang)
- `docs/m4_to_m5_mapping.md` — M4 to M5 data mapping spec
- `docs/schema_contract _governance.md` — Schema contract governance (Mona Wang)
- `backend/app/m4_analysis/README.md` — M4 module README
