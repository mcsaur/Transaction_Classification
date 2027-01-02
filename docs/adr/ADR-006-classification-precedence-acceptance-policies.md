# ADR-006: Classification precedence and acceptance policies

- **Status:** Accepted by the owner, 2026-12-23; the order among rules (OD-09) on 2026-12-31
- **Baseline:** v0.5
- **Date:** 2026-12-15
- **Decision owner:** Project owner
- **Gate:** M4 and the order among rules approved
- **Open decisions:** none

## Context

A store can sell several kinds of goods, so one category per store is not enough. What the program guesses must never replace what the user wants. Decisions last only while the files are open; choices and rules that the user saves last longer (ADR-018).

## Alternatives considered

- One category per store: wrong for stores that sell many things.
- A language model first: hard to explain and expensive.
- One score from all evidence: mixes things that cannot be compared, such as a rule and a similar name.

## Decision

**Order.** The type of a row is decided first (Engine Design §4.1). Then the first step that gives a result decides the category:

1. the user's choice for this row,
2. for a refund, the purchase with the same payee, account and amount (owner, 2026-12-24; before rules since 2026-12-31),
3. a rule for the account, then a general rule, each by priority,
4. an "always" choice, for one account before all accounts. A default for a payee that is asked about each time has the same place, but only fills in the row,
5. the possible categories of the payee,
6. the bank's category, if the user matched it to one of their own,
7. otherwise the row stays in review.

A condition about something that is missing is never true.

The form for a row uses the same order when the user chooses a payee: it asks the program what the row would show with it (owner, 2027-01-02).

**Among rules** (OD-09; owner, 2026-12-31):

- A rule for one account comes before a general one, then the priority decides: high, normal or low. A lower rule is never tried.
- If rules of equal rank give different categories, the row stays in review and shows them. If they give the same one, the row is ready only if all of them are automatic.
- A rule chooses only the category, never the type. It does not apply to possible transfers and unknown types, or if its category does not suit the type.
- If the category of the rule that wins was archived, the row stays in review and says why. No lower rule and no "always" choice makes it ready with another category.
- A rule that only suggests comes before an "always" choice too. The trial run says how many rows would go back to review, before the user switches the rule on.

**What makes a row ready without a question.** Only what the user ordered: a rule marked as automatic, or an "always" choice. Everything else is a suggestion. With an "always" choice or a default, a payee that is asked about each time never makes a row ready. Neither does an automatic rule, which then only fills in the row (owner, 2026-12-31). The user can turn the question off for a payee.

**An "always" choice must not hide something else.** It remembers which type the bank's layout gave the row for which the user made it. If the layout gives a later row another type, which is not the type of the choice either, the choice is only filled in and the row stays in review. An assumed or unknown type does not count as another one. The row shows both types. "Select all" leaves such a row out, as for payees that are asked about each time; the user can still select it.

**What a refund pays back** (owner, 2026-12-24):

- Only an earlier purchase that is confirmed or ready counts, never one that only has a suggestion.
- Several such purchases with different categories give no suggestion. The user chooses.
- By itself, the match only fills in the row. An "always" choice for refunds makes the row ready only if it has the same category as the purchase, or if no purchase matches. If they differ, the row stays in review and shows both.
- For a refund, the category of the "always" choice for purchases from the same payee comes before the payee's possible categories. It only fills in the row and never makes it ready. An "always" choice made for refunds comes before it.
- **Exception for people who are asked about each time:** the purchase with the same payee and amount, and the "always" choice or default for money out, are left out. Both would suggest what the user sent to that person before, such as a gift, and not what the person repays. An "always" choice or default for money in still works. The gift category (key `gifts.gifts`) is never suggested for money in from such a person, whether it is a possible category or matched to the bank's. The user can still choose it.
- This step comes before a rule (owner, 2026-12-31). A rule works here like an "always" choice for refunds: an automatic one makes the row ready if it has the same category as the purchase, or if no purchase matches. If they differ, the row stays in review and shows both.

**What the program may suggest** depends on the type. A transfer never becomes spending by itself, and a refund never becomes income.

**Confirmed (OD-08).** A row that the user confirmed never changes by itself. The only exception is a merge of categories, which the user started: the row then has the category that stays. A payee or category that a confirmed row uses cannot be deleted.

**Undo (OD-08)** covers the decisions of the open session, step by step. Confirming many rows is one step. Undo never brings back a category or payee that no longer exists: after a merge, the category that stays is used; after a deletion, the row goes back to review and says why. If the step saved an "always" choice, undo offers to remove it, or to bring back the one that it replaced.

**Reasons.** Each row says which step decided and why. A match is never shown as a probability.

**Later steps** (past choices, similar names, models) come after all of these and may only suggest, or say that they do not know.

## Rationale and consequences

More rows need a look at the beginning, but no row is wrong without the user having asked for it. Each "always" choice and rule makes the next month shorter.

## Implementation and verification gate

| Issue | Shows |
|---|---|
| M4-01 | Suggestions suit the type; confirmed rows stay; merge and undo as above (CE-12, CE-14, CE-25) |
| M4-02 | "Always" choices, by direction and account (CE-23, CE-28); another type of the layout keeps the row in review, also with "Select all" and "Confirm many" |
| M6-01 | Rules before "always" choices, equal rank, missing values, limits in one currency (CE-03, CE-05 to CE-07, CE-10) |

Test results are recorded here before the gate counts as passed. The owner approved the order of rules (OD-09) on 2026-12-31.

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
- 2026-12-23: Text written anew without the wording for stored decisions (workspaces, stale workers, append-only history, locks, training labels). OD-08 decided by the owner and added. Still Proposed: the owner approves the new text separately.
- 2026-12-23: Accepted by the owner, except for the order among rules (OD-09). Added: what an "always" choice does if the layout gives another type, the place of a default, and undo of a step that saved a choice.
- 2026-12-24: Approved by the owner: what a refund pays back. The purchase with the same payee, account and amount comes before an "always" choice for refunds. The "always" choice for purchases from the same payee comes before the payee's possible categories, and never makes a refund ready.
- 2026-12-24: Exception for people who are asked about each time, approved by the owner: payments to that person are never used for a refund.
- 2026-12-24: Owner decision: for the same people, the gift category is never suggested for money in. Their other possible categories still count.
- 2026-12-31: Owner decision (OD-09): the order among rules, what an automatic rule does for a payee that is asked about each time, the purchase of a refund before a rule, and a rule whose category was archived. No part of this record is open any more.
- 2027-01-02: Owner decision: the form uses this order for a payee that the user chooses. The order itself is unchanged.
