import type { Account, Category, Payee, RowsToFind } from "@/lib/api";
import type { RowState } from "@/lib/review";
import type { TransferState } from "@/lib/transfers";
import type { TransactionType } from "@/lib/transaction-types";

/** What the inputs contain. An empty text means that it does not matter. */
export interface FilterValues {
  text: string;
  account_id: string;
  type: TransactionType | "";
  missing: "" | "payee" | "category";
  payee_id: string;
  category_id: string;
  first_date: string;
  last_date: string;
  bank_category: string;
  transfer: TransferState | "";
  /** Exactly these rows, for example those that stop the export. Empty: it does not matter. */
  row_ids: readonly string[];
}

export const NO_FILTER: FilterValues = {
  text: "",
  account_id: "",
  type: "",
  missing: "",
  payee_id: "",
  category_id: "",
  first_date: "",
  last_date: "",
  bank_category: "",
  transfer: "",
  row_ids: [],
};

/** A group of rows that the user can look at. Rows that are not exported are one of their own. */
export type Group = "all" | "not_exported" | RowState;

/** Translates what the user chose into what the program understands. */
export function inWords(
  group: Group,
  { missing, row_ids, ...filter }: FilterValues,
): RowsToFind {
  const wanted = Object.fromEntries(
    Object.entries(filter)
      .map(([name, value]) => [name, value.trim()])
      .filter(([, value]) => value !== ""),
  ) as RowsToFind;
  wanted.pairs_as_one = true;
  if (row_ids.length > 0) wanted.row_ids = [...row_ids];
  if (missing === "payee") wanted.has_payee = false;
  if (missing === "category") wanted.has_category = false;
  if (group === "not_exported" || group === "confirmed") {
    wanted.state = "confirmed";
    wanted.is_before_changeover = group === "not_exported";
  } else if (group !== "all") wanted.state = group;
  return wanted;
}

/** The rows of this list that still need a review, or null if the list never has any. */
export function waitingIn(
  group: Group,
  filter: FilterValues,
): RowsToFind | null {
  return group === "needs_review" || group === "all"
    ? inWords("needs_review", filter)
    : null;
}

/** Leaves out what was deleted. The same values come back if everything is still there. */
export function onlyKnown(
  filter: FilterValues,
  {
    accounts,
    payees,
    categories,
  }: {
    accounts: Account[] | undefined;
    payees: Payee[] | undefined;
    categories: Category[] | undefined;
  },
): FilterValues {
  const isGone = (id: string, all: { id: string }[] | undefined) =>
    id !== "" && all !== undefined && !all.some((one) => one.id === id);
  const gone: Partial<FilterValues> = {
    ...(isGone(filter.account_id, accounts) && { account_id: "" }),
    ...(isGone(filter.payee_id, payees) && { payee_id: "" }),
    ...(isGone(filter.category_id, categories) && { category_id: "" }),
  };
  return Object.keys(gone).length === 0 ? filter : { ...filter, ...gone };
}
