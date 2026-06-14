# M7 Foundations Design Specification

## 1. Overview

### 1.1 Purpose of the Document

This document presents the design specification for the M7 Foundations module in the Safeguard MVP. Its purpose is to define how key foundations-level controls should be structured at the current stage of the project, with particular focus on authentication and authorization, schema governance, and audit logging.

The document is intended to support a clearer and more implementation-oriented understanding of M7 than the earlier planning-stage materials alone. It is therefore written not only to describe responsibilities, but also to clarify how those responsibilities should be translated into practical design decisions for the backend service.

### 1.2 Role of M7 Foundations

M7 Foundations provides the cross-cutting control and support layer for the Safeguard MVP. Unlike business-facing modules that focus on analytics, scoring, or presentation, M7 is concerned with the system-level concerns that apply across modules and affect how the backend is governed, exposed, and operated.

In the current project scope, M7 focuses on three closely related areas: authentication and authorization design, schema governance, and audit logging. Together, these concerns help define how the system should manage access, structural consistency, and traceability as the MVP becomes more mature and review-ready.

### 1.3 Document Position in the Project

This design specification does not start from a blank state. Earlier project documents already defined initial expectations for governance and traceability, especially in the areas of audit logging and schema contract governance. The present document builds on those earlier materials and extends them into a more current-stage design view aligned with the backend implementation, runtime API exposure, and recent review findings.

From a project perspective, the document should be understood as a foundations-level design extension. It is intended to support later QA, integration, optimisation, and final delivery by making the M7 layer more explicit, structured, and actionable.

## 2. Current Context and Design Scope

### 2.1 Current Backend Context

The current Safeguard MVP backend is implemented as a FastAPI-based application supported by a PostgreSQL/Supabase-backed storage model. Core runtime behaviour is exposed through the main application entrypoint and route modules, while downstream data access and processing are handled through service and repository layers. This means the current system already has a structured backend foundation, even though several cross-cutting controls are still only partially matured.

At the current stage, the backend is functionally available for development, integration, and review. Runtime testing has shown that the API surface includes baseline service endpoints, business-data endpoints, explanation and report-generation routes, and documentation/schema endpoints. This broad exposure is useful during MVP development, but it also increases the importance of foundations-level design decisions related to access control, configuration hardening, and operational traceability.

### 2.2 Scope of M7 Design

The design scope of M7 Foundations is intentionally narrower than the full system scope. It does not define the business logic of market analytics, fragility scoring, frontend presentation, or module-specific feature behaviour. Instead, it focuses on the control-layer concerns that apply across the backend and influence how the service is governed and operated as a whole.

In this document, those concerns are grouped into three main design areas: authentication and authorization, schema governance, and audit logging. These areas were selected because they directly affect the ability of the Safeguard MVP to move from a functional prototype toward a more controlled, traceable, and review-ready system.

### 2.3 Design Intent at the Current MVP Stage

This document should be read as a current-stage design specification rather than as a final production architecture statement. The purpose is not to impose heavyweight enterprise mechanisms on an MVP, but to define a practical and governed direction for the foundations layer that matches the maturity level of the current backend.

The design intent is therefore to identify what already exists, what remains incomplete, and how the M7 layer should evolve in staged and realistic ways. In this sense, the document acts as a bridge between early planning documents and the more concrete design expectations needed for later QA review, integration, optimisation, and final project submission.

## 3. Existing Documentation Reference

### 3.1 Audit Logging Baseline

One of the main baseline references for this design work is `docs/audit_logging_plan.md`. That document defines the early-stage M7 audit logging plan, including its purpose, auditable events, required log fields, module scope, MVP implementation scope, and later review considerations.

Within the current design specification, the audit logging plan is treated as the starting point rather than the final design. The present document extends that baseline by moving from a planning-oriented statement of expectations toward a more implementation-aware design view. This includes considering where audit logging should be inserted, how traceability should be improved, and how implementation can be staged over time.

### 3.2 Schema Governance Baseline

A second key baseline reference is `docs/schema_contract_governance.md`. This document defines the early-stage expectations for schema and contract governance, including governed items, storage assumptions, change control, versioning, and audit-trail considerations.

In the current design specification, that document is treated as the governance baseline for schema-related control. The present M7 design extends it by aligning those principles with the actual backend structure and by clarifying how version traceability, change discipline, and cross-module consistency should be handled as the MVP matures.

### 3.3 Supporting References and Interpretation

Other project documents may also provide supporting context, even when they are not themselves M7 design documents. Examples include mapping-related documentation and module-specific implementation notes that affect downstream analytical expectations or structural assumptions across the system.

These supporting references matter because foundations-level decisions should not be defined in isolation. Authentication, governance, and audit logging all need to remain consistent with the broader backend architecture and module interactions. For this reason, the present design specification should be understood as an extension layer built on top of existing project materials, rather than as a replacement for them.

## 4. Authentication and Authorization Design

### 4.1 Purpose

The purpose of authentication and authorization in M7 Foundations is to provide a controlled access model for the Safeguard MVP backend. As the system moves beyond an internal prototype-style exposure model, route access should no longer depend on broad default availability. Instead, access should be governed according to endpoint sensitivity, operational role, and deployment environment.

Within this design context, authentication is responsible for verifying the identity of the requester, while authorization determines which routes or operations that requester is allowed to access. Both are necessary for the backend to move toward a more secure, reviewable, and deployment-ready state.

### 4.2 Current State

At the current MVP stage, no clearly enforced end-to-end authentication and authorization layer is visible across the reviewed backend API surface. Runtime testing showed that several data-bearing endpoints were directly accessible without authentication in the tested environment, including market-detail, KPI, company-list, and company-detail routes. The explanation and report-related routes were also reachable without a formal access-control boundary.

This current state is acceptable only as a temporary development-stage condition. From an M7 Foundations perspective, the backend already exposes enough functional and structural value that leaving broad route access unmanaged should not remain the long-term design direction.

### 4.3 Target Access Model

The recommended access model for the current architecture is a three-tier route-classification design.

The first tier is **public or low-sensitivity metadata endpoints**. These include routes such as `/`, `/api/languages`, and selected metadata-support endpoints used for service visibility or client bootstrapping. In controlled development environments, these routes may remain open if that supports integration convenience.

The second tier is **protected business-data endpoints**. These include routes such as `/api/markets/{market_id}`, `/api/dashboard/kpis`, `/api/companies`, `/api/markets/{market_id}/companies`, and `/api/companies/{company_id}`. These routes expose core application data and should require authenticated access once the service is used outside narrow internal development scenarios.

The third tier is **privileged operational or generated-output endpoints**. These include `/api/startup-status`, `/api/m5/explain`, `/api/m5/reports/company`, `/docs`, `/openapi.json`, and `/redoc`. These routes expose operational status, generated content, or API structure, and therefore should be protected more strictly than ordinary business-data endpoints.

### 4.4 Recommended Implementation Direction

For the current FastAPI codebase, the most suitable implementation approach is dependency-based access enforcement. Authentication checks can be defined as reusable FastAPI dependencies and then applied consistently across route groups. This fits the existing backend structure well because it allows access-control logic to be introduced without tightly coupling it to business-layer processing.

The concrete authentication mechanism can remain lightweight at the MVP stage. Depending on team preference and deployment context, this may be implemented through bearer-token validation, internal API-key validation, or another controlled identity mechanism. The key requirement is not complexity, but consistency and explicitness.

Authorization should then be layered on top of authentication through route-level permission separation. This is especially important for report-generation routes, explanation routes, operational-status routes, and documentation/schema endpoints, where simple authentication alone may not provide sufficient restriction.

### 4.5 Environment-Aware Exposure Control

Authentication and authorization should not be treated as purely route-level concerns. For M7 Foundations, access control should work together with environment-aware exposure control. Documentation routes, schema endpoints, and detailed operational routes should not rely only on code-level guards; they should also be governed through deployment configuration so that development convenience does not become long-term exposure.

This means the final access model should combine:

- route classification
- authentication dependencies
- authorization rules
- environment-based exposure settings

Together, these controls create a more practical and defensible design than any single mechanism used in isolation.

### 4.6 Design Principles

The authentication and authorization design for M7 Foundations should follow several principles.

First, access control should be **explicit rather than implicit**. Endpoints should be deliberately classified and protected according to their role, rather than remaining open simply because no control has yet been attached.

Second, the model should be **lightweight but governed**. The MVP does not necessarily require a heavy enterprise identity solution, but it does require a clear and documented access structure that can be reviewed, tested, and extended later.

Third, protection should be **risk-aligned**. Metadata routes, business-data routes, and privileged operational routes should not all be treated the same way. The strength of control should reflect the sensitivity of what the endpoint exposes.

Finally, authentication and authorization should be treated as a foundations concern rather than a late-stage patch. This means the access model should be documented as part of M7 design, validated during QA, and integrated into the broader deployment and governance approach of the system.

## 5. Schema Governance Design

### 5.1 Purpose

The purpose of schema governance in M7 Foundations is to ensure that structural changes to the Safeguard MVP backend remain controlled, traceable, and understandable across modules. As the system evolves, schemas, contracts, ruleset-related structures, and mapping expectations should not change in ad hoc ways that increase integration risk or create ambiguity between upstream and downstream components.

Within this design context, schema governance is not limited to database tables alone. It also includes API response contracts, governed field structures, ruleset-related schemas, and the assumptions that downstream modules rely on when interpreting stored or delivered data. For this reason, schema governance should be treated as a cross-cutting design concern rather than a database-only concern.

### 5.2 Current State

At the current MVP stage, the backend already shows a structured storage and application design. The reviewed implementation indicates a PostgreSQL/Supabase-backed model with defined entities, route separation, repository access layers, and structured downstream data usage. This means the project does not operate on unstructured or purely ad hoc storage logic.

However, the current governance maturity remains partial rather than complete. Earlier planning work already defined a schema and contract governance baseline, but the current implementation does not yet show strong evidence of fully formalised version identifiers, explicit contract-version control, or comprehensive schema-governance enforcement across all governed items. The current state is therefore best understood as a structured backend with partial governance alignment, rather than as a fully governed schema-control system.

### 5.3 Governed Scope

For the current Safeguard MVP, schema governance should apply to several categories of structures.

The first category is **storage-layer schema**, including major table structures, identifier relationships, and field-level structural assumptions used by the backend. This includes company, market, company-year, line-item, artifact, and related persistence-layer structures.

The second category is **API-facing contract structures**, including response schemas, request models, explanation-related outputs, and generated artifact expectations. These are governed because changes at this level directly affect frontend integration, downstream service interpretation, and testing behaviour.

The third category is **ruleset- and mapping-related structures**, especially where field meaning, canonical mapping, or downstream analytical expectations depend on stable interpretation across modules. Although these may not always appear as standalone versioned schema files, they still represent governed structures because they affect cross-module consistency.

The fourth category is explanation- and evidence-related output structures where downstream modules depend on stable field meaning, output shape, or evidence linkage assumptions. These structures are part of governance because output instability can create downstream ambiguity even when the underlying storage schema has not changed.

### 5.4 Change Control Model

A practical schema-governance design for the current MVP should use lightweight but explicit change control. Structural changes should not be introduced through direct unreviewed modification. Instead, schema- or contract-affecting changes should be proposed through a pull request and described clearly in terms of what changed, why it changed, which modules are affected, and whether backward compatibility is impacted.

For the current team workflow, schema governance should align with the broader collaboration rules already expected in the project: no direct push to `main` for governed structural change, pull request required before merge, and at least one approval before merge. Where relevant, cross-review between lead and support roles should also be preserved so that structural changes are not reviewed only from a single module perspective.

This does not mean that every small implementation detail requires heavyweight governance overhead. Rather, it means that structural changes affecting storage shape, contract shape, mapping meaning, or downstream expectations should leave a reviewable and traceable record in the project workflow.

### 5.5 Versioning and Traceability

As the MVP becomes more mature, governed structural changes should be supported by clearer version traceability. At minimum, the design should allow for version identifiers such as `schema_version`, `contract_version`, and `ruleset_version` where applicable. Breaking changes should be associated with corresponding version updates so that later maintainers and reviewers can understand when a structural assumption changed and why.

Versioning in the current MVP does not need to become overly heavy or bureaucratic. However, without explicit version traceability, schema changes can become difficult to audit, difficult to explain to downstream users, and difficult to validate during later QA and integration work. For this reason, the M7 design should treat version identifiers as a lightweight but important governance mechanism rather than as an optional future enhancement.

Traceability should also be supported through the broader project workflow, including commit history, pull request review history, documentation updates, and related implementation notes. Together, these provide the audit trail needed for controlled structural evolution.

### 5.6 Design Principles

The schema-governance design for M7 Foundations should follow several principles.

First, governance should be **explicit rather than assumed**. Stable structural behaviour should not depend only on informal agreement or memory. If a structure is important to downstream interpretation, it should be treated as governed.

Second, governance should be **proportionate to MVP maturity**. The current project does not require heavyweight enterprise data-governance machinery, but it does require enough discipline to avoid uncontrolled structural drift across modules.

Third, governance should be **cross-module aware**. Schema changes should not be evaluated only within the module that introduces them. They should also be considered in terms of their impact on downstream analytics, explanation generation, delivery-layer behaviour, and testing expectations.

Finally, governance should support **traceability, maintainability, and later extension**. The purpose of schema governance is not simply to restrict change, but to make change safer, more understandable, and easier to review as the Safeguard MVP continues to evolve.

## 6. Audit Logging Design

### 6.1 Purpose

The purpose of audit logging in M7 Foundations is to improve traceability, observability, troubleshooting support, and governance review across the Safeguard MVP backend. As the system grows beyond a simple prototype, important operational and structural events should no longer be inferred only from scattered logs or manual reconstruction. Instead, they should be captured through a more deliberate and structured audit logging design.

Within this design context, audit logging is not limited to exception recording. It is intended to support visibility across request handling, retrieval and storage activity, structural change impact, generated output flow, and operational investigation. For this reason, audit logging should be treated as a cross-cutting runtime design concern rather than as an isolated implementation detail.

### 6.2 Existing Baseline and Current State

The current audit logging baseline has already been outlined in `docs/audit_logging_plan.md`, which defines early-stage expectations for auditable events, required fields, module scope, MVP implementation scope, and later review considerations. That document remains the planning baseline for M7 audit logging.

However, the present implementation shows only partial evidence of that logging scope in practice. Basic logging is visible in the backend, especially around startup and exception-related behaviour, but there is not yet clear evidence of a fully structured audit logging mechanism covering the documented event set and required fields across the full MVP pipeline.

This means the current state should be understood as **basic logging presence with incomplete audit logging maturity**. The design task for M7 is therefore not to invent audit logging from scratch, but to extend the earlier plan into a more implementation-oriented design path.

### 6.3 Auditable Events

At the current MVP stage, audit logging should cover events that help explain how the backend receives requests, processes data, performs storage-related operations, and produces outputs. These events should be broad enough to support troubleshooting and governance review, while still being realistic for staged implementation.

These events represent the intended audit coverage target for the MVP foundations layer, rather than a claim that all event types are already implemented in the current codebase.

The key categories of auditable events include:

- API request received
- API response returned
- validation failure
- system exception
- source retrieval started
- source retrieval completed
- source retrieval failed
- mapping completed
- mapping validation warning or failure
- database write started
- database write completed
- database write failed
- country sync started
- company-year record inserted or updated
- line-item records inserted, replaced, or skipped
- ruleset loaded or updated
- artifact generated
- recomputation triggered

These event types are intended to support visibility across retrieval, mapping, storage, computation, artifact generation, and API delivery. Not every event type must be implemented immediately, but the design should preserve this event coverage as the target direction.

### 6.4 Required Log Fields and Traceability

A structured audit logging design should capture more than plain message text. At minimum, each audit log record should include fields that allow reviewers or maintainers to understand what happened, where it happened, and how related events connect across the backend.

The required fields should include:

- `timestamp`
- `event_type`
- `module`
- `actor`
- `target`
- `status`
- `message`
- `trace_id`

Among these fields, `trace_id` is especially important because it supports correlation across related operations. A single request may pass through route, service, repository, storage, and output-generation stages. Without a shared correlation identifier, it becomes difficult to reconstruct what happened across those steps. For this reason, traceability through a request-linked or operation-linked identifier should be treated as a core design feature rather than an optional enhancement.

### 6.5 Logging Insertion Points

For the current backend architecture, audit logging is expected to be introduced at several layers rather than concentrated in only one place.

At the **API layer**, logging should capture request receipt, response completion, validation failures, and sanitized exception outcomes. This provides visibility into the externally observable behaviour of the service.

At the **service layer**, logging should capture meaningful processing steps such as explanation generation, orchestration-related activity, business-rule execution, or triggered recomputation where appropriate. This layer is useful for understanding how requests are transformed into internal actions.

At the **repository or persistence layer**, logging should capture database-write starts, completions, failures, and important record-level outcomes where that information is needed for operational review. This is especially relevant where storage behaviour affects downstream analytics or generated artifacts.

At the **module boundary level**, logging should capture events relevant to ruleset loading, artifact generation, or cross-module processing paths. This is important because M7 audit logging is not only about raw technical failures, but also about making system behaviour more explainable across modules.

### 6.6 Staged Implementation Priorities

Because the current MVP does not yet require a fully mature logging platform, audit logging should be implemented in stages.

**Stage 1** should focus on the minimum practical scope:

- request logging
- response logging
- validation failure logging
- exception logging
- trace identifier support

This stage improves immediate API-level observability and aligns with the most visible runtime behaviour.

**Stage 2** should extend coverage into processing and storage paths:

- source and storage event logging
- mapping completion and validation-warning logging
- database write start, completion, and failure logging
- selected record-change logging

This stage improves traceability across ingestion and persistence behaviour.

**Stage 3** should expand into governance and cross-module support:

- ruleset-change logging
- artifact-generation logging
- recomputation-trigger logging
- broader correlation across modules

This stage moves audit logging from basic operational support toward stronger governance and investigation support.

### 6.7 Design Principles

The audit logging design for M7 Foundations should follow several principles.

First, logging should be **structured rather than purely narrative**. Free-text logs are useful, but they are not enough on their own for traceability, filtering, or later review. Important events should be represented through stable fields as well as human-readable messages.

Second, logging should be **useful for investigation rather than excessive by default**. The goal is not to log everything indiscriminately, but to capture the events that matter for API traceability, storage visibility, generated-output review, and governance follow-up.

Third, logging should be **cross-layer and correlated**. A route-level log without service- or storage-level context provides only partial visibility. Traceability becomes much stronger when related events can be followed through a shared identifier and a consistent event structure.

Finally, logging should support **later QA, optimisation, and governance review**. Audit logging is part of the foundations layer because it helps future reviewers understand not only that something failed, but also how the system behaved, which module was involved, and where follow-up work should be targeted.

## 7. Current Gaps and Staged Implementation Priorities

### 7.1 Current Gaps

At the current MVP stage, the M7 Foundations layer is only partially matured. The backend already shows a structured application design and environment-based configuration approach, but several foundations-level controls are not yet fully implemented or consistently enforced.

One current gap is the absence of a clearly enforced authentication and authorization model across the full API surface. Runtime testing showed that several data-bearing endpoints were directly accessible without authentication in the tested environment, which may be acceptable for a development-stage prototype but is not suitable as a longer-term access model.

A second gap is the incomplete maturity of schema governance in implementation. Earlier planning work established governance expectations, but the current backend does not yet show strong evidence of explicit version identifiers, formal contract-version discipline, or consistently documented structural change controls across all governed items.

A third gap is the incomplete implementation of structured audit logging. Basic logging exists, especially around startup and exceptions, but there is not yet clear evidence of full structured event coverage, shared audit fields, or robust trace correlation across requests, services, and storage-related actions.

Another gap is that runtime defensive behaviour is not yet fully consistent. Security review and runtime testing indicated that input validation, error handling, and route exposure controls are still uneven across parts of the backend. This means M7 design decisions must not only define ideal structures, but also support a practical path toward greater consistency. For this reason, the M7 design should be treated as a staged implementation roadmap rather than a claim of current full control maturity.

### 7.2 Stage 1 Priorities

The first implementation stage should focus on the minimum foundations controls that provide immediate operational and security benefit without introducing unnecessary complexity.

For authentication and authorization, Stage 1 should define route classification and introduce a basic dependency-based enforcement model for protected and privileged endpoints. This does not require a heavy enterprise identity system, but it does require explicit decisions about which routes remain open and which should require controlled access.

For schema governance, Stage 1 should introduce clearer change-control discipline for governed structural changes. At minimum, schema-impacting pull requests should document what changed, why it changed, which modules are affected, and whether backward compatibility is impacted.

For audit logging, Stage 1 should implement structured request, response, validation-failure, and exception logging with core audit fields and trace identifier support. This would provide immediate gains in runtime traceability while remaining realistic for the current MVP.

### 7.3 Stage 2 Priorities

The second implementation stage should extend foundations controls into cross-layer and cross-module behaviour.

For authentication and authorization, Stage 2 should refine permission separation so that privileged endpoints, especially operational routes, generated-output routes, and documentation/schema routes, are protected more strongly than general business-data endpoints.

For schema governance, Stage 2 should introduce lightweight version identifiers such as `schema_version`, `contract_version`, and `ruleset_version` where applicable, together with clearer traceability through documentation updates and review records.

For audit logging, Stage 2 should expand beyond API-layer logging into processing and storage-layer events. This includes mapping outcomes, database write events, selected record-change events, and logging around cross-module behaviour where operational visibility is important.

### 7.4 Stage 3 Priorities

The third implementation stage should focus on maturity, maintainability, and review-readiness.

At this stage, authentication and authorization should be integrated into a more stable deployment model so that environment-level exposure control and route-level enforcement work together consistently.

Schema governance should support stronger long-term traceability by making governed structural evolution easier to review, explain, and validate across modules.

Audit logging should mature into a broader support mechanism for troubleshooting, QA review, governance follow-up, and investigation of generated-output or downstream processing behaviour.

Overall, Stage 3 is intended to move M7 Foundations from partial implementation support toward a clearer and more sustainable control framework for the broader backend system.

## 8. Conclusion

M7 Foundations is responsible for the control-layer concerns that support the Safeguard MVP backend as a governed and reviewable system. In the current project scope, the most important of these concerns are authentication and authorization, schema governance, and audit logging.

This design specification extends the earlier planning and governance documents by translating them into a more current-stage and implementation-aware design view. It does not replace the earlier documents, but instead connects them to the present MVP backend structure, the current runtime exposure of the API, and the findings emerging from recent review and security testing.

At the current stage, the backend already has a useful structural foundation, but the M7 layer remains only partially matured. For that reason, the most appropriate design direction is a staged one: introduce explicit route protection, strengthen schema governance discipline, expand structured audit logging, and progressively align these controls with the way the backend is actually deployed and reviewed.

By documenting these concerns clearly, M7 Foundations can support later optimisation, QA review, integration, and final delivery with a stronger emphasis on traceability, consistency, and controlled system evolution.
