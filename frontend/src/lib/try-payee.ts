import { useQuery } from "@tanstack/react-query";

import {
  tryPayee,
  type Payee,
  type ReviewRow,
  type RowWithPayee,
} from "@/lib/api";
import { categoryOf, KEEP, refundOf, typeOf } from "@/lib/correction";
import { describeCategory, filledInType } from "@/lib/review";
import { TYPE_NAMES } from "@/lib/transaction-types";

/** What the rows of a form would show with the payee that the user chose for them. */
export interface TriedPayee {
  /** The category that all of them would get, or "" if the user has to choose. */
  category: string;
  /** Says which category was filled in and why, or why there is none. */
  why: string;
  /**
   * The rows with the type that they get with this payee. Everything else is still as before,
   * because the program compares the correction with it.
   */
  rows: ReviewRow[];
  /** The category that they would get as refunds. Only offered. */
  refund: ReturnType<typeof refundOf>;
}

/** A payee that is not saved, so it has no categories or choices. */
export const NOT_SAVED = { id: null, name: "" } as const;

type ChosenPayee = Pick<Payee, "id" | "name"> | typeof NOT_SAVED;

/**
 * Asks the program what these rows would show with this payee. It calculates as for the list, so
 * the page has no order of its own. Null: no payee, or the answer is not there yet.
 */
export function useTriedPayee(
  rows: ReviewRow[],
  payee: ChosenPayee | null,
  /** The answer belongs to this state of the settings and the open files. */
  revision: number,
): { tried: TriedPayee | null; isError: boolean } {
  const row_ids = rows.map((row) => row.id);
  const { data, isError } = useQuery({
    queryKey: ["try-payee", payee?.id, row_ids, revision],
    queryFn: ({ signal }) =>
      tryPayee({ row_ids, payee_id: payee?.id ?? null }, signal),
    enabled: payee !== null && rows.length > 0,
    // After another change, the last answer for the same payee stays until the new one is there.
    placeholderData: (before, query) =>
      query?.queryKey[1] === payee?.id ? before : undefined,
    gcTime: 0,
  });
  return {
    tried: payee && data ? withPayee(rows, payee, data) : null,
    isError,
  };
}

export function withPayee(
  rows: ReviewRow[],
  { id, name }: ChosenPayee,
  answer: RowWithPayee[],
): TriedPayee {
  const typed: ReviewRow[] = [];
  const shown: ReviewRow[] = [];
  for (const row of rows) {
    const one = answer.find(({ row_id }) => row_id === row.id);
    // What the user confirmed stays.
    const isKept = !one || row.decision !== null;
    const { category, as_refund, choice, rule, type_with_category } = isKept
      ? row
      : one;
    const now = { ...row, choice, rule, type_with_category };
    const payee: ReviewRow["payee"] =
      id === null
        ? { reason: "no_match", candidates: [], text: null }
        : { reason: "text", candidates: [{ id, name }], text: null };
    typed.push(now);
    shown.push(isKept ? row : { ...now, category, as_refund, payee });
  }
  const ids = new Set(shown.map((row) => categoryOf(row)?.id ?? ""));
  const [only = ""] = ids.size === 1 ? ids : [];
  const isAsBefore = rows.every((row) => categoryOf(row)?.id === only);
  // The offer for a refund says its own reason.
  const reasons = new Set(
    shown.map((row) => describeCategory({ ...row, as_refund: null })),
  );
  const [why = ""] = reasons;
  // That a new payee has no category yet is clear.
  const isClear = id === null && !only;
  return {
    category: isAsBefore ? KEEP : only,
    why: isClear
      ? ""
      : reasons.size < 2
        ? why
        : only
          ? "Filled in: all of these rows get this category with this payee."
          : "No category yet: these rows would get different ones with this payee.",
    rows: typed,
    refund: refundOf(shown),
  };
}

/** Says that another payee gives the rows another type, or nothing. */
export function describeNewType(
  before: ReviewRow[],
  now: ReviewRow[],
): string | null {
  const changed = now.filter((row) => {
    const old = before.find((one) => one.id === row.id);
    return old && typeOf(old) !== typeOf(row);
  });
  const [first] = changed;
  if (!first) return null;
  const types = new Set(changed.map(typeOf));
  const isChosen = filledInType(first) !== undefined;
  const why = isChosen ? "your choice for this payee" : "the bank's layout";
  return types.size === 1
    ? `Type: ${TYPE_NAMES[typeOf(first)]}, because of ${why}.`
    : `The types follow ${why}.`;
}
