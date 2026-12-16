# ADR-019: Not tied to one budget program

- **Status:** Accepted by the owner, 2026-12-16
- **Date:** 2026-12-16
- **Open decisions:** OD-34, closed

## Context

The owner uses Money Manager Ex (MMEX) today but may change. The project is open source and should help people who use something else. Earlier designs had two ports for files, but many rules named MMEX directly.

## Alternatives considered

- **Build for MMEX, generalize later.** Faster at first. But names, dates and duplicate rules of one program spread through the code, and taking them out later costs more.
- **A plug-in with code for every program.** Flexible, but running other people's code is a risk, and contributors must be programmers.
- **A data file per program, one writer per format.** Chosen.
- **Support many programs at once.** Delays the first useful version, and nobody can test them all.

## Decision

Three layers: neutral transactions, a target profile per budget program, and a writer per format. The core, services and writers never name a budget program. The first release supports MMEX and a general CSV. An invented second program in the tests proves that a profile is enough. The next milestone after the release adds more formats and one more real program.

## Consequences

Good: a change of budget program means choosing another profile. Contributors can add one without code.

Accepted: a profile can only describe differences that its schema knows. The schema will grow with the second and third real program. Some programs lose something, for example categories in OFX; the page says so instead of hiding it.

## Verification

TGT-01 to TGT-05.
