# Transaction Classification — Engine Design

**Draft v0.9.4 | 2026-12-22 | Proposed; tested only with a script on history, see MMEX Integration §6**

## 1. What the engine does

For every open transaction it answers three questions, in this order: **who** (payee), **what kind** (type) and **what for** (category). Each answer carries the method that produced it and a reason in plain words. "I don't know" is a valid answer and leads to the review.

- The original text, date and amount never change.
- What the user decided wins over everything automatic.
- A merchant can have several categories, and a payee does not have to be a merchant.
- No percentages are shown for rules or text matches, because they are not probabilities.

## 2. The order

```mermaid
flowchart TD
    A[Transaction] --> B[Clean up the text]
    B --> C[Recognize the payee]
    C --> D[Determine the type]
    D --> E{Rule?}
    E -->|equal rank, different result| R[Review]
    E -->|automatic| OK[Ready]
    E -->|suggest| R
    E -->|none| F{Always choice?}
    F -->|yes| OK
    F -->|no| G[Suggestions: possible categories,<br/>bank category, later history]
    G --> R
    R --> U[User decides]
    U -. always .-> F
```

| Step | Phase |
|---|---|
| Cleanup, payee, type, rules, "always" choices, hints, bank category | P0 |
| Past choices from an existing budget, similar spelling | P1 |
| Conventional classifier, embeddings, local model | P2 experiments |

The first step that gives a result ends the search. Later steps never overrule it.

## 3. Building blocks

```python
@dataclass(frozen=True)
class Result:
    outcome: Literal["match", "suggest", "conflict", "none"]
    category_id: UUID | None
    method: str          # rule, payee_default, hint, bank_category, history, ...
    reason: str          # shown to the user
    evidence: tuple[str, ...]

class Step(Protocol):
    def evaluate(self, tx: Transaction, settings: Settings) -> Result: ...
```

The code so far: `core/review.py` suggests from the possible categories. The other steps follow with their issues.

A step is a pure function: same transaction and settings, same result. It does not read files, save anything or call the network. The session service runs the steps and keeps the results in memory. When a setting changes, all rows that the user has not confirmed or left out are evaluated again.

## 4. Cleanup and type (P0)

Cleanup works on a copy:

1. Split texts with fixed positions, such as store, city and region, and keep only the name. This comes first, because joining spaces would move the positions.
2. Unicode NFKC, lower case, single spaces.
3. Remove the bank's fixed words at the end, only after the beginnings that the profile names. Then remove its fixed words at the start, for example `POS MERCHANDISE`. Only whole words count.
4. Remove references that change every time, such as order numbers, masked card numbers and exchange-rate text, where the profile names them.
5. Keep meaningful digits: `7-Eleven` and `Studio 54` are names.
6. If nothing is left, the whole text stays, after step 2 only.

What to remove is in the bank's profile ([Import Profiles](Transaction_Classification_Import_Profiles.md) §7). Without such settings, only step 2 happens.

| Original | Cleaned |
|---|---|
| POS MERCHANDISE MOBIL@ - 4133 | mobil |
| POS PURCHASE DISNEY PLUS | disney plus |
| EFT DEBIT EXAMPLE PROPERTY MGMT CHEQUE | example property mgmt |
| EXAMPLE MARKET*2K4AB1CD3 | example market |
| PAYPAL *EXAMPLE | paypal *example |
| NSF FEE | nsf fee |

The cleaned text is only for matching. The transaction number always uses the original text, so better cleanup never changes a number (Export Design §3).

### 4.1 Identifying the transaction type

Use the first step that applies and show which one it was:

| Order | Method | Source |
|---|---|---|
| 1 | `user` | The user set it on this row |
| 2 | `payee_default` | An "always" choice for this payee, direction and account, unless the layout gives another type (§8.1) |
| 3 | `profile_pattern` | The first matching text pattern of the bank's profile |
| 4 | `fallback` | The profile's setting for money out and money in, marked as assumed |

Steps 1 and 2 follow with payees and the review (M4). A zero amount is `unknown` before any step. A pattern tests whether the original text or the bank's category starts with a value or is it, ignoring spaces at the ends and case, optionally for one direction only ([Import Profiles](Transaction_Classification_Import_Profiles.md) §7). The row shows which step decided, and for a pattern which one. A change to or from `transfer_candidate` can change the transaction number of a row (Export Design §3).

The checked patterns for Simplii and USAA are in [Import Profiles](Transaction_Classification_Import_Profiles.md). Starting points for a new bank:

| Text | Type |
|---|---|
| Credit card payment, payment received | `transfer_candidate` |
| Transfer between own accounts; cash withdrawal or deposit | `transfer_candidate` |
| Service charge, overdraft fee, interest charged | `fee` |
| Refund, return, reversal | `refund` |
| Person-to-person payment | `transfer_candidate`, then ask what it was for ([Taxonomy Design](Transaction_Classification_Standards_and_Taxonomy_Design.md) §6.3) |

| Fallback | Money out | Money in |
|---|---|---|
| New bank | `expense` (assumed) | `unknown` |
| Simplii (owner decision, OD-23) | `expense` (assumed) | `income` (assumed) |
| USAA (owner decision, OD-23) | `expense` (assumed) | `unknown`, usually a merchant refund |

A zero amount is always `unknown`. An assumed expense takes part in rules like any other expense.

These kinds of category suit a type. This holds for automatic steps and for the user, who can choose another type first:

| Type | Kinds |
|---|---|
| `expense` | expense, neutral |
| `fee` | expense |
| `refund` | expense, so the money returns to where it came from |
| `income` | income |
| `transfer_candidate` | transfer, neutral |
| `unknown` | none |

**Choosing a category can set the type,** but only for a possible transfer and an unknown type. The page shows the new type before the user confirms:

| Chosen category | Money in | Money out |
|---|---|---|
| expense | `refund` | `expense` |
| income | `income` | refused |
| transfer | `transfer_candidate` | `transfer_candidate` |
| neutral | stays; an unknown type is chosen by the user | the same |

So the repayment of a friend goes to the category of the purchase (OD-28). All other types stay as they are. If the user chose the type, it stays with another category too. If a category does not suit, the page says why and offers the type that suits, which changes only with a click. Income is never offered for a refund.

So a transfer never becomes spending by itself. A refund goes to the category of the original purchase, as far as the program can find it (§8.2). Whether a loan payment is interest or repayment cannot be seen in the text and is not guessed.

## 5. Recognizing the payee

### 5.1 By identifying text (P0)

Each payee has texts that identify it. A text matches the whole cleaned name (`exact`), its start (`prefix`), or words anywhere in it (`contains`), for one bank or for all.

- Three steps decide, in this order: a text for this bank beats one for all banks, then an exact match beats a prefix, then a longer prefix beats a shorter one. So a prefix for this bank beats an exact text for all banks. A `contains` text decides only if none of these fits.
- **A `contains` text is the last resort** (owner decision, 2026-12-27). It decides only if no exact text and no prefix fits, for this bank or for all, and the bank's layout does not say cash. Among several, one for this bank beats one for all banks, then a longer one beats a shorter one.
- It matches whole words only, whatever its length, and needs at least two characters (owner decision, 2026-12-27; five at first). Letters, digits and apostrophes (`'` and `’`) continue a word; spaces and signs begin and end it. So `lender` matches `eft example lender inc.`, `paypal *lender`, `lender.com` and `lender-12`, but not `lenders`, `lender12` or `lender's`, and `fuel` matches `main st fuel`, but not `refuel`. There are no wildcards.
- Only the user can choose `contains`; the program never proposes it. Before saving, the page shows the same as for a prefix. A common word such as `the` can fit many names: if not all are listed, the page says how many there are. It also shows how many rows stay cash and how many go to review because a text of another payee fits equally well. It says that with an "always" choice, every new name with these words is ready without review.
- If two payees still fit equally well, the row goes to review. This can happen with two different `contains` texts of the same length. Otherwise it happens only if both have the same text for the same bank. The program refuses to save that (M3-02); the check stays as a second safeguard, for example for imported settings.
- "This bank" is the bank name of the account, compared without case and extra spaces. An account without a bank name uses only the texts for all banks. Two accounts at one bank need the same name.
- A text is simplified like the cleaned text (§4, step 2), but not cleaned: the fixed words of a bank stay in it. With `POS MERCHANDISE` in it, it would match nothing.
- A prefix needs at least two characters, counted after simplifying, and the page shows what else it would match before it is saved. Names that already belong to another payee are marked. From five characters on, it can end inside a word, because banks cut names short. So `mobil` also matches `mobility shop`.
- A prefix with two to four characters matches whole words only (owner decision, 2026-12-26): a space or the end of the name must follow. So `mac` matches `mac`, `mac windsor` and `mac #12`, but not `macys`, `mac's convenience` or `mac-windsor`. Only the user can enter such a short one; the program never proposes it. There are no wildcards.
- A short prefix for one bank also beats longer texts for all banks, because the bank comes first. Before saving, the page names the texts of other payees for all banks that begin with the same whole word, unless that payee has its own text for the bank that keeps its rows. This is only a note. To keep both, the user saves the longer text for this bank too.
- For a whole name, the page points out other open names without a payee that start the same way, because the names of one store often differ only in a branch number. The possible starts are the name itself and what comes before each number in it, with at least five characters. The longest one counts that another name continues with a whole word or number. So `example store 12` and `example store 34` share `example store`, but `example store 123` does not continue `example store 12`. The user can use this start; the program never does so by itself. Cash rows do not count.
- If the cleanup of a layout later removes more words, a saved text that contains them no longer matches. The row then goes to review; it never gets a wrong payee because of this. When cleanup can be edited (M8), the page warns about such texts.
- The same store usually needs one text per bank, because banks write it differently.
- If no exact text and no prefix matches, a profile pattern can say that the payee is cash, for example for every cash machine. These texts of the user come first; a `contains` text comes after cash, also if there is no payee for cash yet. The payee is found by its kind `cash`, never by its name, so renaming it or using another language changes nothing. One active payee of that kind: use it. None: suggest creating one. More than one: the row goes to review. Nothing is created silently.
- The texts of a payee that is switched off match no rows.
- If nothing matches, show the bank's cleaned name, if there is one, as a suggestion for a new payee. If the bank gives several, the most frequent one counts, then the first by alphabet. Never create payees silently.

### 5.2 By similar spelling (P1)

Compare with the known texts and show the closest payees. Starting values to be tested: similarity of at least 0.85 and a lead of 0.10 over the next one. It remains a suggestion; names of people and short names need extra care.

## 6. Merchant and bank codes (P1)

Some banks send a merchant code (MCC) or an ISO 20022 transaction code. Neither checked bank does. If one appears, it is evidence for a suggestion and a possible rule condition. Details are in [Taxonomy Design](Transaction_Classification_Standards_and_Taxonomy_Design.md) §4 and §5.

## 7. Rules (P0)

A rule is checked data: conditions, a category and a mode. The calculation is in `core/rules.py`. Decided by the owner on 2026-12-31 (OD-09).

```json
{
  "name": "Small purchase at a gas station",
  "is_active": true,
  "priority": "normal",
  "account_id": null,
  "conditions": [
    {"field": "merchant_type", "values": ["gas_station"]},
    {"field": "expense_amount", "op": "lt", "currency": "CAD", "value": "15.00"}
  ],
  "mode": "suggest",
  "category_id": "<id of Food:Snacks>"
}
```

| Field | Tests |
|---|---|
| payee, merchant_type, account, transaction_type, currency | is one of the values |
| original_text, cleaned_text | is, starts with or contains one of the values |
| amount (signed), expense_amount (without sign, only for the type `expense`) | equal to, less than, at most, more than, at least, between |
| date | on, before, after, between |

- **All conditions must be true.** For "or", a condition has several values, or the user makes a second rule. There are no groups and there is no "not". A rule has 1 to 20 conditions with up to 100 values each.
- **Texts are compared as for payees** (§5.1): "contains" and a start of 2 to 4 characters match whole words only, and a longer start can end inside a word. The original text is only simplified, so the bank's own words stay in it. There are no text patterns.
- **An amount limit always has its currency.** A limit in CAD never applies to USD.
- **The number itself** is not included in "less than" and "more than", and is included in "at most", "at least" and "between". The page says so in words, for example "less than 50.00" and "50.00 or more". A date is not included in "before" and "after". Amounts are decimal text.
- A condition about something that is missing is *unknown*, and a rule applies only when all of its conditions are true. A payee without a merchant type meets no condition about it. The page with the rules says how many payees have none.
- **A rule chooses only the category, never the type.** It applies only to `expense`, `fee`, `refund` and `income`, as the bank's layout found them, and only if its category suits the type (§4.1). So a possible transfer never becomes spending because of a rule. For the same reason, no rule applies to a row if the user's "always" choice or default for its payee says that it is a transfer or a refund, and the layout found something else, for example only assumed spending.
- `automatic` makes the row ready, but not for a payee that is asked about each time (§8.1). `suggest` shows it in the review. New rules start as `suggest`.
- **Refused:** no or too many conditions or values, an unknown value, a text that is too short, a wrong currency or number, a range that ends before it starts, a limit that no purchase can meet, and a category that suits none of the types.

**Two rules for one store.** At a drugstore, purchases under CAD 50 are mostly snacks and larger ones mostly beauty products: one rule with `expense_amount` less than 50.00, one with 50.00 or more. The editor warns about amounts that no rule or both rules would match.

**Which rule wins:** a rule for one account before a general rule, then the higher priority (high, normal, low). A condition about the account does not change the rank. A lower rule is not tried.

- If rules of the same rank give different categories, the row goes to review and shows them. If they give the same one, it is ready only if all of them are automatic.
- If the winning rule has an archived category, the row stays in review and says why. No lower rule and no "always" choice makes it ready with another category.
- For a refund, the purchase that it pays back comes first (§8.2).

**Trying a rule** shows its effect on the open rows and saves nothing.

## 8. "Always" choices and suggestions (P0)

### 8.1 Always for this payee

A correction offers "just this one" (selected at first; "just these" for several rows) and "always for this payee". The second saves:

- **For:** the payee, money out or money in, and optionally one account. A choice for one account beats a general one.
- **What:** type and category.
- **Recognition:** the page shows the payee and the text that identifies it. A new payee, its kind and its text are saved in the same step; otherwise next month's row would not be recognized. The same goes for a saved payee that does not recognize the row yet. Cash rows need no text.
- **The name of a new payee:** the form starts with the bank's own name, without the city if the layout says where it is (Import Profiles §7), otherwise with the cleaned text, in which each word gets a capital. The text to recognize the payee by has none. The bank's name is not used if the layout suggests a person. Several rows get a name only if all have the same. If a saved payee has this name, also one that is switched off, the form starts with that payee. A row without a payee says what the bank calls it, if the bank gives a name, and its button opens the form for the suggested name. A possible transfer has no button, because it may need no payee. Nothing is saved before the user confirms, and "just this one" stays selected (owner, 2026-12-26).
- **The kind:** the form starts with the one that the bank's layout suggests for one of the rows, such as "Person" for an e-transfer (Import Profiles, `suggested_kind`). The user can change it. The suggestion never chooses a payee.
- **Ask each time:** the form shows this setting for a new payee. It is selected at first for a person and a payment service, and if the bank's layout suggests it for one of the rows, such as a check deposited by phone (Import Profiles, "Ask each time"). The user can change it. A saved payee keeps what it has.
- **The text for several rows with different names** is the start that they share (owner decision, 2026-12-24). It ends at a whole word or number and has at least five characters: `the bistro` and `the body shop` share nothing. A name that the bank cut short can end with an incomplete word, so `invented hardwa` and `invented hardware` share `invented`. Without such a start, one text cannot recognize all rows, and the choice is refused as below. Before saving, the page shows how many other open rows the text matches, with their names.
- **Rows from several banks with different names** cannot get one text, because banks write the same store differently (owner decision, 2026-12-24). The page explains that each bank needs its own text and suggests no shared start. The user corrects the rows of one bank first, then those of the next one with the same payee. Only rows that the payee does not recognize yet need a text. If the name is the same at all banks, the user chooses the bank or all banks, as for one row.
- **Several rows:** only if they get the same payee, type and category and go in the same direction. For one account only, they also need the same account.
- **If it is refused:** nothing is saved or decided. The page keeps what the user entered, names the rows that would not be recognized, and offers "just these" instead.
- **Effect:** matching rows are ready without review, in this session at once and in all later ones. The reason reads "You chose Automobile:Gas for Mobil on 15 December". The year is added if it is not the current one: "on 15 December 2026".
- **Rules win:** with the gas station rule above, CAD 8.75 at Mobil is suggested as snacks and CAD 60.00 is gas.
- **Changing it:** the payee page lists all choices. The user can choose another category or type, switch a choice off, or delete it. The page offers only what suits the direction, and never changes the type by itself. A new one for the same payee, direction and account replaces the old one, also one that is switched off.
- **Deleting it:** the program does not ask first, but offers to bring the choice back exactly as it was, also with its day, the layout's type, and switched off. The offer ends when the user leaves or reloads the page. A newer choice for the same payee, direction and account is never overwritten. Deleting the payee also ends the offer.
- **After each of these actions** (saving, switching off or on, deleting, bringing back), the program says how many open rows became ready and how many went back to review. If the choice is in use and still sends rows back, it also says why: the category is archived, the layout gives the rows another type, or the user bought something for the same amount in another category (§8.2). If no row changed, it says nothing about rows.
- **Undo:** the rows are as before at once. Then the page offers to remove the choice, or to bring back the one that it replaced. A new payee and its text stay, and the page says so.
- **An archived category:** the choice stays saved but makes nothing ready, and the row says why.

**A choice must not hide something else** (owner decision, 2026-12-23). It remembers which type the bank's layout gave the row for which the user made it. A later row is ready if the layout gives it the same type or the type of the choice, or if its type is only assumed or unknown. Otherwise the choice is filled in, but the row stays in review. So a possible transfer does not become spending because of an older choice for the same store, while a rent paid by e-transfer is ready if the choice was made for such a row. The row shows both types: "Your choice: spending. The bank's text looks like a transfer." "Select all" leaves it out, as for payees that are asked about each time; the user can still select it.

If the user selected rows to which the layout gave different types, the first one in the order of the list counts. An assumed type and the type of the choice are passed over, because they need no exception. The page says so before saving, and that later rows of the other types stay in review (owner decision, 2026-12-24).

For stores that sell everything, the page says that one category may not fit.

**People are asked about each time,** even when earlier payments all had the same category. Choosing "repays something I bought" makes the row a refund and asks for that category. The question can be turned off for one person, for example for a monthly shared bill.

The form asks "What was this for?" with the answers in Taxonomy Design §6.3, and only with those that suit the direction. It also asks for a new payee that is saved as a person. An answer sets type and category, and the user still confirms the row:

- For something the friend repays and for the user's own share, the user chooses the category.
- The other answers use the categories of the starter list, found by their keys, so another name does not matter. If one is missing or archived, the form says so and the user chooses another one. The program never adds it.
- Choosing a category without an answer is enough. The form then shows the answer that suits it, also for a default.
- The answer itself is not sent or saved, only type and category.
- For several rows, the form asks once, if money went in the same direction for all of them.

**The same applies to payment services and checks deposited by phone,** because the bank text does not say what the money was for.

**A default saves typing (owner decision, OD-38).** For a payee that is asked about each time, the correction offers "just this one" and "use as default" instead of "always". Later rows arrive with the default filled in and the status Needs review. The user accepts it with one key or click, or picks something else. Picking something else changes only this row; the default stays until the user sets a new one. "Confirm many" includes such a row only if the user selected it.

**Learning from an existing budget (FR-038):** propose an "always" choice when a payee has at least two past transactions in one direction and all have the same category. For a vague category name, the user decides payee by payee. The user approves the list ([Export Design](Transaction_Classification_Export_Design.md) §6).

### 8.2 Suggestions

1. The payee's possible categories that are in use and suit the type (§4.1). One is suggested; several are shown as a choice.
2. The bank's category, if the user mapped it to one of their own, and if the payee gives none that suits. It has to suit the type too. If several of the payee suit, the user chooses among them. Good for confirming many rows at once, but never automatic, because banks are sometimes wrong.

**Another payee in the form** (owner, 2027-01-02). If the user chooses a payee, the form fills in the category that the rows would have with it. It is the calculation of the review, with every step of ADR-006, so the list and the form never differ.

- **The type too,** if an "always" choice or default gives one. With another payee, a category and a type that were filled in change back or to the new ones. What the user chose or confirmed stays.
- **The form says what was filled in and why,** in the words of the list. If several categories are possible or rules disagree, it says so and the user chooses.
- **Several rows:** the category is filled in only if all of them would get the same one.
- **A payee that is not saved** has no choices or categories. A rule about something else and the category of the bank still count.
- **Possible transfers and unknown types** stay as in the list: nothing is filled in that would change the type. If a refund fits, the form offers it with one button.
- **If the program does not answer,** the category stays empty, and the form says so. The user can still choose and confirm.

**For a refund,** the purchase that it pays back comes first, even before a rule (owner decision, 2026-12-31) and an "always" choice for refunds (owner decision, 2026-12-24, [ADR-006](adr/ADR-006-classification-precedence-acceptance-policies.md)):

- It is a purchase in the open files with the same payee, account and amount, on the day of the refund or before, that is confirmed or ready. One that only has a suggestion does not count. Its category must be for spending and in use.
- It only fills in the row. The same as below goes for a rule: with the same category, the rule decides; otherwise the row stays in review and shows both. This is also so if the rules disagree, or if the category of the rule is archived. An "always" choice for refunds still makes the row ready if it has the same category, or if no purchase fits. If they differ, the row stays in review with the category of the purchase, and shows the choice too. "Select all" leaves it out. A row that was ready can go back to review this way, when the user confirms or corrects the purchase. The message then says how many refunds went back and why, also after undoing.
- If there are several such purchases with different categories, nothing is suggested, and the user chooses, also with an "always" choice.
- Another amount gives no suggestion, because a store can sell everything. The form then shows up to three earlier purchases from the same payee in the open files, the newest first, with date, amount and category. They are confirmed or ready too, but can be from another account, because a refund can arrive on another card; the form names that account. One click takes over the category, and the user still confirms the row. If there are none to choose from, the form says how many earlier purchases from the payee still need review, or that the open files have none. The form shows this for one row at a time, and also if money comes in and the type is unknown. Then it starts with "If this is a refund:", and says nothing if the open files have none, because the row can be anything, such as wages (owner decision, 2026-12-24).

If no purchase fits, no rule applies and there is no choice for refunds, the "always" choice or default for purchases from the payee, which is for money out, comes before the two sources above (ADR-006). It never makes a refund ready.

**Exception for people who are asked about each time** (§8.1; owner decision, 2026-12-24, ADR-006): neither the purchase with the same payee and amount nor the "always" choice or default for money out is used for a refund. They would suggest what the user sent to that person before, such as a gift, and not what the person repays. The form then also shows no earlier purchases and no sentence about them. An "always" choice or default for money in still works. The person's possible categories still count, and one is suggested if exactly one fits. Only the gift category (key `gifts.gifts`) is never suggested for money in, also not from the bank's category; the user can still choose it. If the question is turned off for the person, the exception does not apply.

If money comes in and the type is unknown, the row stays as it is, but it says what it would be as a refund, and the form offers that with one button, for example "Refund to Food". This also counts the sources above. The type changes only when the user agrees.

### 8.3 Looking up a store

A name does not always say what a store sells: something that sounds like a restaurant can be another kind of shop. Three ways to find out, in this order:

1. **Button "Look up" (P0).** On the row and in the form to correct it. Opens a web search for the store name in a new browser tab. Before it opens, the user sees the search words in a field and can change them. They start as the cleaned name, and never contain the amount, date, account, bank or original text. There is no button for people, for payees that are asked about each time, for rows whose layout suggests a person, for cash or for possible transfers (OD-33; [Security](Transaction_Classification_Security_and_Privacy_Design.md) §5.1). The user reads the answer and chooses. No account, key or cost, and it finds small local stores too.
2. **Offline list of known brands (P1, M6-04; the list and the search are done, §8.4).** The open [Name Suggestion Index](https://github.com/osmlab/name-suggestion-index) of the OpenStreetMap community, which links brand names to kinds of shops. In a check against a real history it knew 82 of 171 cleaned store names, about 70 of them usefully. It misses small and local stores, says "parcel locker" for an online marketplace, and can match a wrong name. So it only suggests a merchant type.
3. **Local AI model (P2).** Compared with the two above before it is used.

Once the user has chosen "always", the answer is saved with the payee, and nobody has to look again.

**Automatic lookup over the internet is not planned.** It would send the user's stores to another company every month, need an account or key, and still need a person to check. Names of people are never offered for lookup.

### 8.4 The search for known brands

The data is in `packs/brands/`: about 3,600 names from the Name Suggestion Index, our own short list for online stores and subscriptions, and a file with the words that the search uses. The search takes the cleaned text of a row and returns up to five brands, each with its merchant types. It only suggests. If one of these files is damaged, the program starts without brand suggestions and says so.

**What does not count:** case, accents, apostrophes, signs, and "The" at the start.

**Order:**

1. The same name, also if one group with a digit follows it, such as the number of a store.
2. Names that the bank cut short: they start with the whole text, which needs at least 5 letters. The shortest comes first.
3. Names that stand alone, followed by country or company words (see below).
4. Other names at the start of the text, as whole words. The longest comes first.

**After a star.** Services for payments write "PAYBRAND *EXAMPLE ONE". If nothing matches the whole text, the part after its first star is searched in the same way. A code there, with at least five letters and digits and one of them a digit, matches nothing.

**Names that stand alone** (owner, 2027-01-01). Some brands are a single everyday word, which other stores have in their names too. After such a name, only these can follow:

- up to two country or company words from the file, such as "canada", "inc" or "stores". "Of canada" counts as one word. At the end of the text the bank can have cut the last one short, from 3 characters: "of can", "of canada sto";
- then one group with at least one digit, also after "#" or "@".

So "example x12345", "example canada inc" and "example of canada 12" match the brand "Example", and "example cleaners" and "example canada pizza" do not. Names with up to three letters or digits always stand alone. A few words that say nothing, such as "pizza", are not in the list. The script that makes the list has both lists of everyday words.

**The type that fits comes first** (owner, 2027-01-01). If the rest of the text has a word for a type, this type is the first, even if the list does not have it for this brand. "example club gas 123" offers "Example Club: Gas station" first. The last word can be cut short too, from 4 letters. Nothing is chosen by it. The words are English and French.

**In the review** (owner, 2027-01-02). A row comes with up to five suggestions if it needs a review or is marked as unknown and no text finds a payee. There are none for rows whose layout suggests a person or to ask each time, for cash and for possible transfers. The page shows them in the second half of part 2 of M6-04.

- **Saved payees come first.** Their names are searched in the same way, so "EXAMPLE TIRE #12" finds the saved payee "Example Tire" even if none of its texts fits. Payees that are switched off, people, own accounts and cash are left out: a store can have a first name or a surname in its name.
- **A saved payee has only its own merchant type,** or none. It is only chosen, never changed.
- **A brand whose name a payee has already** is not offered again, whatever that payee is, because two payees cannot have the same name.
- **With "always",** the merchant type of a new payee is saved in the same step. "Just this one" saves no payee, so no type either.

## 9. Results

| Situation | State of the row |
|---|---|
| User confirmed or corrected | Confirmed; never changed automatically, except after a merge that the user started |
| User marked it as unknown, or left it out | Marked as unknown, or left out; never changed automatically |
| Automatic rule | Ready; for a payee that is asked about each time, needs review, filled in |
| Rule whose category was archived | Needs review, and the row says why |
| Automatic rule for a refund, but the purchase has another category (§8.2) | Needs review, with the category of the purchase; both are shown |
| "Always" choice | Ready, unless undoing could not bring back what the user had decided about the row: then it needs review |
| "Always" choice, but the layout gives another type (§8.1); default of a payee that is asked about each time | Needs review, filled in |
| "Always" choice for refunds, but the purchase has another category (§8.2) | Needs review, with the category of the purchase; both are shown |
| Both sides of a transfer between own accounts (Export Design §4) | Needs review, filled in; ready only if both rows are ready because of an "always" choice |
| Rule with `suggest`, hint or bank category | Needs review, with a suggestion |
| Rules disagree | Needs review, with both results |
| Nothing found, or type unknown | Needs review |

Confirming is for this session. Only "always" choices and rules are remembered.

## 10. Reasons

Each row can answer "why?" in one sentence, for example:

- "Suggested category: Food: Snacks. Your rule "Small purchase at a gas station" gives it."
- "You chose Pets for Example Pets on 2 November." With the year if it is not the current one.
- "The bank calls this *Pet Food & Supplies*, which you mapped to Pets."
- "Assumed to be spending, because money went out."

## 11. Learning from past choices (P1)

The program keeps no history, but the budget program does. When the user opens an export of it, count past categories by payee, direction, currency and amount range, and suggest the most common one. Starting values to be tested: at least five past transactions, a share of at least 70% and a lead of 20 points. Suggestions only. When a correction repeats three times, offer a rule or an "always" choice.

## 12. AI experiments (P2)

Only after P1 is measured, and only to fill what the steps above leave open.

| Experiment | Question |
|---|---|
| E1 | How good are payee texts, "always" choices and rules alone? |
| E2 | What do past choices and similar spelling add? |
| E3 | Does a conventional classifier on text, type and amount (TF-IDF and logistic regression) add more? |
| E4 | Do embeddings find better matches than spelling? |
| E5 | Does a small local language model add anything after all of these? |

Rules for all of them: compare on the same data; split by time, and separately by unseen payees; never tune on the final test set; report correct, wrong and "don't know" with counts, time and memory. A model runs on the user's computer, gets only what it needs, may only choose an allowed category or abstain, and never makes a row ready by itself. A step that does not clearly help is not shipped.

## 13. Measuring

| Number | Meaning |
|---|---|
| Automatic share | Rows ready without review / all rows |
| Automatic precision | Right automatic rows / automatic rows. Proposed target 95% |
| Suggestion precision | Right suggestions / suggestions |
| Review effort | Rows needing a decision, and decisions per month |

Never report one without the others, and always with the number of rows.

## 14. Tests

| ID | Phase | Scenario and result |
|---|---|---|
| CE-01 | P0 | Cleanup keeps the original and meaningful digits; same input, same result |
| CE-02 | P0 | An identifying text finds its payee; two equally good payees go to review |
| CE-03 | P0 | CAD 8.75 at a gas station matches the rule; CAD 15.00 and USD 8.75 do not |
| CE-04 | P0 | Transfers and refunds do not match expense rules; the order of §4.1 is followed and shown |
| CE-05 | P0 | A rule for one account beats a general one; then priority decides |
| CE-06 | P0 | Equal rank with different results goes to review; with the same result it does not |
| CE-07 | P0 | Missing values are unknown; broken rules are refused |
| CE-10 | P0 | Only automatic rules and "always" choices make a row ready |
| CE-11 | P0 | Trying a rule changes nothing |
| CE-12 | P0 | Changing a setting never changes a confirmed or left-out row |
| CE-14 | P0 | Undo restores the row and, if the change saved an "always" choice, offers to remove it |
| CE-16 | P0 | A complete month works offline without any optional part |
| CE-17 | P1 | Too few past choices give no suggestion |
| CE-18 | P1 | Similar names are suggested, never merged |
| CE-19 | P1 | Proposed rules and texts change nothing until approved |
| CE-20 | P2 | Broken answers, unknown categories and timeouts of a model lead to review |
| CE-22 | P2 | Time-based and unseen-payee splits do not leak answers |
| CE-23 | P0 | "Always" saves payee, text and choice together; the next file is ready; a rule still wins; switching it off works; money out does not apply to money in |
| CE-24 | P0 | Prefixes recognize shortened names and changing references; exact before prefix, long before short |
| CE-25 | P0 | A mapped bank category is suggested only when nothing stronger applies and is never automatic |
| CE-26 | P0 | Learning proposes a choice for consistent payees, none for mixed ones and none for people; nothing is saved before approval |
| CE-27 | P0 | Replay of history in date order, using earlier rows only; private data stays on the owner's computer, totals may be published |
| CE-28 | P0 | A payee that is asked about each time: the default is filled in but the row stays in review; one step accepts it; another choice changes only this row; without a default nothing is filled in |
| CE-29 | P0 | A `contains` text matches whole words and decides only after exact texts, prefixes and cash; two of the same length send the row to review |

CE-08, CE-09, CE-13, CE-15 and CE-21 were withdrawn with stored decisions, background jobs and shared use, or moved to the Taxonomy Design.

## 15. Open points

- Starting values in §5.2 and §11 are guesses until measured.
- [Open Decisions](Open_Decisions.md) lists the rest.
