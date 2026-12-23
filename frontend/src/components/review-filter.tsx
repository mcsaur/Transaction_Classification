import { Field } from "@/components/field";
import type { Account, Category, Payee } from "@/lib/api";
import { pathOf } from "@/lib/categories";
import { TYPE_NAMES, type TransactionType } from "@/lib/transaction-types";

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
};

interface ReviewFilterProps {
  values: FilterValues;
  onChange: (values: FilterValues) => void;
  accounts: Account[];
  payees: Payee[];
  categories: Category[];
}

/** Chooses which rows the list shows. */
export function ReviewFilter({
  values,
  onChange,
  accounts,
  payees,
  categories,
}: ReviewFilterProps) {
  const inUse = Object.entries(values).filter(
    ([name, value]) => name !== "text" && value !== "",
  ).length;

  function choice(
    name: keyof FilterValues,
    label: string,
    options: (readonly [string, string])[],
  ) {
    return (
      <Field label={label} error={undefined}>
        {(input) => (
          <select
            {...input}
            value={values[name]}
            onChange={(event) => {
              onChange({ ...values, [name]: event.target.value });
            }}
          >
            <option value="">All</option>
            {options.map(([value, shown]) => (
              <option key={value} value={value}>
                {shown}
              </option>
            ))}
          </select>
        )}
      </Field>
    );
  }

  function entry(
    name: keyof FilterValues,
    label: string,
    type: "search" | "date",
  ) {
    return (
      <Field label={label} error={undefined}>
        {(input) => (
          <input
            {...input}
            type={type}
            maxLength={type === "search" ? 200 : undefined}
            autoComplete="off"
            value={values[name]}
            onChange={(event) => {
              onChange({ ...values, [name]: event.target.value });
            }}
          />
        )}
      </Field>
    );
  }

  return (
    <div role="search" aria-label="Rows" className="flex flex-col gap-2">
      {entry("text", "Search in texts and payees", "search")}
      <details>
        <summary className="w-fit cursor-pointer rounded-md py-2 text-sm font-medium text-primary outline-none focus-visible:ring-3 focus-visible:ring-ring">
          More filters{inUse > 0 && ` (${String(inUse)} in use)`}
        </summary>
        <div className="grid gap-x-4 pt-2 sm:grid-cols-2">
          {choice(
            "account_id",
            "Account",
            accounts.map((one) => [one.id, one.name]),
          )}
          {choice("type", "Type", Object.entries(TYPE_NAMES))}
          {choice("missing", "Missing", [
            ["payee", "Without a payee"],
            ["category", "Without a category"],
          ])}
          {choice(
            "payee_id",
            "Payee",
            payees.map((one) => [one.id, one.name]),
          )}
          {choice(
            "category_id",
            "Category",
            categories.map((one) => [one.id, pathOf(categories, one)]),
          )}
          {entry("bank_category", "The bank's category", "search")}
          {entry("first_date", "From", "date")}
          {entry("last_date", "To", "date")}
        </div>
      </details>
    </div>
  );
}
