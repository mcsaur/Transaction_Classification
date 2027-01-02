# ADR-013: Reference data licensing and taxonomy mappings

- **Status:** Proposed. Approved by the owner only for the list of known brands (M6-04), 2026-12-31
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

**For the list of known brands** (owner, 2026-12-31): a compact file made from the Name Suggestion Index, with a fixed version, source, license (BSD 3-Clause) and checksum, and with the license text in the repository. Updated only by hand, never by the program. The files are in `packs/brands/`, and `scripts/make_brand_list.py` makes them from one exact commit of the source. The checksum is that of the brands in our file, so the program refuses a list that was changed by hand. The rest of this decision, with merchant codes and all other outside lists, stays open.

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
- 2026-12-31: Approved by the owner for the list of known brands only. Merchant codes and other lists stay Proposed.
- 2027-01-01: The list is in the repository (M6-04, part 1).
