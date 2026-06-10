# M7 Foundations API Documentation

## Owner

- Module: M7
- Owner: Mona Wang

## Scope

This document defines the M7 foundations-level API documentation for the Safeguard MVP.

It covers:

- authentication mechanism
- configuration management for runtime API behaviour
- deployment architecture for API access and operation

It does not define:

- business analytics logic
- frontend feature ownership
- scoring or explanation logic itself
- database migration ownership for non-M7 modules

## Base Path
Most backend routes are exposed under `/api`.
## 1. Overview

M7 Foundations provides the cross-cutting support layer for the Safeguard MVP. Its role is to support the runtime API environment through foundational controls and operational design considerations rather than business-facing analytics logic. In the current project scope, M7 focuses on three closely related areas: authentication mechanism, configuration management, and deployment architecture.

This document provides the technical API documentation for the M7 Foundations module. It describes the current runtime exposure of the backend API, the present state of authentication-related controls, the main configuration approach used by the application, and the deployment structure that supports the running service. The document is intended to help team members understand how the backend is currently exposed and operated, while also providing a foundation for later hardening, QA review, integration, and final project delivery.

The current implementation is centered on a FastAPI-based backend with route definitions mainly located in `app/main.py`, `app/api/routes.py`, and `app/m5/api.py`. From an M7 perspective, the most relevant concerns are not the business calculations themselves, but how the API is made available, how configuration is controlled, and how access and operational exposure should be managed as the MVP moves toward a more complete and review-ready state.

## 2. Foundations-Relevant Runtime Exposure

### 2.1 Current Runtime Entry Points

The current backend API is exposed through a FastAPI application, with the main application entrypoint defined in `app/main.py`. Core route handling is primarily implemented in `app/api/routes.py`, while M5-specific explanation and report-related routes are implemented in `app/m5/api.py`. From the M7 Foundations perspective, these files define the main runtime API surface that later authentication, configuration hardening, and deployment controls must govern.

The current structure reflects a modular backend design in which the main application entrypoint initializes the service and exposes the API, while route files group business and explanation-related functionality by responsibility. This means M7 Foundations is less concerned with the business meaning of each route and more concerned with how the runtime API is exposed, controlled, and managed as a system-level interface.

### 2.2 Operational and Documentation Endpoints

The runtime environment includes several endpoints that are especially relevant to M7 because they affect service visibility, operational exposure, and structural discoverability. These include:

- `GET /`
- `GET /api/startup-status`
- `GET /docs`
- `GET /openapi.json`
- `GET /redoc`

These routes are useful during development and review because they provide health visibility, startup-status information, interactive API documentation, and schema-level route visibility. However, they also increase operational and structural exposure and therefore need to be governed carefully through authentication and configuration.

### 2.3 Higher-Control Routes

Some routes are not purely metadata or documentation routes, but still fall within M7 concern because they involve generated output or stronger runtime control expectations. These include:

- `POST /api/m5/explain`
- `GET /api/m5/reports/company`

These routes are relevant to M7 because they expose explanation and report-generation behaviour, depend on runtime configuration and provider-related handling, and should be treated more cautiously than ordinary development-only metadata endpoints.

### 2.4 Exposure Interpretation

At the time of writing, the current runtime exposure reflects a prototype-oriented API surface rather than a fully hardened production deployment model. The API is functionally available for development, review, and integration purposes, but its exposure profile is still broader than what would normally be expected in a protected deployment environment.

For M7 Foundations, this means the current runtime exposure should be understood as the baseline that later controls must manage. Authentication, configuration hardening, documentation exposure settings, and deployment-layer restrictions should all build on this current runtime picture so that the system can move from development-oriented availability toward controlled and review-ready operation.

## 3. Authentication Mechanism

### 3.1 Current State

At the current MVP stage, no fully implemented authentication or authorization mechanism is clearly enforced across the reviewed backend API surface. Runtime security testing showed that multiple data-bearing endpoints were directly accessible without authentication in the tested environment, including routes such as `/api/markets/{market_id}`, `/api/dashboard/kpis`, `/api/companies`, and `/api/companies/{company_id}`. The M5 report-generation route was also reachable without an access-control layer.

This indicates that the present runtime model is closer to an open internal prototype API than to a protected production-style service. From an M7 Foundations perspective, the current state should therefore be treated as a temporary development-stage exposure model rather than the intended final design.

### 3.2 Endpoint Protection Model

A practical authentication design for the current architecture should classify routes into three protection levels.

The first level is public or low-sensitivity metadata endpoints, such as `/`, `/api/languages`, and selected filter or health-related routes. These may remain accessible in tightly controlled development contexts where unrestricted access is acceptable for integration convenience.

The second level is protected business-data endpoints, including `/api/markets/{market_id}`, `/api/dashboard/kpis`, `/api/companies`, `/api/markets/{market_id}/companies`, and `/api/companies/{company_id}`. These endpoints expose core application data and should require authenticated access once the system moves beyond prototype-style development use.

The third level is privileged operational or generated-output endpoints, such as `/api/startup-status`, `/api/m5/explain`, `/api/m5/reports/company`, `/docs`, `/openapi.json`, and `/redoc`. These routes expose operational detail, generated output, or the API’s structural definition, and therefore should be subject to stronger restrictions than general business-data endpoints.

### 3.3 Recommended Implementation Direction

For the current FastAPI codebase, the most suitable implementation approach is dependency-based access enforcement. Authentication checks can be introduced as reusable FastAPI dependencies and applied consistently across route groups. Depending on the final deployment model, this could be implemented through bearer-token authentication, internal API-key validation, or another team-approved identity mechanism.

Sensitive routes should also support role- or permission-based separation where appropriate. This is especially relevant for report generation, explanation routes, operational status routes, and documentation/schema endpoints, where simple authentication alone may not provide sufficient control.

In practical terms, the current M7 recommendation is not only to add authentication, but to define a simple and governed access model for the MVP. This means explicitly deciding which routes are intended for open development use, which require authenticated internal access, and which should be treated as privileged operational endpoints. That classification should then be reflected in route guards, environment-based exposure control, and future QA validation so that authentication becomes part of the foundations design rather than an ad hoc later patch.

## 4. Configuration Management

### 4.1 Current Configuration Approach

The current backend application primarily relies on environment-based configuration. Key runtime values are loaded from environment variables rather than being embedded directly into the codebase, which supports better separation between application logic and deployment-specific settings. This approach is especially important for database connectivity, documentation exposure settings, model/provider integration, and other operational controls that may vary across development, testing, and future deployment environments.

The reviewed implementation indicates that configuration is used to influence runtime behaviour in several important areas. For example, database connectivity depends on externally supplied connection settings such as `DATABASE_URL`, and certain operational or documentation-related behaviours are controlled by environment-aware settings rather than fixed always-on exposure. This reflects an appropriate baseline design for an MVP that may need to run in multiple environments with different operational needs.

At the same time, configuration management at the current stage should still be treated as a foundations concern rather than a fully hardened solved problem. The use of environment variables is a good starting point, but it must be combined with stricter secret hygiene, clearer environment separation, and tighter defaults for sensitive operational switches.

### 4.2 Key Configuration Areas

From an M7 Foundations perspective, the most important configuration areas in the current backend include database configuration, operational exposure controls, external-provider settings, and supporting infrastructure configuration.

The first major area is database configuration, especially the database connection string used by the backend. The backend is designed to connect to PostgreSQL/Supabase-backed storage, and this dependency is central to runtime operation. Because of this, database configuration must remain environment-driven and must never be hardcoded into source files or shared documentation examples using real credentials.

The second major area is runtime exposure control, including settings that influence whether API documentation routes such as `/docs`, `/openapi.json`, and `/redoc` are available, and whether `/api/startup-status` is allowed to expose more detailed operational information. These settings are important because they directly affect the exposed runtime surface seen by clients and testers.

The third area is provider and model-related configuration. The current MVP includes explanation and report-related behaviour that may depend on external or optional provider configuration. This means provider selection, API connectivity, and optional rewrite behaviour should all be treated as controlled configuration concerns rather than scattered implementation details.

The fourth area is supporting infrastructure configuration, which may include cache, Redis, local model endpoint, or similar supporting service settings where applicable. Even when these are only partially used at the current MVP stage, M7 should still treat them as governed operational configuration because they affect how the service behaves at runtime.

### 4.3 Configuration Hardening Principles

For the current MVP, configuration management should follow a few simple but important hardening principles.

First, sensitive values should never appear as real secrets in shared files or onboarding documentation. Shared examples such as `.env.example` or setup guides should use placeholders only. Real credentials, internal connection targets, and unnecessary local-environment details should not be exposed in documentation or committed artifacts.

Second, development, testing, and later deployment environments should be clearly separated through configuration rather than code changes. Sensitive runtime behaviours, such as documentation exposure or detailed startup-status responses, should be disabled by default outside controlled development use.

Third, operational switches should be explicit and conservative by default. If a route or feature increases exposure of API structure, runtime detail, or external-provider behaviour, it should require deliberate enablement in the appropriate environment rather than remaining broadly available by default.

Finally, configuration should support traceability and maintainability. As the MVP evolves, the team should be able to identify which runtime behaviours are controlled through configuration, which settings are environment-specific, and which defaults are considered safe. This is especially important for later QA review, integration work, and final project delivery, where unclear or inconsistent configuration can create both operational and security risk.

## 5. Deployment Architecture

### 5.1 Runtime Stack

The current Safeguard MVP backend is built around a FastAPI application running through a Python-based service stack. The main application entrypoint is defined in `app/main.py`, with core business routes implemented in `app/api/routes.py` and explanation/report-related routes implemented in `app/m5/api.py`. This creates a service-oriented runtime structure in which API requests are received by the FastAPI layer and then passed through service and repository layers for processing.

At the storage layer, the current design is aligned with a PostgreSQL/Supabase-backed database model. The reviewed implementation and project documents indicate that structured storage is used to support company, market, company-year, artifact, and related downstream analytical data. This means the deployment architecture is not just an application server, but a backend service coupled to an external relational database environment.

The broader runtime stack may also involve optional supporting components such as provider integrations, cache-related behaviour, and explanation/report-generation logic. From an M7 Foundations perspective, these components are part of the deployment architecture because they affect runtime dependencies, operational exposure, and failure behaviour.

### 5.2 High-Level Request Flow

At a high level, the current backend follows a layered request flow. A client request first enters the FastAPI application through the route layer. The route handler then passes the request into the relevant service logic, where request-specific processing, aggregation, or orchestration occurs. Service functions then interact with repository logic for data access, which in turn communicates with the PostgreSQL/Supabase-backed storage layer. The final result is then returned back through the API response layer to the client.

For explanation and report-related routes, the request flow may include additional generated-output logic beyond normal data retrieval. This means some routes do more than read structured data: they may also construct explanation content, trigger report-generation steps, or invoke provider-related logic depending on configuration and runtime state.

From a deployment and operations perspective, this layered flow is important because it highlights where runtime controls belong. M7 Foundations should influence this flow by defining where authentication checks are applied, where configuration affects behaviour, where audit logging should be inserted, and where runtime failures should be sanitized before they reach the client.

### 5.3 Deployment Considerations

At the current stage, the deployment architecture should be understood as an MVP-oriented backend suitable for development, review, and controlled integration rather than as a fully hardened production deployment. The runtime API is available and functional, but several M7-related controls still need to mature before the service can be treated as securely deployment-ready in a broader-access environment.

A key consideration is environment-sensitive exposure control. Documentation routes, schema endpoints, and operational status routes should not be treated as permanently open components of the deployment architecture. Their availability should depend on environment-level controls so that development convenience does not become long-term exposure.

Another consideration is access control placement. Business-data endpoints and generated-output routes should be protected at the API layer before the service is used in a less controlled environment. This means authentication and authorization should become part of the deployment model, not just a code-level recommendation.

A third consideration is dependency resilience and error containment. Because the current backend depends on database connectivity and may also involve external provider or report-generation behaviour, deployment design should account for failures in downstream services without exposing internal implementation detail to clients. This is especially important for routes that produce reports or generated explanations.

Overall, the current deployment architecture is sufficient to support MVP development and review, but M7 Foundations should guide its transition toward a more controlled model by tightening exposure, clarifying dependency handling, and aligning runtime controls with the actual deployed service surface.

## 6. Current Limitations and Future Improvements

### 6.1 Current Limitations

At the current MVP stage, the M7 Foundations layer is only partially matured. The backend already shows a structured application design and environment-based configuration approach, but several foundations-level controls are not yet fully implemented or consistently enforced.

One limitation is that authentication and authorization are not yet clearly applied across the full API surface. Runtime testing showed that several data-bearing endpoints were directly accessible without authentication in the tested environment, which is acceptable for a development-stage prototype but not suitable as a long-term exposure model.

Another limitation is that configuration hardening is still incomplete. Although the application uses environment-driven configuration, sensitive operational behaviours such as documentation exposure and startup-status detail still depend on environment settings that require stricter control in later stages. Earlier review findings also showed that supporting documentation and setup guidance need stronger configuration hygiene and secret-handling discipline.

A further limitation is that error handling and input validation are not yet fully consistent across the service. While many routes correctly returned controlled `404`, `405`, and `422` responses, other routes handled malformed identifiers and invalid combinations inconsistently, sometimes resulting in internal server errors or uneven behaviour across similar endpoint families. This means the foundations layer still needs stronger standardisation around defensive validation, access control, and runtime error containment.

From a deployment perspective, the current architecture is suitable for MVP development, demonstration, and internal review, but it should not yet be treated as a fully hardened deployment model. The exposed API surface is broader than would be ideal in a more controlled production-style environment, and several operational safeguards remain in a transitional state.

### 6.2 Future Improvements

The next stage of M7 Foundations should focus on converting the current prototype-oriented controls into a more consistent and governed runtime model. The first priority is to introduce a clear authentication and authorization strategy for the API, including route classification, reusable FastAPI dependency-based guards, and stronger protection for business-data, report-generation, operational, and documentation-related endpoints.

The second priority is to strengthen configuration management. This includes tighter environment separation, safer defaults for operational exposure flags, better secret-handling discipline, and clearer documentation of which runtime behaviours are environment-controlled. Sensitive configuration should remain externalised, but it should also be governed more explicitly and reviewed as part of normal delivery and QA processes.

The third priority is to improve deployment hardening and operational consistency. This means limiting unnecessary route exposure outside controlled environments, standardising how failures are handled across similar route families, and ensuring that downstream dependency failures do not expose excessive internal detail to clients.

Finally, M7 documentation should continue evolving alongside the codebase. As the backend becomes more complete, the foundations documentation should be updated to reflect implemented authentication controls, configuration decisions, deployment constraints, schema-governance practices, and audit logging coverage. This will help ensure that the M7 layer remains technically useful, while also staying clear, traceable, and maintainable for later optimisation, QA, integration, and final delivery.
