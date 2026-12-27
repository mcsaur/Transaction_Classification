import type { Category, Decision, Payee, ReviewRow } from "@/lib/api";
import { CASH, simpleText, suggestedName } from "@/lib/payees";
import {
  filledInType,
  isPaired,
  STATE_NAMES,
  whyOriginal,
  withParent,
} from "@/lib/review";
import { count } from "@/lib/session";
import { TYPE_NAMES, type TransactionType } from "@/lib/transaction-types";

/** Each row keeps what it shows. */
export const KEEP = "keep";
/** The payee is only a name for these rows. */
export const OTHER = "other";

/** More are only counted, so that the form stays short. */
const BANK_CATEGORIES_NAMED = 3;

/** What the form contains. An empty text means that the user has to choose. */
export interface CorrectionValues {
  /** KEEP, OTHER or the id of a saved payee. */
  payee: string;
  /** Only for OTHER. */
  name: string;
  /** KEEP or the id of a category. */
  category: string;
  type: TransactionType | typeof KEEP;
}

/** The payee that a row shows, or null if the program does not know it. */
export function payeeOf({ decision, payee }: ReviewRow) {
  if (decision) return decision.payee;
  const isKnown = payee?.reason === "text" || payee?.reason === "cash";
  return (isKnown && payee.candidates[0]) || null;
}

/** The category that a row shows, or null if none is suggested. */
export function categoryOf({ decision, category }: ReviewRow) {
  if (decision) return decision.category;
  return (category.candidates.length === 1 && category.candidates[0]) || null;
}

/** The type that a row shows: the user's decision or choice, otherwise that of the layout. */
export function typeOf(row: ReviewRow): TransactionType {
  return row.decision?.type ?? filledInType(row) ?? row.type;
}

/** The name for a new payee of these rows, or "" if they have one or would get different ones. */
export function newNameOf(rows: ReviewRow[]): string {
  const names = rows.map((row) => {
    if (payeeOf(row)) return "";
    // Such a text names a machine or a place, not the payee.
    if (row.payee?.reason === "no_cash_payee") return CASH;
    if (row.payee?.reason === "several_cash_payees") return "";
    return suggestedName(row.suggested_payee, row.cleaned_text);
  });
  const [first = ""] = names;
  return names.every((name) => simpleText(name) === simpleText(first))
    ? first
    : "";
}

/** The saved payee that has the name of these rows, if no text fits them yet. */
export function suggestedPayee(
  rows: ReviewRow[],
  payees: Payee[],
): Payee | null {
  const areNew = rows.every(
    (row) => !row.decision && row.payee?.reason === "no_match",
  );
  return areNew ? payeeNamed(newNameOf(rows), payees) : null;
}

/** What the form starts with: rows keep what they have, if all of them have it. */
export function startValues(rows: ReviewRow[]): CorrectionValues {
  return {
    payee: rows.every((row) => payeeOf(row) ?? isPaired(row)) ? KEEP : "",
    name: newNameOf(rows),
    category: rows.every(categoryOf) ? KEEP : "",
    type: KEEP,
  };
}

/** Whether a payee is missing that only a transfer between own accounts does not need. */
export function lacksPayee(
  rows: ReviewRow[],
  payee: string,
  result: TypeResult | null,
): boolean {
  return payee === KEEP && !rows.every(payeeOf) && endsTransfer(rows, result);
}

/** Whether rows that are one transfer now become something else. */
export function endsTransfer(
  rows: ReviewRow[],
  result: TypeResult | null,
): boolean {
  if (!rows.some(isPaired) || !result || !("types" in result)) return false;
  return result.types.some((type) => type !== "transfer_candidate");
}

/** Another tab can take away what the rows had. Then the user has to choose. */
export function stillPossible(
  values: CorrectionValues,
  rows: ReviewRow[],
): CorrectionValues {
  const start = startValues(rows);
  return {
    ...values,
    payee: values.payee === KEEP ? start.payee : values.payee,
    category: values.category === KEEP ? start.category : values.category,
  };
}

/** A row that is different from what the form showed before, and in which way. */
export interface RowChange {
  row: ReviewRow;
  /** For example "Payee: now Example Store, before none." */
  parts: string[];
}

/** Compares what the rows show with what they showed before. Rows that are gone are left out. */
export function whatChanged(
  before: ReviewRow[],
  now: ReviewRow[],
): RowChange[] {
  return now.flatMap((row) => {
    const old = before.find((one) => one.id === row.id);
    if (!old) return [];
    const was = whatIsShown(old);
    const parts = whatIsShown(row).flatMap(([what, shown], place) => {
      const earlier = was[place]?.[1] ?? "";
      return shown === earlier
        ? []
        : [`${what}: now ${shown}, before ${earlier}.`];
    });
    return parts.length > 0 ? [{ row, parts }] : [];
  });
}

function whatIsShown(row: ReviewRow): [what: string, shown: string][] {
  const category = categoryOf(row);
  return [
    ["State", STATE_NAMES[row.state]],
    ["Payee", payeeOf(row)?.name ?? "none"],
    ["Category", category ? withParent(category) : "none"],
    ["Type", TYPE_NAMES[typeOf(row)]],
  ];
}

/** The kind that a new category for these rows starts with. A refund is never income. */
export function kindToStartWith(
  rows: ReviewRow[],
  type: CorrectionValues["type"],
): Category["kind"] {
  const isIncome = rows.every(
    (row) =>
      !row.amount.startsWith("-") &&
      (type === KEEP ? typeOf(row) : type) !== "refund",
  );
  return isIncome ? "income" : "expense";
}

/** What becomes of the types: the type of each row, or why they do not suit. */
export type TypeResult =
  | { types: TransactionType[] }
  | {
      problem: string;
      /** The one type that would suit all rows. The user has to agree. */
      offer: TransactionType | null;
    };

/**
 * Says which type each row gets, as the program would decide. Null: a category is still missing.
 * The rules come with the rows (Engine Design §4.1); only their result is put into words here.
 */
export function typesWith(
  rows: ReviewRow[],
  { category, type }: CorrectionValues,
  categories: Category[],
): TypeResult | null {
  const results = [];
  for (const row of rows) {
    const id = category === KEEP ? categoryOf(row)?.id : category;
    const chosen = categories.find((one) => one.id === id);
    if (!chosen) return null;
    const { kind, name } = chosen;
    const now = type === KEEP ? typeOf(row) : type;
    const next = type === KEEP ? row.type_with_category[kind] : type;
    const possible = row.suitable_types[kind] ?? [];
    const fitting = row.fitting_type[kind] ?? null;
    results.push({
      name,
      now,
      next: next && possible.includes(next) ? next : null,
      isUnknown: next === "unknown",
      isImpossible: possible.length === 0,
      // A refund never becomes income by choosing a category, not even with one click.
      fitting: now === "refund" && fitting === "income" ? null : fitting,
    });
  }

  const wrong = results.filter((one) => one.next === null);
  const [first] = wrong;
  if (!first) return { types: results.flatMap(({ next }) => next ?? []) };
  const { fitting } = first;
  // The type counts for all rows of the form, so it must not change one that is right.
  const isForAll = results.every(
    (one) => (one.next ?? one.fitting) === fitting,
  );
  const offer = isForAll ? fitting : null;
  return { problem: describeProblem(wrong, rows.length, offer), offer };
}

interface WrongRow {
  name: string;
  now: TransactionType;
  isUnknown: boolean;
  isImpossible: boolean;
}

function describeProblem(
  wrong: WrongRow[],
  all: number,
  offer: TransactionType | null,
): string {
  const rows = all === 1 ? "" : ` for ${count(wrong.length, "row")}`;
  if (wrong.every((one) => one.isUnknown))
    return `The type is not known${rows}. Choose it.`;
  const names = [...new Set(wrong.map((one) => `"${one.name}"`))].join(", ");
  if (wrong.every((one) => one.isImpossible))
    return `${names} does not suit${rows}, because it is for income and money went out. Choose another category.`;
  const types = [...new Set(wrong.map((one) => TYPE_NAMES[one.now]))].join(
    ", ",
  );
  const what = `${names} does not suit the type ${types}${rows}.`;
  if (offer) return what;
  return all === 1
    ? `${what} Choose another category or type.`
    : `${what} Choose another category or type, or correct these rows separately.`;
}

/** Says which types the rows get, for example "The category sets the type: Refund." */
export function describeTypes(
  types: TransactionType[],
  rows: ReviewRow[],
  isChosen: boolean,
): string {
  const [first] = types;
  if (first && types.length === 1) {
    const changes = !isChosen && rows[0] && typeOf(rows[0]) !== first;
    return changes
      ? `The category sets the type: ${TYPE_NAMES[first]}.`
      : `Type: ${TYPE_NAMES[first]}.`;
  }
  const counts = new Map<TransactionType, number>();
  for (const one of types) counts.set(one, (counts.get(one) ?? 0) + 1);
  const parts = [...counts].map(
    ([type, rows]) => `${TYPE_NAMES[type]} for ${count(rows, "row")}`,
  );
  return `Type: ${parts.join(", ")}.`;
}

/** Returns the saved payee that has this name already, also one that is switched off. */
export function payeeNamed(name: string, payees: Payee[]): Payee | null {
  const simple = simpleText(name);
  return payees.find((one) => simpleText(one.name) === simple) ?? null;
}

/** The categories to show first: those that the user gave the payee of these rows. */
export function categoriesOfPayee(
  payee: string,
  rows: ReviewRow[],
  payees: Payee[],
  categories: Category[],
): Category[] {
  const ids = new Set(
    payee === KEEP || payee === ""
      ? rows.map((row) => payeeOf(row)?.id ?? null)
      : [payee],
  );
  const [only] = ids;
  const known = ids.size === 1 && payees.find((one) => one.id === only);
  if (!known) return [];
  return categories.filter(
    (one) => one.is_active && known.category_ids.includes(one.id),
  );
}

/** The categories that the bank sent for these rows, or undefined if it sent none. */
export function whatBankSays(rows: ReviewRow[]): string | undefined {
  const names = new Map<string, string>();
  for (const { bank_category: name } of rows)
    if (name && !names.has(simpleText(name))) names.set(simpleText(name), name);
  const all = [...names.values()];
  if (all.length === 0) return undefined;
  const more = all.length - BANK_CATEGORIES_NAMED;
  return `Your bank says: ${all.slice(0, BANK_CATEGORIES_NAMED).join(", ")}${more > 0 ? ` and ${count(more, "other")}` : ""}.`;
}

/** The archived category that all these rows would otherwise get from their bank, or null. */
export function archivedMatchOf(rows: ReviewRow[]) {
  const [first] = rows;
  const archived = first?.category.archived_match ?? null;
  return rows.every((row) => row.category.archived_match?.id === archived?.id)
    ? archived
    : null;
}

/** The category that all these rows would get as refunds, with the reason, or null. */
export function refundOf(rows: ReviewRow[]) {
  const [first] = rows;
  const refund = first?.as_refund ?? null;
  const [category] = refund?.candidates ?? [];
  if (!refund || !category) return null;
  const isForAll = rows.every(
    (row) => row.as_refund?.candidates[0]?.id === category.id,
  );
  return isForAll
    ? { category, why: rows.length === 1 ? whyOriginal(refund) : null }
    : null;
}

/** What the program is asked to do. Null: nothing is different from what the rows show. */
export function asDecision(
  rows: ReviewRow[],
  { payee, name, category, type }: CorrectionValues,
): Decision | null {
  if (payee === KEEP && category === KEEP && type === KEEP) return null;
  return {
    row_ids: rows.map((row) => row.id),
    action: "correct",
    ...(payee === OTHER && { payee: { name: name.trim() } }),
    // Without one, it is a transfer that needs none.
    ...(payee && payee !== OTHER && payee !== KEEP && { payee: { id: payee } }),
    ...(category !== KEEP && { category_id: category }),
    ...(type !== KEEP && { type }),
  };
}
