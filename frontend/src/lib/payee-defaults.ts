import { queryOptions, useQuery } from "@tanstack/react-query";

import {
  ApiError,
  bringBackPayeeDefault,
  changePayeeDefault,
  deletePayeeDefault,
  getPayeeDefaults,
  type Account,
  type Category,
  type PayeeDefault,
  type PayeeDefaultChange,
} from "@/lib/api";
import { nameOf } from "@/lib/categories";
import { usePayeeChange } from "@/lib/payees";
import { count } from "@/lib/session";
import { TYPE_NAMES, type TransactionType } from "@/lib/transaction-types";

const saved = queryOptions({
  queryKey: ["payee-defaults"],
  queryFn: getPayeeDefaults,
});

/** Returns what the user chose with "always for this payee". */
export function usePayeeDefaults() {
  return useQuery(saved);
}

/** Changes a choice, based on the state in which the user saw it. */
export function useChangeChoice() {
  return usePayeeChange(
    ({
      choice,
      change,
    }: {
      choice: PayeeDefault;
      change: PayeeDefaultChange;
    }) => changePayeeDefault(choice, change),
  );
}

export function useDeleteChoice() {
  return usePayeeChange(deletePayeeDefault);
}

/** Saves a deleted choice again. It takes its ID. */
export function useBringBack() {
  return usePayeeChange(bringBackPayeeDefault);
}

/** A choice that the user deleted since the page was opened, and what that did. */
export interface DeletedChoice {
  choice: PayeeDefault;
  rowsBackToReview: number;
}

/** Says what deleting a choice did to the open rows. */
export function whatWentBack(rows: number): string {
  return rows === 0
    ? "No open rows went back to review."
    : `${count(rows, "open row")} went back to review.`;
}

/** Says what bringing back a choice did to the open rows, or nothing. */
export function whatIsReadyAgain(rows: number): string {
  return rows === 0 ? "" : ` ${count(rows, "open row")} ready again.`;
}

export function countChoices(number: number): string {
  return count(number, '"always" choice');
}

/** Says for which rows a choice is, for example "Money out, all accounts". */
export function describePlace(
  { direction, account_id }: PayeeDefault,
  accounts: Account[],
): string {
  const moved = direction === "money_out" ? "Money out" : "Money in";
  if (account_id === null) return `${moved}, all accounts`;
  const account = accounts.find((one) => one.id === account_id);
  return `${moved}, only ${account?.name ?? "one account"}`;
}

/** Writes a choice, for example "Money out, all accounts: Spending, Food". */
export function describeChoice(
  choice: PayeeDefault,
  accounts: Account[],
  categories: Category[],
): string {
  return `${describePlace(choice, accounts)}: ${TYPE_NAMES[choice.type]}, ${nameOf(categories, choice.category_id)}`;
}

/** Says why a choice that is in use does nothing, or null. */
export function whyNotUsed(
  { category_id, is_active }: PayeeDefault,
  categories: Category[],
): string | null {
  const category = categories.find((one) => one.id === category_id);
  if (!is_active || category?.is_active !== false) return null;
  return "Its category is archived, so this choice makes no row ready. Choose another category, or use this one again on the page Categories.";
}

/**
 * Names the layout's type of the row for which the user made the choice, if it is another one
 * than the user chose. Such rows are the exception that the choice allows (Engine Design §8.1).
 */
export function describeException({
  type,
  layout_type,
}: PayeeDefault): string | null {
  if (type === layout_type || layout_type === "unknown") return null;
  return `Also for rows that the bank's layout calls "${TYPE_NAMES[layout_type]}".`;
}

/** The types that the user can choose with this category. */
export function typesFor(
  { suitable_types }: PayeeDefault,
  category: Category | undefined,
): TransactionType[] {
  return (category && suitable_types[category.kind]) ?? [];
}

/** Says what is wrong with a category that the program refused, or null for something else. */
export function whyNotThisCategory(error: unknown): string | null {
  switch (error instanceof ApiError && error.code) {
    case "UNKNOWN_CATEGORY":
    case "ARCHIVED_CATEGORY":
      return "This category was deleted or archived in another tab. Choose another one.";
    case "CATEGORY_DOES_NOT_SUIT":
      return "This category does not suit the type any more. Choose another one.";
    default:
      return null;
  }
}
