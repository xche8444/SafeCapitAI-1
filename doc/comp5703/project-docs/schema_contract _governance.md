# Schema and Contract Governance

## Purpose
This document defines how key schemas, contracts, and ruleset-related structures are governed within the Safeguard prototype. Its purpose is to reduce integration risk, improve consistency, and support traceable change control across evolving data, analytics, and delivery components.

## Current Design Context
The current MVP design discussion and implementation indicate a PostgreSQL/Supabase-backed storage pattern with country-partitioned tables. For each country, the current structure includes:
- a company-year header table
- a line-item detail table
  
This means schema governance should cover table naming conventions, parent-child table linkage, feature/value line-item structure, and canonical field mapping rules used by downstream analytical modules.

## Governed Items
The following items are governed:
- country-prefixed table naming conventions
- company-year header schema
- line-item detail schema
- company-year to line-item linkage rules
- canonical data schema
- API response contract
- artifact schema
- ruleset schema
- field mapping rules from source labels to canonical meanings
- downstream analytical field expectations currently discussed for M4/M5/M6
- evidence-binding and explanation-related output expectations currently discussed for M5 and M6

## Current Storage Assumption
The current storage pattern is based on mapped financial data rather than guaranteed raw-source persistence. Current line-item storage follows a long-form structure using fields such as:
- company_year_id
- feature
- value

The current implementation should therefore be treated as governed mapped storage for downstream use, rather than as a complete raw-data archive.

## Current Integration Concern
At the current stage, some upstream mapping rules do not yet fully align with the field expectations of M4 Risk Analytics. Certain field-level interpretations still require clarification. Governance should therefore support contract clarification between upstream canonical mapping outputs and downstream analytical requirements.

## Change Control
Any schema or contract change should be proposed through a GitHub pull request.
Each proposed change should describe:
- what changed
- why it changed
- affected modules
- whether backward compatibility is impacted

For this project, governed changes should also follow the team’s current collaboration rules:
- no direct push to main for new code changes
- pull request required before merge
- at least one approval required before merge
- lead/support cross-review should be followed where applicable

## Versioning
The project should maintain version identifiers for key governed structures, including:
- schema_version
- contract_version
- ruleset_version

Breaking changes should update the corresponding version identifier.

## Audit Trail
The audit trail for governed changes may be supported through:
- GitHub commit history
- pull request review history
- Jira ticket linkage
- documentation updates
- merge approval records

## Storage and Structure Considerations
Current design discussions and implementation currently lean toward a long-form header-detail model rather than a single wide-table structure. This improves flexibility for variable fields across countries and companies, but it may also introduce:
- repeated string storage
- larger database footprint
- downstream dependency on stable feature naming

Schema governance should therefore consider both analytical usability and storage efficiency before future structural changes are approved.

## Change and Extension Considerations
The current MVP primarily stores mapped financial data rather than guaranteed raw-source records. If future client needs require raw-data persistence, migration support, or additional storage layers, these would be better handled through separately governed schema changes rather than ad hoc structural modifications.

Based on current team discussions, stable working ingestion and storage paths are preferable to frequent structural changes, and any major adjustments should be reviewed through controlled change processes.

## Review Considerations
Schema and contract governance should later be reviewed for:
- consistency across modules
- visibility of structural changes
- version traceability
- reduced integration ambiguity
- alignment between upstream mapping outputs and downstream analytical usage
- support for future migration or extension requirements
