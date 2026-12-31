# Transaction Classification — Categories and Standards

**Draft v0.8 | 2026-12-16 | Category list accepted as a starting point (OD-29)**

## 1. Purpose

This document explains the category list and how official classification systems are used. Standards are a help for thinking and for exchange with other programs. The user's own categories always decide. No certification or conformity with a standard is claimed.

## 2. Standards and what they are for

| System | Published by | Answers | Use here |
|---|---|---|---|
| Own categories | This project, changed by each user | What was it for, in my budget? | P0 |
| COICOP 2018 | United Nations Statistics Division | What do households spend money on? | Orientation for the list in §6; optional reference in P1 |
| MCC | ISO 18245 and card networks | What business does the store run? | P1, only if a bank sends it |
| Bank transaction codes | ISO 20022 | What kind of movement was it? | Inspired the types in §5; codes in P1 |
| Plaid categories | A company | Another program's categories | P1, if the terms allow it |
| NAICS, ISIC | Statistical agencies | What industry is a company in? | P2 |

### 2.1 Limits

P0 works without any code list, and none is shipped. Neither checked bank sends codes. A code is never required for a transaction, payee, category or rule.

## 3. Different questions, different answers

| Question | Example | Where it lives |
|---|---|---|
| Who? | Mobil | Payee |
| What sort of store? | gas station | Merchant type of the payee |
| What kind of movement? | expense | Type of the transaction |
| What for? | Automobile:Gas | Category |
| What business code did the bank send? | MCC 5541 | Evidence, only during the session (P1) |

Mixing these up causes most mistakes: a gas station also sells snacks, and a card payment is not a purchase. A payee can also be a person, an employer or a bank.

### 3.1 Merchant types

A fixed list (owner, 2026-12-31), because with free text "gas" and "gas station" would be two types. The merchant type is optional for a payee, and only rules use it. A person, an own account and cash have none. The page sorts the types by name. The key is saved and never changes its meaning; the name is only shown and can change. New types can be added.

| Key | Name on the page |
|---|---|
| `groceries` | Groceries |
| `convenience_store` | Convenience store |
| `restaurant` | Restaurant (sit-down) |
| `fast_food` | Fast food |
| `cafe` | Café |
| `liquor_store` | Liquor store |
| `cannabis_store` | Cannabis store |
| `gas_station` | Gas station |
| `car_service` | Car repair, parts and washing |
| `parking_and_tolls` | Parking and tolls |
| `public_transport` | Public transport and taxi |
| `drugstore` | Drugstore |
| `health_care` | Health care |
| `beauty_supplies` | Beauty supplies |
| `personal_care` | Hair and personal care |
| `clothing` | Clothing and shoes |
| `hardware_store` | Hardware and garden |
| `furniture` | Furniture and household |
| `electronics` | Electronics |
| `books_and_hobbies` | Books, toys and hobbies |
| `sports` | Sports and fitness |
| `pet_store` | Pet supplies |
| `department_store` | Department store |
| `online_store` | Online store |
| `travel` | Hotels and travel |
| `entertainment` | Entertainment |
| `subscriptions` | Software, streaming and other subscriptions |
| `utilities` | Utilities, phone and internet |
| `insurance_and_finance` | Insurance and finance |

## 4. Merchant codes (P1)

A code says what the store does, not what was bought. Code 5541 is a service station and 5542 an automated fuel dispenser; the second is better evidence for fuel, and still no proof.

| Example purchase | Code | Suggestion |
|---|---|---|
| CAD 8.75 | 5541 | The user's rule for small purchases may suggest Food:Snacks |
| CAD 8.75 | 5542 | Automobile:Gas; show that it disagrees with the rule |
| CAD 75.00 | none | Automobile:Gas from the payee, not from a code |
| USD 8.75 | none | The CAD rule does not apply |

Codes are text with leading zeros. A code that a bank reported and one that was assumed for a store are never treated as the same thing. Unknown codes are shown, not rejected.

## 5. Types of movement

The types are `expense`, `income`, `transfer_candidate`, `refund`, `fee` and `unknown`. They are inspired by the ISO 20022 bank transaction codes but are much simpler.

| Movement | Type | In the budget |
|---|---|---|
| Card purchase | expense | Spending |
| Paying a card bill | transfer_candidate | Not spending |
| Cash withdrawal, cash deposit, ATM rebate | transfer_candidate | Transfer:Cash, neither income nor spending (Import Profiles §6) |
| Salary | income | Income |
| Bank charge | fee | Banking:Fees |
| Refund | refund | Category of the original purchase (§6.2) |
| Payment from or to a person | transfer_candidate until the user says what it was for | Ask each time (§6.3) |
| Loan payment | expense or unknown | Interest and repayment cannot be separated from the bank text |

## 6. COICOP and the default budget taxonomy

Use COICOP 2018 as a reference for consumption purpose, not as the application's mandatory category hierarchy. A user may rename, move, add or archive categories without changing external standards. COICOP sorts household spending into 13 divisions; non-consumption cash flows, such as transfers, income and loan payments, require separate treatment.

### 6.1 How the starter categories were chosen

Bank categories are often too general, and a list that grows by hand collects overlapping names, such as Gas next to Automobile:Gas. The starter list follows six rules:

1. **Two levels.** A parent answers "which part of life", a child answers "what exactly". Reports can use either level.
2. **One place for each purchase.** If two categories could both be right, merge them or write down the difference.
3. **Purpose, not store.** The same store can sell food, medicine and clothing.
4. **Only categories someone would act on.** Split when it helps a budget decision, not because a standard has a code for it.
5. **Transfers are not spending.** Own accounts, cash, card payments and money between friends are kept apart from income and expenses.
6. **No "Miscellaneous".** Shopping:General is the one deliberate exception, for stores that sell everything. The unsure rest stays in review.

Proposed original starter categories (not a reproduction of a third-party taxonomy). Every `parent.child` key has a parent, such as Food, which is installed first. The COICOP column is a project reading for orientation, not an official mapping.

| Kind | Stable key | Display path | Nearest COICOP 2018 division |
|---|---|---|---|
| expense | food.groceries | Food:Groceries | 01 Food and non-alcoholic beverages |
| expense | food.snacks | Food:Snacks | 01, or 11 if served |
| expense | food.restaurants | Food:Restaurants | 11 Restaurants and accommodation |
| expense | food.fast_food | Food:Fast Food | 11 |
| expense | bills.rent | Bills:Rent | 04 Housing and utilities |
| expense | bills.utilities | Bills:Utilities | 04 |
| expense | bills.internet | Bills:Internet | 08 Information and communication |
| expense | bills.mobile | Bills:Mobile | 08 |
| expense | bills.insurance | Bills:Insurance | 12 Insurance and financial services |
| expense | home.improvement | Home:Improvement | 04 or 05, by item |
| expense | home.furnishings | Home:Furnishings | 05 Household goods |
| expense | home.supplies | Home:Supplies | 05 |
| expense | automobile.gas | Automobile:Gas | 07 Transport |
| expense | automobile.tolls | Automobile:Tolls | 07 |
| expense | automobile.maintenance | Automobile:Maintenance | 07 |
| expense | automobile.loan | Automobile:Loan | Not applicable |
| expense | health.medical | Health:Medical | 06 Health |
| expense | health.pharmacy | Health:Pharmacy | 06 |
| expense | health.fitness | Health:Fitness | 09 Recreation, sport and culture |
| expense | personal.clothing | Personal:Clothing | 03 Clothing and footwear |
| expense | personal.beauty | Personal:Beauty | 13 Personal care and other |
| expense | pets | Pets | 09 |
| expense | entertainment.subscriptions | Entertainment:Subscriptions | 08 or 09, by service |
| expense | entertainment.activities | Entertainment:Activities | 09 |
| expense | hobbies | Hobbies | 09 |
| expense | education | Education | 10 Education |
| expense | travel.lodging | Travel:Lodging | 11 |
| expense | travel.activities | Travel:Activities | 09 |
| expense | gifts.gifts | Gifts:Gifts | By item |
| expense | gifts.donations | Gifts:Donations | Not applicable |
| expense | shopping.general | Shopping:General | Mixed |
| expense | taxes | Taxes | Not applicable |
| expense | banking.fees | Banking:Fees | 12 |
| expense | banking.loan_payments | Banking:Loan Payments | Not applicable |
| income | income.salary | Income:Salary | Not applicable |
| income | income.benefits | Income:Benefits | Not applicable |
| income | income.interest | Income:Interest | Not applicable |
| income | income.other | Income:Other | Not applicable |
| transfer | transfer.own_accounts | Transfer:Own Accounts | Not applicable |
| transfer | transfer.cash | Transfer:Cash | Not applicable |
| transfer | transfer.credit_card | Transfer:Credit Card Payment | Not applicable |
| transfer | transfer.friends | Transfer:Friends | Not applicable |
| neutral | unallocated.cash | Unallocated:Cash (cash spent, purpose unknown) | Unknown |

Existing category kinds (`expense`, `income`, `transfer`, `neutral`) remain unchanged. Unknown/unclassified is a review state, not a category. Category labels are editable, keys and IDs are stable; colon paths are derived. Do not auto-create categories from a standard, model or incoming file without user approval.

### 6.2 Refunds

A refund goes back to the category of the original purchase, not to income. Returning a 60.00 shirt lowers Personal:Clothing by 60.00, so the budget shows what was really spent. If the original purchase is not in the open files, the program suggests what the user chose for purchases from this payee, or a possible category of the payee (Engine Design §8.2). The row stays in review until the user agrees. Nothing is remembered about earlier purchases, because transactions are not stored.

### 6.3 Money between friends

The bank text for a person-to-person payment names the person but not the reason, and the same friend can repay a purchase one week and lend money the next. The application therefore asks each time and offers these choices (Engine Design §8.1):

| What happened | Category | Effect on the budget |
|---|---|---|
| A friend repays something you bought for them | The category of that purchase, like a refund | Spending falls to your own share |
| A friend sends money to help you, or you repay them | Transfer:Friends | None; it is neither income nor spending |
| You send money to help a friend, or they repay you | Transfer:Friends | None |
| You pay a friend for your share of something | The category of what it was for | Counts as spending |
| It was a gift and nobody expects it back | Gifts:Gifts when sent, Income:Other when received | Counts |

The payee is the person. Adding up Transfer:Friends for one person shows who is ahead: money sent minus money received. A view of that balance per person is P1. If a loan becomes a gift, change its category.

In P1, references can link `automobile.gas` with the relevant COICOP motor fuel class and `food.snacks` with one or more appropriate food classes. A mixed basket or broad budget category may map to multiple consumption purposes and cannot be automatically allocated by amount. Transfers, salary and loan principal may be explicitly `not_applicable` to COICOP. Do not claim COICOP-compatible totals without a verified mapping and adequate transaction evidence.

### 6.4 Rules for the user's categories

- Two levels. A category below another one has the same kind.
- The kind never changes. A category with the wrong kind that nothing uses can be deleted and added again.
- Main categories can be chosen too, for example `Food`, because existing budgets often use them.
- A name exists once in the same place, ignoring case. Main categories share one place, whatever their kind. Names have no colon and no square brackets ([Export Design](Transaction_Classification_Export_Design.md) §7.1).
- A category that is used, or has others below it, can be archived but not deleted. Archiving a main category also archives those below it. Restoring it does not restore them, because some may have been archived before.
- Merging works within one kind, and only for a category without others below it. The other category must be in use; it can also be the main category above. Merging cannot be undone. Confirmed rows of the open session get the category that stays.
- A category can also be added while a row is corrected or a payee is changed (owner, 2026-12-26). It is saved right away, also if the row or the payee is not, and "Undo" does not remove it. Its kind starts with "Income" only if money came in for all rows and none of them is a refund.
- A description of up to 200 characters tells similar categories apart, for example which loans belong to `Automobile:Loan`. It is not exported.
- After another name or place, the page reminds the user to change the budget program too. Otherwise the next import adds the category there a second time.
- The list is in `packs/starter-categories/personal.json`. A stable key stays with its category, also with another name.

## 7. Links to other category lists

- The link from a category to MMEX is its name, spelled exactly as there.
- Links to other lists (P1) have a direction and a kind: same, broader, narrower, related or conditional. A link from A to B says nothing about B to A.
- One category may link to several divisions. A link never splits an amount.
- "No match" and "does not apply" are different answers and are kept apart.

## 8. Using outside lists (P1)

A code list or another reference is added only when its license allows it. Each one comes as a file with publisher, version, source, license and checksum. A new version never changes a user's categories. Shared lists contain public facts about stores, never anyone's transactions or payees.

New categories are suggested only with a reason and examples from the open session, and are created only by the user.

## 9. Tests

| ID | Phase | Check |
|---|---|---|
| TAX-01 | P0 | Files without codes work completely, without network or code lists |
| TAX-02 | P1 | Codes keep leading zeros; a missing list gives "not checked", not "valid" |
| TAX-03 | P1 | A broken code gives a warning; the transaction is unchanged |
| TAX-04 | P1 | A bank transaction code for a credit transfer does not become income or spending by itself |
| TAX-05 | P0 | Limits in CAD do not apply to USD; exactly at the limit is tested |
| TAX-07 | P0 | Renaming or merging a category keeps all rules and choices |
| TAX-08 | P0 | The starter list installs with two levels and correct kinds |
| TAX-09 | P1 | Reported and assumed codes are told apart |
| TAX-10 | P1 | A link to several targets stays open until the user chooses |
| TAX-12 | P1 | A list without a suitable license cannot be added to a release |
| TAX-13 | P2 | Compare results with and without codes on the same data |

TAX-06 and TAX-11 were withdrawn with stored decisions.

## 10. References

- ISO 18245:2023, official description: <https://www.iso.org/standard/79450.html>
- ISO 20022 external code sets and BTC combinations: <https://www.iso20022.org/catalogue/additional-content-messages/external-code-sets>
- UN Statistics Division, COICOP 2018: <https://unstats.un.org/unsd/econstats/classifications/coicop>
- Plaid PFC migration/version documentation: <https://plaid.com/docs/transactions/pfc-migration/>
- US Census NAICS reference: <https://www.census.gov/naics/>
- Statistics Canada NAICS 2022 reference: <https://www.statcan.gc.ca/en/subjects/standard/naics/2022/v1/introduction>
- UN classifications registry (ISIC and other classifications): <https://unstats.un.org/unsd/econstats/classifications/classifications>

The ISO, ISO 20022, UN COICOP and Plaid reference descriptions were checked for this draft. Full normative texts, code datasets and redistribution terms were not reviewed; the remaining links are pointers for future validation. Project-specific design decisions are proposals, not requirements imposed by those authorities.
