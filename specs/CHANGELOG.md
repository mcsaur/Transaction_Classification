# Documentation changelog

## v0.3 — 2026-12-15

- Explicit CSV-only P0 transaction input/output; future formats are candidates. Separate format handlers from institution/target profiles and canonical records.
- Requirements: retain numbered FR/NFR identifiers; clarify CSV scope, local authentication and durable jobs.
- Standards and architecture: clarify adapter interfaces, authenticated offline deployment, durable worker semantics, and internal versus public API.
- Database and API: align format metadata, provenance, canonical `canceled` state and seven-day completed idempotency retention; leave executable contracts pending.
- Taxonomy and engine: preserve validated reported-code semantics, confirmed labels, protected classifications and optional AI.
- Security and testing: align parser safety, artifact lifecycle, privacy, synthetic fixtures and round-trip verification.
- Roadmap: align MVP milestones, MMEX feasibility spike, ADR-014 and release gates.
- Add documentation index and open decisions register; remove stale next-document instructions. Preserve v0.2 originals.

## v0.2

Added standards-based multi-dimensional classification, reference data governance, FR-029–032, engine design, security, testing and roadmap drafts.

## v0.1

Initial requirements, technology standards, architecture, database and API designs; taxonomy design subsequently added.

Documentation versions are independent of software SemVer. No implementation or test result is asserted by this history.
