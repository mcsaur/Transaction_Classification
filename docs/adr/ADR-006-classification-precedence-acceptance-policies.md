# ADR-006: Classification precedence and acceptance policies

- **Status:** Proposed, owner approval pending; needed at M4 and M6
- **Baseline:** v0.5
- **Date:** 2026-12-15
- **Decision owner:** Project owner
- **Gate:** M4; rule precedence M6
- **Open decisions:** OD-08, OD-09, OD-24 ([register](../Open_Decisions.md))

## Context

A merchant may sell multiple types of goods; learned guesses must not override user intent.

## Alternatives considered

Single merchant category: inaccurate for mixed merchants. LLM-first: opaque and expensive. Numeric score fusion: conflates incompatible evidence.

## Decision

Protect manual locks. Apply account-specific explicit rules before workspace rules, then descending numeric priority; equally ranked divergent outcomes require review. If no rule matches, apply an enabled remembered payee default ("always for this payee"), account-specific before general. Evaluate typed, bounded predicates with three-valued logic; unknown never satisfies a positive condition. P0 auto-accepts only what the user explicitly instructed: eligible auto_accept rules and remembered payee defaults. Both stay unlocked and neither counts as a confirmed label. Merchant hints and suggest rules remain suggestions. A mapped bank category is the weakest P0 suggestion. Transaction type is identified first, in a fixed order with a labelled fallback that each bank profile sets. Later history, ML and LLM follow precedence and abstain. Pin versions and revisions; preserve append-only decisions with compensating undo. Unlock retains category as suggestion and removes learning eligibility (proposed); only effective user-confirmed labels train.

## Rationale and consequences

More review initially but safer outcomes. Rule match, similarity and probability are distinct; do not fabricate confidence. Confirmed protection, transfer guardrails and category compatibility cannot be bypassed. State derivation and regex limits remain to validate.

## Implementation and verification gate

Test type identification order and fallback, defaults by direction and account, a small-purchase rule beating a payee default, CAD gas-station <15 boundary, refunds/transfers, missing values, rule conflicts, locks, stale workers, undo/unlock, dry run and eligibility. Verify no prediction feeds training without confirmation.

Evidence is pending. Record test results and owner approval before marking the applicable gate complete.

## Related design documents

- [Engine Design](../Transaction_Classification_Engine_Design.md)
- [Database Design](../Transaction_Classification_Database_Design.md)
- [API Specification](../Transaction_Classification_API_Specification.md)
- [Testing Strategy](../Transaction_Classification_Testing_Strategy.md)

## Decision history

- 2026-12-15: Initial record derived from v0.3 baseline; no implementation validation claimed.
- 2026-12-15 (v0.4): Added remembered payee defaults and the transaction type order. Requested by the owner.
- 2026-12-15 (v0.5): Fallback set per bank profile (Simplii money in is income, by owner decision); bank categories added as suggestions.
- 2026-12-16 (v0.8): Adjusted: decisions last for the session, so stored decision history, locks after export and stale workers no longer apply. The order of rules, "always" choices and suggestions is unchanged. Payments from and to people are always asked about.
- 2026-12-21: Type when nothing matches decided (OD-23): Simplii money in is income, USAA money in stays unknown. Owner decision. The rest waits for M4 and M6.
