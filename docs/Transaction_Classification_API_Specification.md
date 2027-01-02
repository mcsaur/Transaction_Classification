# Transaction Classification — API Specification

**Draft v0.9.4 | 2026-12-17 | REST style approved by the owner (ADR-007); paths are a working proposal until M1**

## 1. What it is for

The web page talks to the program through this API. It is internal: it serves the page that ships with the same version, only on the same computer. The contract still matters, because the page's types are generated from it and the tests check it.

There are two groups: the **session** (open files, in memory) and the **settings** (saved).

## 2. Conventions

| Topic | Rule |
|---|---|
| Base path | `/api/v1` |
| Format | JSON, UTF-8, `snake_case`. Files are sent and returned as plain bytes |
| Contract | OpenAPI 3.1 generated from the code, a checked copy in the repository, TypeScript types generated from it |
| Amounts | Decimal text with `currency_code` beside it, for example `"-41.23"`. Never a JSON number |
| Dates | `YYYY-MM-DD` |
| Unknown fields | Refused in requests |
| Errors | RFC 9457 problem details with a stable `code`. In the contract, every address has `4XX` for a refused request and `default` for any other error |
| Caching | `Cache-Control: no-store` on every answer |
| Access | Session cookie from the start key, the right Host and Origin, and the header `X-TC-Request: 1` on every change ([Security](Transaction_Classification_Security_and_Privacy_Design.md) §4) |

**Changes.** The session has a `revision`; every settings record has one too. All preferences together have one. An answer about one record has its revision in `revision` and in the header `ETag`, for example `"3"`. Send it back in `If-Match`, with the quotation marks. An old revision gets `412`, a missing one `428`, and nothing changes.

**Lists.** `limit` (default 50, at most 200) and `cursor`. Settings lists are short and are returned whole.

```json
{
  "type": "about:blank",
  "title": "Unprocessable Content",
  "status": 422,
  "code": "AMOUNT_PRECISION",
  "detail": "Row 12 has an amount with three decimals. CAD allows two.",
  "errors": [{"row": 12, "column": "Funds Out", "code": "too_many_decimals"}]
}
```

The page decides by the status and the `code`, never by the text of an answer. An error names the field and the problem, but never repeats the value that was sent. For wrong input, each entry of `errors` has a `field` such as `body.theme` and a `code`; an unknown field is reported without its name.

Addresses outside `/api/v1/` are opened by a person, so their errors are a plain text.

| Status | Used for |
|---|---|
| 400 | Unreadable request |
| 401 | No valid session cookie: open the page from the program again |
| 403 | Wrong Host, Origin or missing change header |
| 404 | Unknown address, or unknown record, file or row, also one that is closed already |
| 405 | The address exists, but not with this method |
| 409 | Not possible now, for example an export with undecided rows, or a name that another account has |
| 412, 428 | Old or missing revision |
| 413 | File or session too large |
| 422 | Understood but not valid |
| 500 | A mistake in the program. Its window shows the kind of error and the place in the code, nothing else |

Codes so far. An existing code never changes its meaning.

| Code | Status |
|---|---|
| `UNREADABLE_REQUEST` | 400 |
| `START_AGAIN` | 401 |
| `NOT_FROM_THE_PAGE` | 403 |
| `NOT_FOUND` | 404 |
| `METHOD_NOT_ALLOWED` | 405 |
| `NAME_TAKEN` | 409 |
| `REFERENCE_KEY_TAKEN` | 409 |
| `ACCOUNT_CANNOT_BE_USED` | 409 |
| `PAYEE_NAME_TAKEN`, `TEXT_TAKEN`, `TEXT_TAKEN_BY_SWITCHED_OFF`, `PAYEE_USED_BY_RULE`, `RULE_NAME_TAKEN` | 409 |
| `WRONG_RULE` | 422 |
| `CATEGORY_NAME_TAKEN`, `CATEGORY_NAME_TAKEN_BY_ARCHIVED`, `WRONG_PARENT`, `ARCHIVED_PARENT`, `CATEGORY_IN_USE`, `CATEGORIES_EXIST` | 409 |
| `UNKNOWN_CATEGORY`, `ARCHIVED_CATEGORY`, `CANNOT_MERGE` | 409 |
| `WRONG_BANK_CATEGORY` | 422 |
| `ROW_NOT_COMPLETE`, `ROW_CANNOT_BE_DECIDED`, `TRANSFER_NOT_SETTLED`, `NOT_A_TRANSFER`, `CATEGORY_DOES_NOT_SUIT`, `NOTHING_TO_UNDO`, `CONFIRMED_ROWS_USE_IT`, `CHOICE_EXISTS`, `ROWS_NOT_ALIKE`, `PAYEE_KIND_MISSING`, `PAYEE_NOT_RECOGNIZED` | 409 |
| `EXPORT_STOPPED` | 409 |
| `FILES_ARE_OPEN`, `HISTORY_ALREADY_OPEN`, `HISTORY_WITHOUT_LAYOUT` | 409 |
| `TARGET_NAME_TAKEN`, `TARGET_NAME_TAKEN_BY_SWITCHED_OFF`, `TARGET_KEY_TAKEN`, `BUILT_IN_TARGET` | 409 |
| `LAYOUT_NAME_TAKEN`, `LAYOUT_KEY_TAKEN`, `BUILT_IN_LAYOUT`, `LAYOUT_ALREADY_CHOSEN`, `LAYOUT_DOES_NOT_FIT` | 409 |
| `OLD_REVISION` | 412 |
| `FILE_TOO_LARGE`, `TOO_MANY_ROWS` | 413 |
| `NOT_UTF8`, `WRONG_ENCODING`, `NOT_A_TEXT_FILE`, `EMPTY_FILE`, `BROKEN_HEADER` | 422 |
| `TEXT_TOO_SHORT` | 422 |

Since M2-03, opening a file answers only `FILE_TOO_LARGE`, `TOO_MANY_ROWS`, `NOT_A_TEXT_FILE` and `EMPTY_FILE`. The other codes of a file keep their meaning and appear as `problem` in a preview.
| `INVALID_INPUT` | 422 |
| `MISSING_REVISION` | 428 |
| `UNEXPECTED_ERROR` | 500 |

## 3. Session

| Method and path | Purpose |
|---|---|
| `GET /session` | Revision, open files with counts and totals, totals per account with each transaction once, `rows`, and `history_name`, the file name of an open export of a budget program (§3.3) or `null`. `rows` says how far the user is, for all accounts and days: `undecided` are exactly the rows that would stop an export (§3.2: they need review, are marked as unknown, or wait for the other side of a transfer), and `decided` those that would be written. `in_several_files` counts the rows that two or more files of an account contain. `not_saved` has for each account (`account_id`, `rows`) how many of the decided rows were never in a saved file, for any budget program, and `changed_after_saving` how many are in one, but not as they are now. `left_out_after_saving` and `unknown_after_saving` count rows that a saved file still has, although they were left out or marked as unknown since. All four are kept only in memory, and saving a file does not change the revision. Each row counts once, also if two files contain it, and a transfer is two rows. Rows that are left out or from before the changeover date are in neither. Counts per state are in the answer of `/session/rows` |
| `DELETE /session` | Finish: discard everything |
| `POST /session/files` | Open a file. Body: the bytes as `text/csv`. Header `X-File-Name`, percent-encoded, because file names can contain accents. The file has no amounts yet, because its currency comes from the account. A file that no layout fits, or several do, opens without a layout: `profile_key` is `null`, and `layout_choices` lists the layouts that fit. Only files that are too large, too long, empty or not text are refused |
| `GET /session/files/{file_id}` | The first ten transactions, each with the original and the cleaned text, its type and why (`type_reason`: the step, the direction and the pattern of the layout, with its `ask_each_time` and `suggested_kind`, never more of the row), its payee and why (`payee`, see below), the lines skipped, and the invalid rows with line, reason and column |
| `PATCH /session/files/{file_id}` | Set the account, the layout (`profile_key`), or both; rows are read again. A layout only for a file without one, and it must fit (`LAYOUT_ALREADY_CHOSEN`, `LAYOUT_DOES_NOT_FIT`). All or nothing |
| `POST /session/files/{file_id}/preview` | Try a draft layout on a file without one. Answers with the columns, the first 20 rows as they are, suggested roles, the date formats that fit every date, whether the first line looks like a transaction, the different values of the status and category columns (at most 50, each at most 40 characters), the problems of the draft, and with an account the first 20 transactions, invalid rows and totals, the number of transactions per type, and for each pattern how many transactions fit it and how many it decides. The draft can contain `type_patterns` and `type_fallback` as in a layout. Changes nothing, so it needs no `If-Match` |
| `DELETE /session/files/{file_id}` | Close one file and drop its rows |
| `GET /session/names-without-payee` | The cleaned names that no payee has, the first 200. Each with its number of rows, the banks of its accounts (`null` for an account without a bank name), the name that the bank itself gives most often, without the city and never for people (`suggested_payee`), and how many of its rows could be transfers (`possible_transfers`, the type `transfer_candidate`). `ask_each_time` says if the bank's layout suggests to ask about the payee each time, and `suggested_kind` which kind it suggests for a new payee, or `null`. Also how many open rows have a payee or not, by reason |
| `POST /session/try-text` | What an identifying text would do to the open rows: how many fit, how many it would decide, how many stay cash (`stays_cash`) or go to review because a text of another payee fits equally well (`goes_to_review`), their names (the first 50, each with the other payees that have it now, `payees`), and how many rows it would take from which payee. `row_ids` are the rows that the user corrects: only the others are counted, and `chosen_not_recognized` says how many of these rows would not get the payee. For a whole name, `shared_start` is a start that other names without a payee have too, with their number (Engine Design §5.1), otherwise `null`. The body is a text as in §4.2, for a new payee or with `payee_id`; `alias_id` is the text that it would replace. Saves and changes nothing |
| `POST /session/rows` | The open rows by date, each once, with original and cleaned text, type, payee and category, each with its reason and candidates. `suggested_payee` is the bank's own name without the city, for a new payee; `null` if there is none or if the layout suggests a person. `suggestions` are up to five saved payees and known brands that an unknown store can be (see below), and `has_brands` is `false` if the list of brands is damaged. The filter is in the body, because it can contain a name (see below). Changes nothing |
| `POST /session/try-payee` | What rows would show if they had this payee: `row_ids` (at most 200) and `payee_id`, or `null` for a payee that is not saved. For each row that is still open: `category`, `as_refund`, `choice`, `rule` and `type_with_category`, with the same meaning as in `/session/rows`. An unknown payee gives 404. Changes nothing |
| `POST /session/decisions` | Decide one or more rows (§3.1) |
| `POST /session/undo` | Take back the latest decision of this session |
| `POST /session/undo-choice` | Then also take back the "always" choice that was saved with it (§3.1) |
| `POST /session/transfers` | Say what the other side of one or more rows is (§3.1.1) |
| `POST /session/export-preview` | Counts, totals per account, warnings and what stops the export (§3.2). Changes and writes nothing |
| `POST /session/export` | The finished file as a download |

Opening a file with more than 20 MiB, or a session with more than 50,000 rows, is refused with `413` (OD-20).

**State and revision.** Every change answers with the whole new state, as in `GET /session`, and its revision. Changing the account, closing a file and finishing need `If-Match`. The revision also grows with each saved change of an account, payee or category, because it can concern open rows. A new account cannot, so it does not count. Opening a file does not, because it overwrites nothing. The revision never starts again while the program runs.

**Overlapping files.** Rows of one account are compared by date, amount, text and counter, as in the transaction number (Export Design §3). `already_open` says how many transactions of a file an earlier open file contains already. `undecided` counts the rows of this file that would stop an export, so a row in two files counts for both. `also_open_for` names other accounts for which the same content is open, also under another file name; the page shows a warning (FIN-08). `own_decisions` says how many decisions are lost if the file is closed or gets another account.

**Account.** Only an account that is in use and has bank files can be chosen; otherwise `ACCOUNT_CANNOT_BE_USED`.

**Payee of a row.** It is looked up each time from the payees in use, so a changed payee counts at once. `reason` is one of these, and `candidates` lists the payees that fit:

| `reason` | Meaning |
|---|---|
| `text` | A text of the user decided. `text` contains it |
| `cash` | No exact text and no prefix fits, the layout says cash, and there is one payee of that kind |
| `no_match` | No text fits |
| `several_texts` | Several payees have the same text, or different `contains` texts of the same length. Then `text` is `null` |
| `no_cash_payee`, `several_cash_payees` | Cash, but there is no payee of that kind, or more than one |

**Rows of the review.** Everything in the filter is optional: `row_ids` (exactly these rows, at most 200, as far as they are still open), `state`, `account_id`, `first_date` and `last_date` (both included), `type`, `has_payee`, `has_category`, `payee_id`, `category_id` (the confirmed or suggested one), `is_before_changeover`, `bank_category`, `transfer` (the state in §3.1.1), and `text`, which is searched in the texts of the bank and the name of the payee. `offset` and `limit` (100, at most 200) choose a part. With `pairs_as_one`, both sides of a paired transfer are one entry: the side that the money leaves, or the only one that the filter finds. `from_row_id` instead of `offset` starts with this row, or with the next one that the filter finds after it; `NOT_FOUND` if the row is not open any more. The answer says in `offset` how many of the rows found come before the first one sent. `found` counts the rows of the filter, with `pairs_as_one` each pair once; `rows_found` counts both sides. `other_sides` has the other side of each pair that is sent, unless it is among `rows`, `states` all open rows. The `id` of a row is random and only for this session. `asks_each_time` says that the payee is asked about each time. `is_before_changeover` says that the row is older than the changeover date of its account and never exported, even if it was confirmed before the date was set; `confirmed_before_changeover` counts those confirmed rows.

| `state` | Meaning |
|---|---|
| `needs_review` | The user decides |
| `ready` | An "always" choice or an automatic rule filled in the row, and nothing is left to ask. The user can still correct it, leave it out or mark it as unknown |
| `before_changeover` | Older than the changeover date of the account; never exported |
| `confirmed`, `marked_unknown`, `left_out` | The user decided (§3.1) |

The category has one of these reasons:

| `reason` | Meaning |
|---|---|
| `rule` | A rule gives it. `rule` of the row says which one, and whether it only suggests |
| `several_rules` | Rules of the same rank give different categories. `candidates` lists them, and the user chooses |
| `rule_archived` | The category of the rule is archived. There is no suggestion |
| `payee_default` | The user chose it for this payee with "always" or as default. `choice` says more |
| `one_possible` | One possible category of the payee suits the type. It is suggested |
| `bank_category` | The payee gives no category, but the user mapped the category of the bank. It is suggested |
| `same_purchase` | Only for a refund: the user bought something from this payee for the same amount, on `day`. It is suggested |
| `purchase_choice` | Only for a refund: the user chose it for purchases from this payee, on `day`. It is suggested |
| `several_purchases` | Only for a refund: there are purchases for the same amount in several categories. `candidates` lists them, and the user chooses |
| `several_possible` | Several do. `candidates` lists them, and the user chooses |
| `no_payee`, `type_unknown` | The payee or the type is not known |
| `own_transfer` | The other side is in another own account. The category for that is suggested, if the user has it |
| `none_chosen` | The payee has no possible categories |
| `none_suitable` | They are archived or do not suit the type (Engine Design §4.1) |

`archived_match` is the category that the user mapped to the category of the bank, if it suits the type but is archived. It is never a suggestion, and the page uses it to say why there is none.

`as_refund` has the same form as `category`. It says what the row would get as a refund, if money came in, the type is unknown and exactly one category fits. Otherwise it is null. It is never used by itself: choosing its category makes the row a refund.

`earlier_purchases` has up to three purchases that the user can choose from, the newest first, each with `row_id`, `account_id`, `date`, `amount`, `currency_code` and `category` (Engine Design §8.2). It is empty if a purchase has the same amount, or if the row cannot be a refund. If there is none to choose from, `purchases_in_review` says how many earlier purchases from the payee still need a review; otherwise it is null. For a person who is asked about each time, both stay empty (Engine Design §8.2).

`rule` says which rules win for the row (Engine Design §7), or is null. `rules` has each with `id`, `name` and `category`, by name; several can have the same rank. They give only the category, never the type. `effect` says what they do:

| `effect` | Meaning |
|---|---|
| `ready` | The category is decided. The row is ready if nothing else is missing, such as the payee |
| `suggested` | At least one of the rules only suggests |
| `asks_each_time` | Filled in, because the payee is asked about each time |
| `disagree` | They give different categories |
| `other_purchase` | The row is a refund, and what it pays back has another category, or several have. `category` has the purchase. "Select all" leaves the row out |
| `archived` | The category is archived. No lower rule and no "always" choice takes its place |

`choice` is the "always" choice or default for the payee, the direction and the account of the row, or null. It is also null if a rule comes first. One for the account is stronger than one for all. It has `id`, `type`, `category`, `is_for_account`, `created_on` and its `effect` (Engine Design §8.1):

| `effect` | Meaning |
|---|---|
| `ready` | The row is ready |
| `other_type` | Filled in, but the layout says that the row is something else. `type` of the row is still that of the layout, so that the page can show both. "Select all" leaves the row out |
| `asks_each_time` | Filled in, because the payee is asked about each time |
| `other_purchase` | The row is a refund, and what it pays back has another category, or several have. The choice is only shown; `category` has the purchase. "Select all" leaves the row out |
| `archived` | The category is archived. The choice does nothing, and the row is treated as if it had none |

Filled in means that confirming the row without changes takes the type and the category of the choice. The filters `type` and `category_id` use them too.

**Counting names.** Each transaction counts once, also if several open files contain it. Lists have the most frequent name first, then by name, and `names_not_shown` says how many are missing. `files_not_counted` says how many open files have no account or no layout yet, so that their rows are not counted.

### 3.1 Decisions

```json
{
  "row_ids": ["5d0c…"],
  "action": "correct",
  "payee": {"name": "Example Pets"},
  "type": "expense",
  "category_id": "b7a1…"
}
```

| Action | Effect |
|---|---|
| `confirm` | Accept the shown payee, type and category |
| `correct` | Set at least one of them and confirm. The others stay as shown. `payee` is an existing `id` or a `name` that is only for these rows and never saved |
| `unknown` | Leave undecided on purpose; stops the export unless the user exports without undecided rows (§3.2) |
| `leave_out` | Do not export |
| `put_back` | Undo `leave_out`. The row goes back to review |

`POST /session/decisions` and `POST /session/undo` need `If-Match` with the revision of the session. All rows are decided as one step, or none. The answer has the new `revision`, the number of `rows` that changed and the `undo_steps` that are left. After undoing, `returned` counts the rows that went back to review because their payee or category was deleted; `returned_because` of the row says which. `refunds_back` counts the refunds that were ready and need a review now, because what they pay back has another category than the "always" choice.

| Code | When |
|---|---|
| `ROW_NOT_COMPLETE` | Payee, type or category is missing |
| `TRANSFER_NOT_SETTLED` | The row looks like a transfer, and the user has not said what its other side is (§3.1.1) |
| `CATEGORY_DOES_NOT_SUIT` | The category does not suit the type (Engine Design §4.1) |
| `ROW_CANNOT_BE_DECIDED` | The row is before the changeover date, or is left out and was not put back, or the other way round |
| `PAYEE_NAME_TAKEN` | A saved payee has the name. It is chosen by its `id` |
| `NOTHING_TO_UNDO` | No step is left, or no choice to take back |
| `CONFIRMED_ROWS_USE_IT` | When deleting a payee or category that a confirmed row has |

**In each row,** `decision` has what the user confirmed, next to what the program finds now. `can_be_confirmed` says whether only an agreement is missing. `type_with_category` gives the type that each kind of category leads to, or `null` if it is refused, so that the page can show it before. If the user chose the type of a confirmed row, it stays, and only categories that suit it are possible. `suitable_types` lists the types that the user can choose with each kind. `fitting_type` is the one type to offer if a category does not suit, or `null`; the page does not offer income for a refund.

**Suggestions for an unknown store.** In each row, `suggestions` has up to five entries, saved payees first (Engine Design §8.4). Each has a `name`, a `payee_id`, which is `null` for a brand that is not a payee yet, and `merchant_types`: for a brand the best first, for a saved payee only its own or none. To use one, the page sends a correction like any other. The list is empty for rows with a payee, people, payees that are asked about each time, cash, possible transfers, and rows that do not wait for a review.

**"Always for this payee".** With `remember`, a correction also saves the "always" choice for its payee, direction, type and category (Engine Design §8.1), or the default if the payee is asked about each time. Payee, text and choice are saved together or not at all, and if something is refused, nothing is decided either. The revision of the session is enough. `became_ready` says how many other rows are ready now. `remember` can be empty, `{}`, and be the only value.

| Field of `remember` | Rule |
|---|---|
| `kind` | The kind of a payee that is not saved yet; without it, `PAYEE_KIND_MISSING`, also if the bank's layout suggests one. Ignored for a saved payee |
| `ask_each_time` | For a payee that is not saved yet. If it is left out, it is `true` for a person, a payment service, and if the bank's layout suggests it for one of the rows. Ignored for a saved payee |
| `merchant_type` | For a payee that is not saved yet; can be left out. Ignored for a saved payee, and not saved for a person, an own account or cash |
| `text` | `match`, `text` and `institution`, as on the Payees page. Needed if the program would not recognize the payee of each row without it: `PAYEE_NOT_RECOGNIZED`, with `row_ids` in the error for the rows that would not be recognized |
| `only_this_account` | `true` for the account of the rows only. Otherwise for all |

Several rows need the same payee, direction, type and category, and the same account if it is only for one: `ROWS_NOT_ALIKE`. It also stands for a row in which no money moved. `layout_type` of the choice comes from the rows; an assumed type counts only if there is no other. If the layout gave the rows several types, the first one in the order of the list counts, whatever the order of `row_ids`, and later rows like the others stay in review.

**Taking a choice back.** `POST /session/undo` restores the rows at once. If the step saved a choice that still exists, the answer describes it in `choice`, with the one that it `replaced`; `is_new_payee` and `has_new_text` say what stays in any case. `POST /session/undo-choice` then removes it. The replaced one comes back exactly as it was, also switched off, with its day and `id`; after a merge with the category that stays, and not at all if its category was deleted. The offer ends with the next decision, the next undo, or a change of the open files.

`POST /session/try-text` shows before saving if the text would take rows from another payee. Only a text that another payee has already is refused, with `TEXT_TAKEN`, as on the Payees page.

#### 3.1.1 The other side of a transfer

The rules are in Export Design §4. In each row, `transfer` says what is known about its other side, or is `null`. `can_be_transfer` says whether the user can decide about it. The answer of `/session/rows` counts the rows for each state in `transfers`; a pair is two rows.

| `state` | Meaning |
|---|---|
| `paired` | `others` has exactly one row. In a row that is not confirmed yet, the program found it |
| `proposed` | `others` has the possible rows, the nearest day first, at most five; `has_more` says if there are others. `reason` is `several_ways`, `other_day`, `ask` (a person, a payee that is asked about each time, or a row that the user confirmed) or `changeover` (after the changeover date of one account, but before that of the other) |
| `waiting` | No open file has the other side. `may_be_exported` says that it was probably exported last time. `other_account_id` is the account that the user named |
| `written` | Confirmed with only this side. If the other side turns up, `others` has it, but nothing changes by itself |
| `ordinary` | The user said that the other account is not in this program |

Each of `others` has `row_id`, `account_id`, `date` and `original_text`. While `must_be_settled` is true, the row is never ready and cannot be confirmed as a transfer, only as something else, such as spending (`TRANSFER_NOT_SETTLED`).

**The answer can come with the correction.** `other_side` in `POST /session/decisions` has the `action` `write` with `other_account_id`, or `ordinary`, with the effects below. Both are one step, so undoing takes back both. It is only for `correct`, can be the only value, and counts for all rows of the decision. Each of them must have `must_be_settled` and stay a possible transfer, otherwise the answer is `ROW_CANNOT_BE_DECIDED`. With `write`, the row needs no payee, except with `remember`. A later correction of such a row keeps the other account, as long as the row stays a transfer.

**Both sides of a pair are decided together.** Confirming, leaving out, marking as unknown or putting back one of them does the same with the other, as one step, and `rows` counts both. A correction with a payee or another category for transfers is only for its own row, and confirms the pair. With a category for something else, the pair ends, the row needs a payee like every other one (`ROW_NOT_COMPLETE`), and the other side goes back to review. A confirmed pair can be without a payee and a category (`decision.payee` and `decision.category` are `null`). If the file with one side is closed, the other one goes back to review; `own_decisions` counts both.

`POST /session/transfers` needs `If-Match`. It has `row_ids` (at most 200), an `action`, and for two actions `other_account_id`. It is one step for undoing, and answers like a decision, without `became_ready`.

| `action` | Effect |
|---|---|
| `pair` | These two rows are one transfer. Both are confirmed |
| `separate` | These two rows are not one transfer. They are not paired again while they are open |
| `wait` | The other side is in this account; wait for its file. The account needs bank files |
| `write` | The other side is in this account; confirm the transfer with only this side |
| `ordinary` | The other account is not in this program. The row no longer waits and needs a payee and a category |
| `search` | Forget what was said, and search again |

`NOT_A_TRANSFER` is the answer if two rows cannot belong together (same account, other amount or currency, more than three days apart), if the account does not fit (the same one, another currency, switched off), or for `wait` and `write` if a possible other side in this account is open already. Otherwise the same transfer could be written from both sides. `ROW_CANNOT_BE_DECIDED` is the answer for a row that is no possible transfer, that is left out, or that is before the changeover date.

### 3.2 Export

```json
{
  "target_profile": "mmex-qif",
  "account_ids": ["…", "…"],
  "from_date": null,
  "to_date": null,
  "leave_out_undecided": false
}
```

This is the body of both addresses. Without `account_ids`, all accounts with open rows are meant. `target_profile` is the key of any profile that is switched on; the first ones are `mmex-qif`, `mmex-csv` and `general-csv`. Undecided rows are never written. With `leave_out_undecided`, the export goes on without them (Export Design §2.2, OD-40). `POST /session/export` needs `If-Match` with the revision of the preview, and in the body the `target_revision` of the preview, so the file is always what the user has checked. Dates are optional and never reach before the changeover date. A profile that allows one account per file accepts one account. The answer of `POST /session/export` is the file with `Content-Disposition: attachment` and the headers `X-TC-Transactions` and `X-TC-Transfers` with the counts to compare after the import. The program keeps no copy. The same session can be exported again; the numbers stay the same.

**The preview** (M5-02) needs no `If-Match`. Its answer has the `revision` that was checked, and the `target_revision` of an own profile, which is `null` for one that comes with the program. An unknown program or account is refused with `404`.

| Field | Meaning |
|---|---|
| `stopped_by` | Empty: the file can be written. Otherwise `undecided`, `same_number`, `file_not_ready`, `several_accounts` (the program takes one account from each file), `nothing_to_export`, `same_category`, `same_account` or `account_name` |
| `entries`, `linked_transfers` | How many entries would be written, and how many of them are linked transfers |
| `accounts` | For each account the totals of what is `written`, `undecided`, `left_out` and `before_changeover`, each with its `total`. A linked transfer counts in both accounts. `is_chosen` is false for an account that only gets such a transfer |
| `undecided` | For each `reason` (`needs_review`, `marked_unknown`, `transfer`) the rows. They are listed also with `leave_out_undecided` |
| `same_numbers` | Groups of different entries with the same number, each with date, amount and payee |
| `files_not_ready` | Open files without an account or a layout |
| `waiting_transfers` | All rows that wait for the other side of a transfer, whatever was chosen, with totals for each currency |
| `unread_rows` | For each file of the chosen accounts the rows that are `pending` or `invalid` |
| `not_chosen` | How many open rows belong to other accounts or days |
| `losses` | What the program does not keep: `categories`, `linked_transfers` (only if there are some) and `duplicate_check` |
| `without_category` | Rows that are written without a category, although the program reads categories |
| `entries_alike` | Only for a program that compares the content: entries with the same account, date, amount and payee |
| `changed_names` | Each name in the file that is written differently, once, with its `kind` (`account`, `payee` or `category`), `name` and `written`. Of the categories only those to rename: one that changes just because of the category above it is not listed, but counted in `below` of that one. Does not stop the export |
| `changed_notes` | How many entries have a note that is not exactly the text of the bank |
| `same_categories` | Groups of categories that would have the same name in the file, with the `names` here and the name as `written`. Capitals do not count. If the categories above them would become one, only those are named. Stops the export |
| `same_accounts` | Groups of accounts, as IDs, that the budget program would take for one by the `account_names` of its profile. Also those that are only the other side of a linked transfer. Always empty if the file names no accounts. Stops the export |
| `accounts_not_writable` | Accounts that get a linked transfer, although the file cannot name them, because of a square bracket in QIF. Stops the export |
| `accounts_not_in_budget` | Accounts in the file that are not in the open export of the budget program (`/session/history`): the `layout_name` of that export, and `accounts`, each with the name as `written` and the `similar` name there, if only case or spaces are different. `accounts` is empty if every account is there. The profile says whether capitals count (`account_names`). `null` if no such export with a layout is open, or if the file names no accounts. Does not stop the export |

Lists of rows have the number of `rows` and the first 200 `row_ids`, as many as `POST /session/rows` takes at once.

**The export** (M5-03) checks everything again and writes the file in one step. It changes nothing, also not the revision.

| Answer | When |
|---|---|
| `200` | The file, as `application/octet-stream`. Its name has the key of the profile, the reference key of the account if only one is chosen, and the days: `mmex-csv_example-main_2026-10-01_2026-10-31.csv`. Without a chosen day, it is the first or last day of an entry |
| `412` `OLD_REVISION` | Something has changed since the preview, also a name in the settings or the chosen target profile. A change of another profile does not matter. If the chosen one was switched off, the answer is `404`. The page loads the preview again and never exports by itself |
| `409` `EXPORT_STOPPED` | Something stops the export. `row_ids` names the rows that are the reason, at most 200, if it is about certain rows |

### 3.3 Learning from an existing budget

| Method and path | Purpose |
|---|---|
| `POST /session/history` | Open a CSV export of a budget program. Body and header as for `/session/files`. Only one export can be open (`HISTORY_ALREADY_OPEN`). One that no layout fits, or several, stays open without a layout. `201` with the same answer as `GET` |
| `PATCH /session/history` | Choose the layout with `layout_key`, with `If-Match`. Only for an export without one (`LAYOUT_ALREADY_CHOSEN`), and only one that fits and is switched on (`LAYOUT_DOES_NOT_FIT`). Answers like `GET` |
| `POST /session/history/preview` | Try a draft layout on an export without one, as for a bank file (§3). The draft has `columns` as in Import Profiles §7.1 and no patterns. `values` has the types of the entries and the whole category names, never payees. For a usable draft, `reading` has the number of `entries`, `transfers` and `splits`, the first 20 entries, the invalid rows, the accounts found or not, and `totals` for each account that is known here. Changes nothing, so it needs no `If-Match` |
| `GET /session/history` | Name and layout (`layout_key` and `layout_name`, `null` without one; `layout_choices` if several fit), the number of entries, transfers and split entries, first and last date, the invalid rows with line, reason and column, and each account name with its rows and its `account_id`, or `null` if no account here has this name, or several do with other capitals. `matches` has for each account the number of matched rows, and for bank rows and entries the number without a match, not clear, and from days that the other side does not cover (`…_outside`). `rows`, `entries` and `not_clear` list the first 100 of each. `files_not_counted` says how many bank files have no account or layout yet. `category_names` and `category_names_decided` count the different names and those with a choice, which closing the export forgets. All of it is worked out anew for each answer |
| `DELETE /session/history` | Close it, with `If-Match`. Answers with the session. The bank files stay open |
| `GET`, `PUT /session/history/category-map` | The category names of the export, the most frequent first, each with its rows, the `choice` so far and a `suggested` one. `cannot_add` says why a name cannot become a new category: `exists`, `archived`, `misplaced_colon`, `too_many_levels`, `forbidden_character` or `too_long`. `kind` is the probable kind of a new one, or the only possible one if `kind_is_fixed`, or `null` if the rows do not say it. `also_adds` names a missing category above it. `PUT` with `If-Match` replaces all choices: `use` with `category_id`, `add` with `kind`, `ignore` or `per_payee`. It also saves the new categories, all or nothing; afterwards their choice is `use`. Errors: `WRONG_CATEGORY_NAME`, `NAME_CANNOT_BE_ADDED` and those of new categories |
| `GET /session/history/proposals` | What could be learned, the payees with the most rows first (at most 1000). Each has its `budget_name`, by which an approval names it, the `name` and `payee_id` of the saved payee (`null` for a new one), `kind`, `ask_each_time`, `texts` with the names that they are for, and `choices` for each direction. A choice has `type` and `category_id`, or the `reason` why none is proposed; with `decide`, the user can choose a category. `suitable_kinds` are the kinds of categories that can be approved for it. `is_recognized` says whether saved texts find the payee already; if not, it needs one of the proposed texts. `categories` are possible categories to add, each with its `entries`. `is_ticked_at_first` says whether the page selects the payee before the user changes anything. `is_left_out` marks payees, texts, choices and categories that the user left out before. `renamed` lists the payees that got another name here. `names_not_used` lists names of the bank without a proposal and why. Also `cash_rows`, `cash_payee_missing` and `category_names_not_decided`. Saves nothing |
| `GET /session/history/replay` | How good the program would have been with the past rows, tested only with earlier days (CE-27). `months` has for each `month` (such as `2026-10`) the counts `ready_right`, `ready_wrong`, `suggested_right`, `suggested_wrong` and `left_to_user`. `not_compared` has for each `reason` the number of `rows` and how many of them would have been `ready`. `wrong_payees` has the payees that caused `ready_wrong`, most rows first and at most 100, with `budget_name`, `name`, `rows` and `place`: `always` (still proposed with an "always" choice), `proposed` (without one), `saved` or `nowhere`. `wrong_payees_not_shown` counts the others. Rows that a rule made ready are in `wrong_rules` instead, with `id`, `name` and `rows`; if several rules agreed, the row counts for each. Contains no dates, amounts or texts of the bank. Saves nothing |
| `POST /session/history/approval` | Save the approved proposals, all or nothing, with `If-Match`. For each payee: `name` as in the budget, for a new one `kind`, perhaps `new_name` and perhaps `ask_each_time`, the `texts` exactly as proposed, `choices` with `direction` and `category_id`, and the possible categories to add as `category_ids`. Answers with what was saved and how many open rows became ready or went back to review. `left_out` replaces what is remembered in memory as left out, for the payees in it. For all others, and for what is not proposed at the moment, it stays. `payees` can be empty if `left_out` is not. What was not proposed is refused (`WRONG_PROPOSAL`). New names that other payees have are refused together (`PAYEE_NAME_TAKEN`), and `errors` names each place, for example `body.payees.3.new_name` |

Without a layout, all counts of `GET /session/history` are zero, and the addresses for category names, proposals, replay and approval answer `HISTORY_WITHOUT_LAYOUT`.

Opening, choosing the layout and closing give the session a new revision, so an agreement to finish or quit from before does not count any more. Quitting is refused with `FILES_ARE_OPEN` also if only an export is open.

## 4. Settings

| Path | Methods | Notes |
|---|---|---|
| `/accounts`, `/accounts/{id}` | GET, POST, PATCH | Rules in §4.1. An account is switched off, never deleted |
| `/accounts/changeover-date` | POST | Saves one changeover date for several accounts, all or nothing (§4.1) |
| `/accounts/{id}/try-bank` | POST | Says what another bank name means for the texts of the old bank. Saves nothing (§4.1) |
| `/import-profiles`, `/import-profiles/{key}` | GET, POST, PATCH | Those that come with the program first; they have no revision and cannot be changed (`BUILT_IN_LAYOUT`). `POST` saves `definition`. `PATCH` saves a new `definition` as the next version, or `is_active`; the key never changes. `LAYOUT_NAME_TAKEN` and `LAYOUT_KEY_TAKEN` also count layouts that come with the program, and those of the other kind |
| `/history-layouts`, `/history-layouts/{key}` | GET, POST, PATCH | The same for exports of budget programs (Import Profiles §7.1) |
| `/target-profiles`, `/target-profiles/{key}` | GET, POST, PATCH | Those that come with the program first; they have no revision and cannot be changed (`BUILT_IN_TARGET`). `POST` saves `definition`. `PATCH` saves a new `definition` as the next version, or `is_active`; the key and the format never change. `definition` is empty in the answer if a saved one breaks a newer rule. An own profile with `tested_versions` is refused. A name that a switched-off profile has is refused with `TARGET_NAME_TAKEN_BY_SWITCHED_OFF`. `copied_from` and `steps_to_check` are optional (Export Design §2.3) |
| `/target-profiles/preview` | POST | Tries a draft, `definition`, which can be incomplete; its key and name can be left out. Answers with `text`, the whole file with invented entries, or with `problems` that say why the draft is not usable yet. Saves nothing |
| `/categories`, `/categories/{id}` | GET, POST, PATCH, DELETE | Rules in §4.3. `POST /categories/{id}/merge` gives everything that uses the category another one, and deletes it |
| `/starter-categories` | GET, POST | The list that comes with the program. `POST` saves it, only if there are no categories (`CATEGORIES_EXIST`) |
| `/payees`, `/payees/{id}` | GET, POST, PATCH, DELETE | Rules in §4.2. Each payee has its texts in `aliases`; `POST` can save them together with the payee, all or nothing |
| `/payees/{id}/aliases`, `/payees/{id}/aliases/{alias_id}` | POST, PATCH, DELETE | The answer is the whole payee. `If-Match` has the revision of the payee. `POST /session/try-text` shows before saving what a text would do (§3) |
| `/settings-copies` | GET, DELETE | The names of the copies from before upgrades. `DELETE` deletes all of them and names those that are still there, because another program is using them |
| `/payee-defaults`, `/payee-defaults/{id}` | GET, POST, PATCH, DELETE | The list of all "always" choices, and of the defaults for payees that are asked about each time. Rules in §4.5 |
| `/payee-defaults/{id}/bring-back` | POST | Saves a deleted choice again. Rules in §4.5 |
| `/rules`, `/rules/{id}` | GET, POST, PATCH, DELETE | Rules in §4.6. `POST /rules/try` shows the effect on the open rows and saves nothing; it follows with M6-02 |
| `/bank-category-mappings` | GET, PUT | The user's categories for those of the banks. Rules in §4.4 |
| `/preferences` | GET, PATCH | Theme and color mode (FR-045), and `preferred_target`, the key of the target profile that the page Export starts with, or `null` (Export Design §2.3). `PATCH` changes only what it contains; `null` takes the preferred one back. A key that is unknown, switched off or not usable is refused with `404`. One that is switched off later stays in the answer, and the page asks for a budget program again. Saved in the settings file, never in a cookie or browser storage: the port changes at every start, and the browser would treat each start as a new website |
| `/settings/export`, `/settings/import` | POST | Import has `preview: true` |

After a change that can affect open rows, the session gets a new revision. A target profile cannot affect a row, so only the export checks its revision (§3.2). See "State and revision" in §3.

### 4.1 Accounts

| Field | Rule |
|---|---|
| `reference_key` | Only when creating, then fixed. 3 to 60 small letters, digits and single hyphens, and never five or more digits in a row. Hyphens between the digits do not help, because card numbers are written that way. Unique |
| `currency_code` | Only when creating, then fixed. `CAD`, `USD`, `EUR` or `GBP`; all have two decimals |
| `name` | 1 to 80 characters on one line, without spaces at the ends. Unique |
| `institution` | Up to 80 characters on one line. Can be empty, for example for cash |
| `changeover_date` | Optional, from 2000 on, so that a mistyped year such as `0026` is noticed |
| `is_imported` | `false` if the account exists only in the budget program. Default `true` |
| `is_active` | `false` if the account is switched off. Only when changing |

The page suggests a reference key from the bank and the name, and checks the same rules before it sends anything.

**The same changeover date.** `POST /accounts/changeover-date` has the new `changeover_date`, which cannot be `null`, and `revisions`: the id of each account with the revision that the user saw, 1 to 200 of them. The answer is the changed accounts. If one revision is old (`412`) or one account is unknown (`404`), no account changes, because different dates are what the user wants to avoid.

**Another bank name.** Texts belong to a bank name, so those of the old bank no longer fit the account. `POST /accounts/{id}/try-bank` with `institution` says what would happen to them:

| Field | Meaning |
|---|---|
| `taken` | How many texts are at the new bank if they are taken along, also those that the same payee has there already |
| `is_copied` | `true` if they also stay at the old bank, because another account uses it, also one that is switched off |
| `left` | Texts that stay at the old bank, because another payee has them at the new one. Each with both payees |
| `unused` | How many texts the account loses because the new name is empty. They cannot be taken along |
| `categories_taken`, `categories_left`, `categories_unused` | The same for the mapped categories of the bank (§4.4). `categories_left` stay because the new bank has another category for them; each comes with `bank_category`, `category_id` and `new_category_id` |

All of it is empty if the old name was empty or only case and spaces change. `take_texts: true` in the `PATCH` takes the texts and the mapped categories along. The program looks at the texts again at that moment, saves everything or nothing (Database Design §3), and returns under `texts` what it did. A text in `left` is not an error; the rest is saved.

### 4.2 Payees

| Field | Rule |
|---|---|
| `name` | 1 to 80 characters on one line. Unique, ignoring case |
| `kind` | `merchant`, `person`, `payment_service`, `own_account`, `cash` or `other` |
| `merchant_type` | Optional: a key of Taxonomy Design §3.1, or `null`. A person, an own account and cash have none: one that is sent is not saved, and a change to such a kind removes it |
| `ask_each_time` | If it is left out for a new payee, it is `true` for a person and a payment service |
| `is_active` | `false` if the payee is switched off. Only when changing |
| `aliases[].match` | `exact`, `prefix` or `contains` |
| `aliases[].text` | 1 to 200 characters on one line; a prefix and a `contains` text at least two. A prefix with fewer than five and every `contains` text match whole words only (Engine Design §5.1). `TEXT_TOO_SHORT` if it is shorter. Saved in lower case and with single spaces |
| `aliases[].institution` | The name of the bank, 1 to 80 characters, or `null` for all banks. Always needed in a new text; an empty name or only spaces are refused, so that a text for one bank never becomes one for all banks by accident. Saved like the text |

`category_ids` has the possible categories, at most 100, in the order of `/categories`. In a change it replaces all of them. `UNKNOWN_CATEGORY` if one does not exist; `ARCHIVED_CATEGORY` if one that the payee does not have yet is archived.

The same text for the same bank exists once. `TEXT_TAKEN_BY_SWITCHED_OFF` says that the payee that has it is switched off.

### 4.3 Categories

| Field | Rule |
|---|---|
| `name` | 1 to 80 characters on one line, without a colon and square brackets. Unique in the same place, ignoring case |
| `description` | Up to 200 characters on one line. Can be empty |
| `kind` | `expense`, `income`, `transfer` or `neutral`. Only for a new main category, then fixed |
| `parent_id` | For a new category instead of `kind`. `null` in a change makes it a main category. `WRONG_PARENT` if it is unknown, of another kind, or there would be three levels |
| `is_active` | `false` if it is archived. Only when changing. Also archives those below it. `ARCHIVED_PARENT` if the main category is still archived |

`template_key` shows which category of the starter list it was, and never changes. `GET` returns all of them by kind and name, each main category followed by those below it. `DELETE` is refused with `CATEGORY_IN_USE` if something uses the category. `CATEGORY_NAME_TAKEN_BY_ARCHIVED` says that the category with the name is archived. The meaning of the rules is in Taxonomy Design §6.4.

**Merging.** `POST /categories/{id}/merge` with `into_id` needs the revision of the category that is deleted. The answer says how many `payees` had it as a possible category, and how many `bank_categories` and `payee_defaults` changed. Each payee that is concerned has a new revision, and so do the mapped categories of the banks. `CANNOT_MERGE` if there are categories below it, or if the other one is unknown, the same, or of another kind. `ARCHIVED_CATEGORY` if the other one is archived.

### 4.4 Categories of the banks

`GET /bank-category-mappings` returns `mappings`, each with `institution`, `bank_category` and `category_id`, and one `revision` for all of them. `PUT` replaces all of them, or saves nothing, and needs that revision. So a second tab cannot undo a change without noticing.

- Both texts are compared and saved without case and extra spaces. Each needs a value, and a category of a bank can be there only once: `WRONG_BANK_CATEGORY`.
- `UNKNOWN_CATEGORY` if the user has no such category. `ARCHIVED_CATEGORY` for a new or changed mapping; one that has an archived category already can keep it, but it is not suggested.
- `GET /session/bank-categories` returns what the banks sent in the open files, with the number of rows, the 200 most frequent. `not_shown` counts the others and `files_not_counted` the files without an account or a layout. An empty `institution` means that the account has no bank name, so nothing can be saved for it.

### 4.5 "Always" choices

`If-Match` always has the revision of the payee, and each choice comes with it as `payee_revision`. So a second tab cannot replace a choice without noticing.

| Field | Rule |
|---|---|
| `payee_id`, `direction` | `money_out` or `money_in`. Only when saving |
| `account_id` | One account that has bank files and is in use (`ACCOUNT_CANNOT_BE_USED`), or `null` for all. Always needed, only when saving |
| `type`, `category_id` | The category has to suit the type (Engine Design §4.1, `CATEGORY_DOES_NOT_SUIT`). `UNKNOWN_CATEGORY` if it does not exist; `ARCHIVED_CATEGORY` for a new one that is archived |
| `layout_type` | The type that the bank's layout gave the row (Engine Design §8.1). Only when saving |
| `is_active` | `false` if it is switched off. Only when changing |
| `created_on` | The day on which the user chose type and category. The program sets it |
| `suitable_types` | Only in answers: the types that can be chosen with a category of each kind, for money in this direction |

`POST` replaces the choice for the same payee, direction and account.

`PATCH`, `DELETE` and `POST …/bring-back` answer with `rows_back_to_review` and `became_ready`: how many open rows are not ready any more, and how many are now. `back_because` lists the effects (§3) that a choice has now on the rows that went back. `ready` among them means that the choice would make the row ready, but the user still has to say what the other side of the transfer is. Except for `DELETE`, the changed choice is in the answer too.

`POST …/bring-back` saves the deleted choice again exactly as it was, with the same `id`. The program remembers deleted choices only in memory, until it stops or their payee is deleted. If their category was merged since then, they get the new one. No `If-Match` is needed, because nothing is ever replaced: `CHOICE_EXISTS` if there is another one for the same payee, direction and account, `UNKNOWN_CATEGORY` if the category was deleted, `NOT_FOUND` if the payee was deleted or the choice is back already.

### 4.6 Rules

`GET` returns the rules in the order in which they win (Engine Design §7), those of the same rank by name.

| Field | Rule |
|---|---|
| `name` | Unique for a user, also in other capitals (`RULE_NAME_TAKEN`) |
| `account_id` | One account that has bank files and is in use (`ACCOUNT_CANNOT_BE_USED`), or `null` for all. Always needed for a new rule, so that nobody forgets it by accident |
| `conditions` | All must be true. `field` says which form a condition has, see below. A change replaces all of them |
| `category_id` | `UNKNOWN_CATEGORY` if it does not exist; `ARCHIVED_CATEGORY` for a new one that is archived |
| `priority`, `mode`, `is_active` | `normal`, `suggest` and `true` if they are left out |

| `field` | Other fields of the condition |
|---|---|
| `payee`, `merchant_type`, `account`, `transaction_type`, `currency` | `values` |
| `original_text`, `cleaned_text` | `op` (`exact`, `prefix` or `contains`) and `values`. The answer has them as they are compared |
| `amount`, `expense_amount` | `op` (`eq`, `lt`, `lte`, `gt`, `gte` or `between`), `currency`, `value`, and `upper` only for `between`. Amounts are decimal text |
| `date` | `op` (`eq`, `before`, `after` or `between`), `value`, and `upper` only for `between` |

A rule that cannot be used is refused with `WRONG_RULE` (422). `errors` says why, with a code such as `text_too_short`, and `field` names the condition by its place, for example `body.conditions.1`. If a condition names a payee or account that does not exist, `field` is only `body.conditions`.

`DELETE /payees/{id}` is refused with `PAYEE_USED_BY_RULE` if a rule has a condition about the payee, also if the rule is switched off. `rule_names` in the answer names the rules.

## 5. Outside the API path

| Path | Purpose |
|---|---|
| `GET /start?key=…` | Exchanges the one-time key for the cookie and redirects to the page |
| `POST /start` | A second start of the program asks for a new key: `{"start_key": "…"}`. Needs `Authorization: Bearer` with the secret from the file of the running program ([Security](Transaction_Classification_Security_and_Privacy_Design.md) §4) and the change header, but no cookie. Refused with `403` if there is an Origin, because only web pages send one |
| `GET /health` | `{"status": "ok"}`, nothing else |
| `POST /api/v1/quit` | Ends the session and stops the program. `204`; the answer is sent before the program stops. With open files it is refused with `FILES_ARE_OPEN`, until `If-Match` names the revision that the user agreed to discard |

## 6. Example

```mermaid
sequenceDiagram
    participant P as Page
    participant A as Program
    P->>A: POST /session/files (bytes)
    A-->>P: profile recognized, first rows
    P->>A: PATCH /session/files/{id} (account)
    A-->>P: 41 ready, 12 need review, 3 skipped
    P->>A: POST /session/decisions (always)
    A-->>P: saved, 4 more ready
    P->>A: POST /session/export-preview
    A-->>P: totals per account, nothing blocks
    P->>A: POST /session/export
    A-->>P: QIF file
    P->>A: DELETE /session
```

## 7. Tests

| ID | Check |
|---|---|
| API-01 | The committed contract matches the code; the generated types compile; the schemas use only words of JSON Schema, and every address says that it can refuse |
| API-02 | Every error has the documented shape and code, and no row content appears in a log |
| API-03 | Old and missing revisions are refused; nothing changes |
| API-04 | A decision for several rows is applied completely or not at all |
| API-05 | Amounts are text in every request and answer |
| API-06 | Requests without cookie, with another Host or Origin, or without the change header are refused |
| API-07 | Export is refused while something blocks it, and the reason names the rows |
| API-08 | A program started twice opens the running session again; nobody else can ask for a new start key |

A public interface for scripts is P2 (FR-028) and would most likely be a command line that uses the same services directly.
