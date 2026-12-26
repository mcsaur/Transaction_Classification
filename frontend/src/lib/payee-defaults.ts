import { queryOptions, useQuery } from "@tanstack/react-query";

import {
  ApiError,
  bringBackPayeeDefault,
  changePayeeDefault,
  deletePayeeDefault,
  getPayeeDefaults,
  type Account,
  type Category,
  type Payee,
  type PayeeDefault,
  type PayeeDefaultChange,
  type RowChanges,
} from "@/lib/api";
import { nameOf } from "@/lib/categories";
import { usePayeeChange } from "@/lib/payees";
import { whyNotDone } from "@/lib/problems";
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
  rows: RowChanges;
}

const DONE = {
  save: "was saved",
  switch_on: "was switched on",
  switch_off: "was switched off",
  delete: "was deleted",
  bring_back: "is back as it was",
};

/**
 * Says what was done with a choice and what that did to the open rows, for all actions in the
 * same words. `answer` is what the program answered. Without rows that changed, it stays short.
 */
export function whatWasDone(
  action: keyof typeof DONE,
  { name }: Payee,
  answer: RowChanges & Partial<PayeeDefault>,
): string {
  const done = `The choice for ${name} ${DONE[action]}.`;
  return [done, whatRowsDid(answer)].filter(Boolean).join(" ");
}

/** Says how many open rows changed and why, or nothing. After deleting, there is no choice. */
export function whatRowsDid({
  rows_back_to_review: back,
  became_ready: ready,
  back_because: effects,
  is_active,
}: RowChanges & Partial<PayeeDefault>): string {
  const sentences = [];
  if (ready > 0) sentences.push(`${count(ready, "open row")} became ready.`);
  if (back > 0) {
    // If the choice is gone or switched off, that is the reason, as the user wanted.
    const why = is_active ? whyBack(effects, back === 1 ? "it" : "them") : "";
    sentences.push(`${count(back, "open row")} went back to review${why}.`);
  }
  return sentences.join(" ");
}

function whyBack(effects: RowChanges["back_because"], them: string): string {
  if (effects.includes("archived"))
    return `, because the category of this choice is archived. Choose another category to make ${them} ready`;
  const reasons = [
    effects.includes("other_type") &&
      `the bank's layout gives ${them} another type than this choice`,
    effects.includes("other_purchase") &&
      "you bought something for the same amount in another category",
    // The choice itself would make them ready.
    effects.includes("ready") &&
      "you still have to say what the other side of a transfer is",
  ].filter(Boolean);
  return reasons.length === 0 ? "" : `, because ${reasons.join(", or ")}`;
}

/** Says why a deleted choice is still gone. Only the page that deleted it can ask for it. */
export function whyNotBroughtBack(error: unknown): string {
  const what = "The choice was not brought back";
  return error instanceof ApiError && error.code === "NOT_FOUND"
    ? `${what}, because the payee no longer exists.`
    : whyNotDone(error, what);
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
