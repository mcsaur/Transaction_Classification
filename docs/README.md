# Documentation index — v0.9.4

New here? Start with the [project README](../README.md), which explains what the program is for.

2026-12-16 · The project is set up; the program itself comes next. Since v0.8 the program stores no transactions. The documents were rewritten for that and are about a third as long as before.

## Reading order

| Document | What it answers |
|---|---|
| [Requirements](Transaction_Classification_Requirements.md) | What should it do, and what not? |
| [System Architecture](Transaction_Classification_System_Architecture.md) | How is it built, and what happens from file to file? |
| [Export Design](Transaction_Classification_Export_Design.md) | What does it write, for which programs, and how are duplicates avoided? |
| [MMEX Integration](Transaction_Classification_MMEX_Integration.md) | What is special about Money Manager Ex, the first supported program? |
| [Import Profiles](Transaction_Classification_Import_Profiles.md) | How are the bank files read? |
| [Engine Design](Transaction_Classification_Engine_Design.md) | How does it find payee, type and category? |
| [Categories and Standards](Transaction_Classification_Standards_and_Taxonomy_Design.md) | Which categories, and why these? |
| [Settings Storage](Transaction_Classification_Database_Design.md) | What is saved, and where? |
| [API Specification](Transaction_Classification_API_Specification.md) | How do page and program talk to each other? |
| [Security and Privacy](Transaction_Classification_Security_and_Privacy_Design.md) | What could go wrong, and what prevents it? |
| [Technology and Standards](Transaction_Classification_Technology_and_Standards.md) | Which tools and rules? |
| [Testing Strategy](Transaction_Classification_Testing_Strategy.md) | How do we know that it works? |
| [Checklists for the first import](First_Import_Checklists.md) | How do I try the export in Money Manager Ex, step by step? |
| [Roadmap](Transaction_Classification_Development_Roadmap.md) | What is built, in which order? |

Also: [Open Decisions](Open_Decisions.md), [decision records](adr/README.md), [Contributing](../CONTRIBUTING.md), [Changelog](CHANGELOG.md) and [AGENTS.md](../AGENTS.md) for coding agents.

## Rules for the documents

- If two documents disagree, the one named for the topic above counts. Note the conflict and fix both.
- Requirement numbers (FR, NFR), decisions (OD, ADR) and test numbers never change their meaning. Withdrawn ones stay listed.
- The owner decides about scope. Everything is a draft until it is built and tested.
- Never put real bank data, names, amounts or account numbers here. Invent examples.

The longer design with stored transactions is in Git under v0.7.1.
