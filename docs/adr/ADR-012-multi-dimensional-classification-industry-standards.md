# ADR-012: Multi-dimensional classification and industry standards

- **Status:** Proposed, owner approval pending; needed at M3 for the category list
- **Baseline:** v0.4
- **Date:** 2026-12-15
- **Decision owner:** Project owner
- **Gate:** M3 categories; M9 external codes
- **Open decisions:** OD-15, OD-21 ([register](../Open_Decisions.md))

## Context

Merchant business, financial activity and budgeting purpose answer different questions.

## Alternatives considered

One taxonomy for everything: confuses transfers and purchases. Hardcode external category IDs: inflexible. Ignore standards: poor interoperability.

## Decision

Separate payee identity, merchant type, transaction activity and user budget category. Support optional MCC (ISO 18245) and ISO 20022 BTC assertions in P1, not P0: no code list ships with P0, so code predicates could never match, and the target Simplii-style CSV has no code column. Internal activity types are informed by ISO 20022, not full messaging conformance. Keep editable internal category templates. COICOP/Plaid mapping P1; NAICS/ISIC P2. When codes are added, only unambiguous catalog-validated bank-reported codes satisfy positive reported-code predicates; unknown/raw assertions preserved but do not match. No dataset required for core workflow.

## Rationale and consequences

External evidence does not prove purchase purpose. Need starter category template and exact code-predicate contract; raw predicate support deferred.

## Implementation and verification gate

Test missing/unknown/inferred codes, conflicting evidence, transfer guardrails, category edits and offline operation without catalogs. Verify user category remains authoritative.

Evidence is pending. Record test results and owner approval before marking the applicable gate complete.

## Related design documents

- [Standards and Taxonomy Design](../Transaction_Classification_Standards_and_Taxonomy_Design.md)
- [Engine Design](../Transaction_Classification_Engine_Design.md)
- [Requirements](../Transaction_Classification_Requirements.md)
- [Database Design](../Transaction_Classification_Database_Design.md)

## Decision history

- 2026-12-15: Initial record derived from v0.3 baseline; no implementation validation claimed.
- 2026-12-15 (v0.4): External code evidence moved from P0 to P1 at the owner's request.
- 2026-12-16 (v0.8): Adjusted: codes from a bank are evidence during the session only.
