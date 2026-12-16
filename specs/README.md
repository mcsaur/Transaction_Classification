# Documentation index — v0.3

2026-12-15 · Proposed design baseline. CSV-first scope is owner-confirmed; other proposed defaults remain subject to ADRs and validation.

## Reading order and authority

| Document | Governs |
|---|---|
| [Requirements](Transaction_Classification_Requirements.md) | Product scope and FR/NFR requirements |
| [Technology and Standards](Transaction_Classification_Technology_and_Standards.md) | Engineering conventions and toolchain |
| [System Architecture](Transaction_Classification_System_Architecture.md) | Component boundaries and workflows |
| [Database Design](Transaction_Classification_Database_Design.md) | Persistence, integrity and migrations |
| [API Specification](Transaction_Classification_API_Specification.md) | HTTP contracts |
| [Standards and Taxonomy Design](Transaction_Classification_Standards_and_Taxonomy_Design.md) | Reference data and provenance |
| [Engine Design](Transaction_Classification_Engine_Design.md) | Classification behavior and evaluation |
| [Security and Privacy Design](Transaction_Classification_Security_and_Privacy_Design.md) | Security controls and privacy |
| [Testing Strategy](Transaction_Classification_Testing_Strategy.md) | Verification and release evidence |
| [Development Roadmap](Transaction_Classification_Development_Roadmap.md) | Milestones and dependencies |

Read [CHANGELOG](CHANGELOG.md) and [Open Decisions](Open_Decisions.md) before implementing. ADRs will document rationale and approval status; AGENTS.md will instruct coding agents, not override requirements. If documents disagree, record the discrepancy, resolve it with the owner and update affected contracts/tests together. Do not silently implement one interpretation. The project owner approves scope changes; contributors propose amendments through reviewed changes. Keep FR-001–032 and NFR-01–12 stable and update traceability when behavior changes.

## Release boundary

P0: authenticated local application, CSV import and export, deterministic classification, review, reconciliation and recovery. Additional formats and AI are deferred. Money Manager Ex is targeted; compatibility claims require a verified version-specific round-trip or explicit scope revision. No public hosted service is authorized. No real bank data belongs in source control.

Next: ADR-001 through ADR-014, AGENTS.md, then M0. All documents are drafts; no software release or security certification is represented by this package.
