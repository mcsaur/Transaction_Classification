# Documentation changelog

## v0.5 — 2026-12-15

Changes after comparing the design with real Simplii and USAA downloads. Only counts and invented samples are recorded.

- Added [Import Profiles](Transaction_Classification_Import_Profiles.md) with both bank layouts, type patterns and steps for adding a bank.
- Added FR-036 (skip pending rows) and FR-037 (bank payee name and category as suggestions).
- The transaction type fallback is now set per bank profile. Simplii: money out is expense, money in is income (owner decision).
- Type patterns can also use the bank's category, which is the only sign of a cash withdrawal in USAA files.
- Aliases can match the start of a name, because Simplii cuts merchant names to 15 characters.
- Overlap matching uses the bank's original text only, never its cleaned name or category.
- The preview warns when a file seems to belong to another account.
- New open decision OD-25: how to treat cash deposits.

## v0.4 — 2026-12-15

Scope changes requested by the owner after a design review. ADR details remain proposed.

- Moved the documents from `specs/` to `docs/`, which is where AGENTS.md already pointed.
- Roadmap: thin path first (import, payees, review, export), then rules and hardening. Milestones M4–M6 are renumbered: M4 is review and remembered corrections (was M5), M5 is export (was M6), M6 is contextual rules (was M4).
- Added FR-033 (remember a correction), FR-034 (reverse an import) and FR-035 (track exports). FR-001–032 keep their numbers.
- Added an explicit order for identifying transaction type, and a table of which category kinds each type accepts.
- Overlapping statements are matched by counting identical rows and confirmed in one step.
- Moved to later phases: MCC/BTC evidence and the taxonomy registry (FR-029, now P1), job leases and fencing, and `Idempotency-Key` support.
- Resolved contradictions: classification starts automatically after import; a transaction with no decision is `unclassified`; workspace rules use `category_id` and portable packs use `category_key`; matching text uses Unicode NFKC; `not_checked` means no code list is installed and `unknown_release` means a list is installed but the code's release is not known; the currency field is `currency_code`.
- Python 3.14 replaces 3.13, which now receives security fixes only.
- AGENTS.md shortened; details live in the governing documents.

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
