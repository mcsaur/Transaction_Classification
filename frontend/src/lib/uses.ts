import type { Category, Merge } from "@/lib/api";
import { countBankCategories, useBankCategories } from "@/lib/bank-categories";
import { countChoices, usePayeeDefaults } from "@/lib/payee-defaults";
import { usePayees } from "@/lib/payees";
import { useRules } from "@/lib/rules";
import { count } from "@/lib/session";

/** Returns a function that counts what uses a category. A merge changes all of it. */
export function useCountUses(): (category: Category) => Merge {
  const { data: payees = [] } = usePayees();
  const { data: matched } = useBankCategories();
  const { data: defaults = [] } = usePayeeDefaults();
  const { data: rules = [] } = useRules();
  return ({ id }) => ({
    payees: payees.filter((one) => one.category_ids.includes(id)).length,
    bank_categories: (matched?.mappings ?? []).filter(
      (one) => one.category_id === id,
    ).length,
    payee_defaults: defaults.filter((one) => one.category_id === id).length,
    rules: rules.filter((one) => one.category_id === id).length,
  });
}

export function isUsed(uses: Merge): boolean {
  return Object.values(uses).some((number) => number > 0);
}

/** Writes what uses a category, for example "2 payees and 1 bank category". */
export function describeUses(uses: Merge): string {
  const { payees, bank_categories, payee_defaults, rules } = uses;
  const parts = [
    (payees > 0 || !isUsed(uses)) && count(payees, "payee"),
    bank_categories > 0 && countBankCategories(bank_categories),
    payee_defaults > 0 && countChoices(payee_defaults),
    rules > 0 && count(rules, "rule"),
  ].filter((part) => part !== false);
  return new Intl.ListFormat("en-GB").format(parts); // without a comma before "and"
}
