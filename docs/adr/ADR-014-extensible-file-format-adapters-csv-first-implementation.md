# ADR-014: Extensible file format adapters and CSV-first implementation

- **Status:** Accepted scope: CSV input, CSV and QIF output, and future extensibility (owner confirmed); implementation design proposed
- **Baseline:** v0.6
- **Date:** 2026-12-15
- **Decision owner:** Project owner
- **Gate:** M0–M2; M5 export
- **Open decisions:** OD-17, OD-18, OD-20 ([register](../Open_Decisions.md))

## Context

Owner explicitly wants multiple formats eventually, but CSV input, and CSV and QIF output, only for first version. Bank-specific layouts and budgeting app mappings differ independently of format.

## Alternatives considered

One parser per bank: duplicated format handling. Implement all formats now: delays usable release. CSV-specific core model: makes future formats expensive.

## Decision

Implement separate format reader/writer ports, versioned institution import profiles and target export profiles, and canonical transaction DTOs. P0 reads CSV only and writes CSV and QIF, with shipped Simplii and USAA profiles and a wizard for other layouts, generic CSV export plus targeted MMEX CSV. Configurable encoding/delimiter/header/date/column mapping and debit/credit or signed amount handling; preview validation, provenance and reconciliation. Reject unsupported formats explicitly; future formats are not commitments. QFX/OFX is the preferred second format because it normally carries a bank transaction ID for each entry, which would simplify overlap handling; QIF output for MMEX is in P0, because MMEX creates linked transfers and can skip duplicates only from QIF (OD-27); confirm with a real Simplii file inspected locally by the owner. No dynamic executable parsers from packs.

## Rationale and consequences

Requires clear interfaces and safe CSV formula handling; actual profile schema and limits pending. CSV is not complete backup. MMEX compatibility must be demonstrated on target version or owner approves scope exception; no unsupported claim.

## Implementation and verification gate

M0 synthetic MMEX spike, starting with transfers and card payments; M2 parser/profile contract tests, malformed inputs, exact money and duplicates; M5 generic export reconciliation and real target-version MMEX import with synthetic data, signs/dates/payees/categories/currency checks.

Evidence is pending. Record test results and owner approval before marking the applicable gate complete.

## Related design documents

- [MMEX Integration](../Transaction_Classification_MMEX_Integration.md)
- [Import Profiles](../Transaction_Classification_Import_Profiles.md)
- [Development Roadmap](../Transaction_Classification_Development_Roadmap.md)
- [Requirements](../Transaction_Classification_Requirements.md)
- [System Architecture](../Transaction_Classification_System_Architecture.md)
- [API Specification](../Transaction_Classification_API_Specification.md)
- [Testing Strategy](../Transaction_Classification_Testing_Strategy.md)

## Decision history

- 2026-12-15: Initial record derived from v0.3 baseline; no implementation validation claimed.
- 2026-12-15 (v0.4): Export gate renumbered; QFX/OFX named as preferred second format.
- 2026-12-15 (v0.5): Two real bank layouts confirm the split between format and profile: both are CSV and need no second reader.
- 2026-12-15 (v0.5.2): Recorded MMEX importer behavior from the 1.9.5 source; QIF named as candidate second output.
- 2026-12-15 (v0.6): Owner added QIF to the first-version outputs.
- 2026-12-16 (v0.8): Files stay in memory; "versioned profiles" now matter for the transaction number, because it depends on the original text column (ADR-017).
