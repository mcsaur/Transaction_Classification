# ADR-006: Classification precedence and acceptance policies

- **Status:** Proposed working decision — owner approval pending
- **Baseline:** v0.3
- **Date:** 2026-12-15
- **Decision owner:** Project owner
- **Gate:** M4–M5
- **Open decisions:** OD-08, OD-09 ([register](../Open_Decisions.md))

## Context

A merchant may sell multiple types of goods; learned guesses must not override user intent.

## Alternatives considered

Single merchant category: inaccurate for mixed merchants. LLM-first: opaque and expensive. Numeric score fusion: conflates incompatible evidence.

## Decision

Protect manual locks. Apply account-specific explicit rules before workspace rules, then descending numeric priority; equally ranked divergent outcomes require review. Evaluate typed, bounded predicates with three-valued logic; unknown never satisfies a positive condition. P0 auto-accept only eligible explicit auto_accept rules; merchant hints and suggest rules remain suggestions. Later history, ML and LLM follow precedence and abstain. Pin versions and revisions; preserve append-only decisions with compensating undo. Unlock retains category as suggestion and removes learning eligibility (proposed); only effective user-confirmed labels train.

## Rationale and consequences

More review initially but safer outcomes. Rule match, similarity and probability are distinct; do not fabricate confidence. Confirmed protection, transfer guardrails and category compatibility cannot be bypassed. State derivation and regex limits remain to validate.

## Implementation and verification gate

Test CAD gas-station <15 boundary, refunds/transfers, missing values, rule conflicts, locks, stale workers, undo/unlock, dry run and eligibility. Verify no prediction feeds training without confirmation.

Evidence is pending. Record test results and owner approval before marking the applicable gate complete.

## Related design documents

- [Engine Design](../Transaction_Classification_Engine_Design.md)
- [Database Design](../Transaction_Classification_Database_Design.md)
- [API Specification](../Transaction_Classification_API_Specification.md)
- [Testing Strategy](../Transaction_Classification_Testing_Strategy.md)

## Decision history

- 2026-12-15: Initial record derived from v0.3 baseline; no implementation validation claimed.
