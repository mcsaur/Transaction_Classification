# ADR-013: Reference data licensing and taxonomy mappings

- **Status:** Proposed, owner approval pending; not before P1
- **Baseline:** v0.4
- **Date:** 2026-12-15
- **Decision owner:** Project owner
- **Gate:** M9, before any dataset is distributed
- **Open decisions:** OD-15, OD-16 ([register](../Open_Decisions.md))

## Context

Reference taxonomies evolve and have distinct licensing and meanings. Historical decisions must remain interpretable.

## Alternatives considered

Overwrite current code lists: loses reproducibility. Treat mappings as exact equivalences: misleading. Ship unverified datasets: legal risk.

## Decision

Use versioned taxonomy registry, releases, codes, source metadata and scoped assertions with reported/inferred provenance distinct from validation. Pin release and checksum; preserve deprecated/unknown codes and previous decisions. Directional many-to-many crosswalks support exact, source_broader, source_narrower, related and conditional; distinguish unmapped/not applicable. Validate licensing and attribution before bundling; allow authorized local imports. Registry and mappings are both P1; P0 ships only original starter categories as a versioned file.

## Rationale and consequences

Version management and mapping review add overhead. Exact dataset selections, licenses and crosswalks remain unverified; no conformance or redistribution claim.

## Implementation and verification gate

Test version upgrade/rollback, unknown code preservation, mapping direction and conditional evaluation, scope isolation and rejection of unapproved distribution.

Evidence is pending. Record test results and owner approval before marking the applicable gate complete.

## Related design documents

- [Standards and Taxonomy Design](../Transaction_Classification_Standards_and_Taxonomy_Design.md)
- [Database Design](../Transaction_Classification_Database_Design.md)
- [Security and Privacy Design](../Transaction_Classification_Security_and_Privacy_Design.md)

## Decision history

- 2026-12-15: Initial record derived from v0.3 baseline; no implementation validation claimed.
- 2026-12-15 (v0.4): Registry moved from P0 to P1 with ADR-012.
- 2026-12-16 (v0.8): Adjusted: code lists are files; no registry tables.
