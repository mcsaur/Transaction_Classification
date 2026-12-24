import {
  queryOptions,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";

import {
  ApiError,
  getBankCategories,
  getOpenBankCategories,
  saveBankCategories,
  type BankCategory,
  type Category,
  type OpenBankCategories,
} from "@/lib/api";
import { simpleText } from "@/lib/payees";
import { explain } from "@/lib/problems";
import { count } from "@/lib/session";

const saved = queryOptions({
  queryKey: ["bank-categories"],
  queryFn: getBankCategories,
});

/** Returns which of the user's categories belongs to which category of a bank. */
export function useBankCategories() {
  return useQuery(saved);
}

/** Returns the categories that the banks sent in the open files. */
export function useOpenBankCategories() {
  return useQuery({
    queryKey: ["open-bank-categories"],
    queryFn: getOpenBankCategories,
    gcTime: 0, // they come from the bank files
  });
}

/** Saves all of them together. Asks for the current state afterwards, also after a refusal. */
export function useSaveBankCategories() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({
      all,
      revision,
    }: {
      all: BankCategory[];
      revision: number;
    }) => saveBankCategories(all, revision),
    onSettled: () =>
      Promise.all([
        client.invalidateQueries(saved),
        client.invalidateQueries({ queryKey: ["categories"] }),
      ]),
  });
}

/** A category of a bank that the user can match. */
export interface ToMatch {
  /** Says which one it is, whatever its spelling. */
  key: string;
  institution: string;
  name: string;
  /** How many open rows have it. */
  rows: number;
  /** The saved category, or empty. */
  categoryId: string;
}

/** The categories of one bank, those of the open files first. */
export interface BankToMatch {
  /** Stays the same when the spelling is known later. */
  key: string;
  name: string;
  categories: ToMatch[];
}

function keyOf(institution: string, name: string): string {
  return `${simpleText(institution)}\n${simpleText(name)}`;
}

/** Puts together what is saved and what is in the open files. Accounts without a bank are left out. */
export function banksToMatch(
  matches: BankCategory[],
  open: OpenBankCategories,
  /** The banks of the accounts by their simplified name, as they are written. */
  spelling: Map<string, string>,
  /** Shown too, even if another tab removed them. */
  before: BankCategory[] = [],
): BankToMatch[] {
  const savedAs = new Map(
    matches.map((one) => [
      keyOf(one.institution, one.bank_category),
      one.category_id,
    ]),
  );
  const found = [
    ...open.found.filter((one) => one.institution !== ""),
    ...[...matches, ...before].map((one) => ({ ...one, rows: 0 })),
  ];
  const banks = new Map<string, Map<string, ToMatch>>();
  for (const { institution, bank_category, rows } of found) {
    const bank = simpleText(institution);
    const key = keyOf(institution, bank_category);
    const known = banks.get(bank) ?? new Map<string, ToMatch>();
    banks.set(bank, known);
    if (!known.has(key))
      known.set(key, {
        key,
        institution,
        name: bank_category,
        rows,
        categoryId: savedAs.get(key) ?? "",
      });
  }
  return [...banks]
    .map(([bank, known]) => ({
      key: bank,
      name: spelling.get(bank) ?? bank,
      categories: [...known.values()],
    }))
    .sort((a, b) => a.name.localeCompare(b.name, "en"));
}

/** Finds the matches that are saved differently now than when the form was opened. */
export function changedSince(
  before: BankCategory[],
  banks: BankToMatch[],
): ReadonlySet<string> {
  const old = new Map(
    before.map((one) => [
      keyOf(one.institution, one.bank_category),
      one.category_id,
    ]),
  );
  return new Set(
    banks
      .flatMap((bank) => bank.categories)
      .filter((one) => one.categoryId !== (old.get(one.key) ?? ""))
      .map((one) => one.key),
  );
}

/** What is saved after these choices, or null if they change nothing. An empty choice is removed. */
export function withChoices(
  banks: BankToMatch[],
  choices: ReadonlyMap<string, string>,
): BankCategory[] | null {
  const all = banks.flatMap((bank) => bank.categories);
  const chosen = (one: ToMatch) => choices.get(one.key) ?? one.categoryId;
  if (all.every((one) => chosen(one) === one.categoryId)) return null;
  return all
    .filter((one) => chosen(one) !== "")
    .map((one) => ({
      institution: one.institution,
      bank_category: one.name,
      category_id: chosen(one),
    }));
}

/** Counts the categories of banks that are matched to this category. */
export function countMatches(
  matches: BankCategory[],
  { id }: Category,
): number {
  return matches.filter((one) => one.category_id === id).length;
}

/** Writes what uses a category, for example "2 payees and 1 bank category". */
export function describeUses(payees: number, bankCategories: number): string {
  return [
    (payees > 0 || bankCategories === 0) && count(payees, "payee"),
    bankCategories > 0 && countBankCategories(bankCategories),
  ]
    .filter(Boolean)
    .join(" and ");
}

export function countBankCategories(number: number): string {
  return count(number, "bank category", "bank categories");
}

/** Says why the choices were not saved. */
export function whyNotMatched(error: unknown): string {
  if (
    error instanceof ApiError &&
    ["UNKNOWN_CATEGORY", "ARCHIVED_CATEGORY"].includes(error.code)
  )
    return "Nothing was saved, because one of these categories was deleted or archived in another tab. Choose another one.";
  return explain(
    error as Error,
    "Your choice",
    "something was changed in another tab. The form shows the current state, and what you chose is kept. Check it, and save again.",
  );
}
