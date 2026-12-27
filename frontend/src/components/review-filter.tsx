import { Field } from "@/components/field";
import type { Account, Category, Payee } from "@/lib/api";
import { pathOf } from "@/lib/categories";
import type { FilterValues } from "@/lib/review-filter";
import { TYPE_NAMES } from "@/lib/transaction-types";
import { TRANSFER_NAMES } from "@/lib/transfers";

/** What has an input here. */
type Shown = Exclude<keyof FilterValues, "row_ids">;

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
    ([name, value]) => name !== "text" && name !== "row_ids" && value !== "",
  ).length;

  function choice(
    name: Shown,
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

  function entry(name: Shown, label: string, type: "search" | "date") {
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
        <div className="grid gap-x-4 pt-2 sm:grid-cols-2 lg:grid-cols-3">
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
          {choice("transfer", "Transfer", Object.entries(TRANSFER_NAMES))}
          {entry("bank_category", "The bank's category", "search")}
          {entry("first_date", "From", "date")}
          {entry("last_date", "To", "date")}
        </div>
      </details>
    </div>
  );
}
