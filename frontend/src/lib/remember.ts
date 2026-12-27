import type {
  Account,
  NameWithoutPayee,
  Payee,
  PayeeDefault,
  ReviewRow,
} from "@/lib/api";
import {
  categoryOf,
  KEEP,
  OTHER,
  payeeOf,
  type CorrectionValues,
} from "@/lib/correction";
import { SHORTEST_OPEN_START, simpleText } from "@/lib/payees";
import { withParent } from "@/lib/review";
import { count } from "@/lib/session";
import { TYPE_NAMES, type TransactionType } from "@/lib/transaction-types";

/** Whose choice it would be. Without a saved payee, a new one is saved with it. */
export interface ChoiceOwner {
  saved: Payee | null;
  name: string;
}

export function ownerOf(
  rows: ReviewRow[],
  { payee, name }: CorrectionValues,
  payees: Payee[],
): ChoiceOwner {
  if (payee === OTHER) return { saved: null, name: name.trim() };
  const shown = payee === KEEP && rows[0] ? payeeOf(rows[0]) : null;
  const id = shown ? shown.id : payee;
  const saved = payees.find((one) => one.id === id) ?? null;
  return { saved, name: saved?.name ?? shown?.name ?? "" };
}

/** Whether the choice would only fill in later rows, because the payee is asked about each time. */
export function isOnlyDefault(
  { saved }: ChoiceOwner,
  /** What the user chose for a new payee. */
  asksNew: boolean,
): boolean {
  return saved ? saved.ask_each_time : asksNew;
}

/** Whether the bank's layout suggests to ask about a new payee of these rows each time. */
export function layoutAsks(rows: ReviewRow[]): boolean {
  return rows.some((row) => row.type_reason.pattern?.ask_each_time);
}

/** Says why one choice cannot stand for all of these rows, or null if it can. */
export function whyNotTogether(
  rows: ReviewRow[],
  { payee, category }: CorrectionValues,
  types: TransactionType[],
): string | null {
  const directions = new Set(rows.map((row) => row.type_reason.direction));
  if (directions.has(null))
    return "No money moved, so there is nothing to remember.";
  if (directions.size > 1)
    return "Money went out for some of these rows and came in for others. A choice is only for one direction.";
  const payeesShown = rows.map((row) => {
    const shown = payeeOf(row);
    return shown?.id ?? shown?.name;
  });
  if (payee === KEEP && new Set(payeesShown).size > 1)
    return "These rows have different payees. A choice is only for one payee.";
  if (
    category === KEEP &&
    new Set(rows.map((row) => categoryOf(row)?.id)).size > 1
  )
    return "These rows have different categories. Choose one for all of them.";
  if (new Set(types).size > 1)
    return "These rows get different types. Choose one for all of them.";
  return null;
}

/** Whether the program finds this payee for the row without another text. */
export function isRecognized(
  { payee: found }: ReviewRow,
  { saved }: ChoiceOwner,
  kind: Payee["kind"],
): boolean {
  if (!saved) return kind === "cash" && found?.reason === "no_cash_payee";
  return (
    (found?.reason === "text" || found?.reason === "cash") &&
    found.candidates[0]?.id === saved.id
  );
}

/** The kind that the bank's layout suggests for a new payee. One of the rows is enough. */
export function layoutKind(rows: ReviewRow[]) {
  return (
    rows
      .map((row) => row.type_reason.pattern?.suggested_kind)
      .find((kind) => kind) ?? null
  );
}

/** The kind to start with. Rows about cash need a payee of that kind. */
export function firstKind(rows: ReviewRow[]): Payee["kind"] {
  return rows.every((row) => row.payee?.reason === "no_cash_payee")
    ? "cash"
    : (layoutKind(rows) ?? "merchant");
}

/** The banks of the rows, each once. Null stands for accounts without a bank name. */
function banksOfRows(
  rows: ReviewRow[],
  accounts: Account[],
): (string | null)[] {
  const banks = new Map<string, string | null>();
  for (const { account_id } of rows) {
    const bank =
      accounts.find((one) => one.id === account_id)?.institution ?? "";
    const simple = simpleText(bank);
    if (!banks.has(simple)) banks.set(simple, simple === "" ? null : bank);
  }
  return [...banks.values()];
}

/**
 * Says why one text cannot be for all of these rows, or null if it can. Banks write the same store
 * differently, and a start that fits both would be for all banks. The same name is no problem.
 */
export function whyNotOneText(
  rows: ReviewRow[],
  accounts: Account[],
): string | null {
  const banks = banksOfRows(rows, accounts);
  const names = new Set(rows.map((row) => row.cleaned_text));
  if (banks.length < 2 || names.size < 2) return null;
  const shown = banks.map((bank) => bank ?? "an account without a bank name");
  return `These rows come from different banks: ${shown.join(", ")}. Banks write the same store differently, so each bank needs its own text. Correct the rows of one bank first, then those of the next one with the same payee.`;
}

/** What the inputs for the text start with: the whole name, or the start that all names share. */
export function nameToRecognize(
  rows: ReviewRow[],
  accounts: Account[],
): { found: NameWithoutPayee; isStart: boolean } {
  const names = [...new Set(rows.map((row) => row.cleaned_text))];
  const start = names.length > 1 ? sharedStart(names) : null;
  return {
    found: {
      name: start ?? names[0] ?? "",
      rows: rows.length,
      institutions: banksOfRows(rows, accounts),
      suggested_payee: null, // the form has its own field for the name
      possible_transfers: 0,
      ask_each_time: layoutAsks(rows),
      suggested_kind: layoutKind(rows),
    },
    isStart: start !== null,
  };
}

/**
 * The longest start of all names that ends with a whole word or number, or null. The last word of
 * a name that the bank cut short is not a whole word if another name continues it.
 */
function sharedStart(names: string[]): string | null {
  const [first = [], ...others] = names.map((name) => Array.from(name));
  let length = 0;
  while (
    length < first.length &&
    others.every((name) => name[length] === first[length])
  )
    length += 1;
  for (; length >= SHORTEST_OPEN_START; length -= 1) {
    const [before = "", after = ""] = first.slice(length - 1, length + 1);
    if (!/[\p{L}\p{M}\p{N}]/u.test(before)) continue; // a space, or a sign as in "#12"
    const cuts = [after, ...others.map((name) => name[length] ?? "")].some(
      (next) =>
        (/[\p{L}\p{M}]/u.test(before) && /[\p{L}\p{M}]/u.test(next)) ||
        (/\p{N}/u.test(before) && /\p{N}/u.test(next)),
    );
    if (!cuts) return first.slice(0, length).join("");
  }
  return null;
}

/**
 * Says for which type of the layout the choice is, if the rows have several. The rows are in the
 * order of the list, and the program decides in the same way (Engine Design §8.1).
 */
export function describeLayoutTypes(
  rows: ReviewRow[],
  chosen: TransactionType,
): string | null {
  if (new Set(rows.map((row) => row.type)).size < 2) return null;
  const start = "The bank's layout gives these rows different types.";
  // An assumed type says nothing, and the chosen one is always fine.
  const said = rows
    .filter(
      ({ type, type_reason }) =>
        type_reason.source === "profile_pattern" && type !== chosen,
    )
    .map((row) => row.type);
  const [kept, ...others] = new Set(said);
  if (!kept || others.length === 0)
    return `${start} The choice is for all of them.`;
  const left = others.map((type) => TYPE_NAMES[type].toLowerCase()).join(", ");
  return `${start} The choice is for the first of them in the list: ${TYPE_NAMES[kept].toLowerCase()}. Later rows of another type stay in review (${left}).`;
}

/** Finds the saved choice that a new one would replace, also one that is switched off. */
export function choiceToReplace(
  defaults: PayeeDefault[],
  { saved }: ChoiceOwner,
  row: ReviewRow | undefined,
  account_id: string | null,
): PayeeDefault | null {
  return (
    defaults.find(
      (one) =>
        one.payee_id === saved?.id &&
        one.direction === row?.type_reason.direction &&
        one.account_id === account_id,
    ) ?? null
  );
}

export function describeReplaced(
  { type, category_id, is_active }: PayeeDefault,
  categories: { id: string; name: string; parent_id: string | null }[],
): string {
  const category = categories.find((one) => one.id === category_id);
  const parent = categories.find((one) => one.id === category?.parent_id);
  const name = category
    ? `, ${withParent({ ...category, parent_name: parent?.name ?? null })}`
    : "";
  return `This replaces your former choice: ${TYPE_NAMES[type].toLowerCase()}${name}${is_active ? "" : " (switched off)"}.`;
}

/** Says what was saved with a correction. */
export function whatWasRemembered(
  name: string,
  isDefault: boolean,
  becameReady: number,
): string {
  const saved = `Your ${isDefault ? "default" : "choice"} for ${name} was saved.`;
  if (becameReady === 0) return saved;
  return `${saved} ${count(becameReady, "other row")} ${becameReady === 1 ? "is" : "are"} ready now.`;
}
