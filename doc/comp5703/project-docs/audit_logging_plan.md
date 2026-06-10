# Audit Logging Plan

## Purpose
This document defines the minimum audit logging requirements for M7 Foundations in the Safeguard prototype. Its purpose is to improve traceability, observability, troubleshooting support, and governance review across the current MVP pipeline.

## Current System Context
The current MVP is moving beyond temporary mock-only storage and is now using a PostgreSQL/Supabase-backed ingestion pipeline. Source data is retrieved, mapped into project-specific structures, and written into country-partitioned tables for downstream computation and delivery. Audit logging should therefore support visibility across retrieval, mapping, storage, computation, and delivery stages.

## Auditable Events
The system should log key events including:
- source retrieval started
- source retrieval completed
- source retrieval failed
- mapping completed
- mapping validation warning or failure
- country sync started
- company-year record inserted or updated
- line-item records inserted, replaced, or skipped
- database write started
- database write completed
- database write failed
- API request received
- API response returned
- ruleset loaded or updated
- artifact generated
- validation failure
- system exception
- recomputation triggered

## Required Log Fields
Each audit log record should contain:
- timestamp
- event_type
- module
- actor
- target
- status
- message
- trace_id

## Module Scope
The audit logging scope may apply across:
- M1 Source Intake
- M2 Canonical Data
- M3 Orchestration
- M4 Risk Analytics
- M5 Artifact & Explanation
- M6 Delivery
- M7 Foundations

## Current Pipeline Coverage
These audit events are intended to cover the current MVP pipeline from source retrieval and initial mapping through country-specific storage writes, downstream computation, artifact generation, and API delivery.

## MVP Scope
For the current sprint, the minimum implementation scope includes:
- request and response logging
- exception logging
- source and storage event logging support
- ruleset-change logging support

## Review and Change Context
Because the project uses pull requests, approval-based review, and controlled merges to main, logging and traceability should also support investigation of system changes that affect ingestion, schema behaviour, or downstream delivery.

## Testing Considerations
Audit logging should later be checked for:
- completeness of key system events
- visibility of failures and warnings
- traceability across requests, mappings, storage actions, rulesets, and generated outputs
- support for troubleshooting ingestion and database-write issues
