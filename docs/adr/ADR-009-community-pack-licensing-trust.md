# ADR-009: Community pack licensing and trust

- **Status:** License accepted by the owner, 2026-12-16 (Apache-2.0); pack design proposed, owner approval pending
- **Baseline:** v0.3
- **Date:** 2026-12-15
- **Decision owner:** Project owner
- **Gate:** M0 license; M9 packs
- **Open decisions:** OD-12, OD-22 ([register](../Open_Decisions.md))

## Context

Open source should allow contributions without disclosing personal records or executing untrusted code.

## Alternatives considered

Executable plugins: flexible but arbitrary code risk. Central crowdsourced transaction collection: privacy risk. Bundling all public-looking data: licensing risk.

## Decision

Use declarative versioned packs for merchants, categories, rules and profiles. Validate schema, size, provenance, checksums, compatibility and license; preview activation and preserve private overrides and confirmed decisions. No personal transactions, aliases containing identifiers, models or feedback in public packs. The project license is Apache-2.0; data/model rights separately verified.

## Rationale and consequences

Community review and release management require effort. A checksum alone does not establish publisher authenticity; trusted distribution/signature approach remains open. No automatic download or execution of community code.

## Implementation and verification gate

M0: license approved and LICENSE file added; contribution policy still to be written. M9: reject malicious/oversized packs, verify rollback, ensure no private data export or silent rule activation; document provenance and license.

Evidence is pending. Record test results and owner approval before marking the applicable gate complete.

## Related design documents

- [Requirements](../Transaction_Classification_Requirements.md)
- [Security and Privacy Design](../Transaction_Classification_Security_and_Privacy_Design.md)
- [Standards and Taxonomy Design](../Transaction_Classification_Standards_and_Taxonomy_Design.md)

## Decision history

- 2026-12-15: Initial record derived from v0.3 baseline; no implementation validation claimed.
- 2026-12-16: Owner chose Apache-2.0.
