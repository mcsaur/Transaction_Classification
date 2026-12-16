# ADR-010: AI model selection and evaluation

- **Status:** Proposed, owner approval pending; not before P2
- **Baseline:** v0.3
- **Date:** 2026-12-15
- **Decision owner:** Project owner
- **Gate:** M8–M11
- **Open decisions:** OD-13 ([register](../Open_Decisions.md))

## Context

AI should improve classification measurably, not become a dependency for routine bookkeeping.

## Alternatives considered

LLM-only: resource cost and unreliable confidence. Rules-only: useful baseline but limited generalization. Dedicated vector service: unnecessary initially.

## Decision

MVP deterministic offline. P1 history/fuzzy matching; P2 compare TF-IDF character n-grams + logistic regression, pgvector retrieval and small local Ollama models (1B–4B candidates). Restrict output to eligible categories or abstention, validate schema, no tools or external access. Use confirmed labels only; workspace-scoped features and retrieval. Evaluate incremental E0–E7 against temporal/group-aware holdouts; prevent duplicate/merchant leakage. Learned auto-accept disabled until evaluation and explicit policy approval.

## Rationale and consequences

Experimental 95% precision target must report coverage, sample size and uncertainty; 60/20/20 split only if suitable, support 5, similarity .85, retrieval 5–10 and timeout 30s are starting points, not validated. Model/license/hardware selection deferred.

## Implementation and verification gate

Benchmark precision, coverage, macro F1, correction rate, unseen merchant performance, latency and resource cost; compare stages on same holdout. Test invalid output, prompt injection, timeout, unavailable model and isolation.

Evidence is pending. Record test results and owner approval before marking the applicable gate complete.

## Related design documents

- [Engine Design](../Transaction_Classification_Engine_Design.md)
- [Testing Strategy](../Transaction_Classification_Testing_Strategy.md)
- [Security and Privacy Design](../Transaction_Classification_Security_and_Privacy_Design.md)

## Decision history

- 2026-12-15: Initial record derived from v0.3 baseline; no implementation validation claimed.
- 2026-12-16 (v0.8): Adjusted: no stored history. Experiments read an MMEX export opened by the user; vector search runs in memory instead of pgvector.
