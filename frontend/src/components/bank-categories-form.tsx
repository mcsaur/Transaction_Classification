import { useEffect, useMemo, useRef, useState } from "react";
import { useForm } from "react-hook-form";

import { CategoriesByKind } from "@/components/category-options";
import { Field } from "@/components/field";
import { Form } from "@/components/form";
import { useAccounts } from "@/lib/accounts";
import {
  ApiError,
  type BankCategories,
  type Category,
  type OpenBankCategories,
} from "@/lib/api";
import {
  banksToMatch,
  changedSince,
  useBankCategories,
  useOpenBankCategories,
  useSaveBankCategories,
  whyNotMatched,
  withChoices,
  type ToMatch,
} from "@/lib/bank-categories";
import { nameOf, useCategories } from "@/lib/categories";
import { banksOf } from "@/lib/payees";
import { count } from "@/lib/session";

interface BankCategoriesFormProps {
  onSaved: (message: string) => void;
  onCancel: () => void;
}

/** Chooses one of the user's categories for each category that a bank sends. */
export function BankCategoriesForm(props: BankCategoriesFormProps) {
  // An older state would look as if another tab had changed something.
  const { data: saved, isError, isFetchedAfterMount } = useBankCategories();
  const { data: open, isError: isOpenError } = useOpenBankCategories();
  if (saved && isFetchedAfterMount && open)
    return <LoadedForm {...props} saved={saved} open={open} />;
  return isError || isOpenError ? (
    <p role="alert">
      The bank categories cannot be shown. The program may have stopped.
    </p>
  ) : null;
}

function LoadedForm({
  saved,
  open,
  onSaved,
  onCancel,
}: BankCategoriesFormProps & {
  saved: BankCategories;
  open: OpenBankCategories;
}) {
  const { data: accounts = [] } = useAccounts();
  const { data: categories = [] } = useCategories();
  const { mutateAsync: save } = useSaveBankCategories();
  const { refetch } = useBankCategories();
  const [before] = useState(saved.mappings);
  // Not the newest one: it can arrive without a click, and must not be overwritten unseen.
  const [revision, setRevision] = useState(saved.revision);
  // Only what the user chose here. Everything else follows a change in another tab.
  const [choices, setChoices] = useState<ReadonlyMap<string, string>>(
    new Map(),
  );
  const form = useForm({ defaultValues: { first: "" } });
  const content = useRef<HTMLDivElement>(null);
  const banks = useMemo(
    () => banksToMatch(saved.mappings, open, banksOf(accounts), before),
    [saved, open, accounts, before],
  );
  const changed = changedSince(before, banks);
  const withoutBank = open.found
    .filter((one) => one.institution === "")
    .reduce((sum, { rows }) => sum + rows, 0);

  useEffect(() => {
    (content.current?.querySelector("select") ?? content.current)?.focus();
  }, []);

  async function saveChoices() {
    const all = withChoices(banks, choices);
    if (!all) {
      form.setError("root", {
        message: "Nothing is different yet. Change something, or cancel.",
      });
      return;
    }
    try {
      await save({ all, revision });
      onSaved("The bank categories were saved.");
    } catch (error) {
      if (error instanceof ApiError && error.code === "OLD_REVISION")
        setRevision((await refetch()).data?.revision ?? revision);
      form.setError("root", { message: whyNotMatched(error) });
    }
  }

  return (
    <Form
      title="Match bank categories"
      form={form}
      first="first"
      onSave={saveChoices}
      onCancel={onCancel}
    >
      <div
        ref={content}
        tabIndex={-1}
        className="flex flex-col gap-4 outline-none"
      >
        <p className="text-sm text-muted-foreground">
          Choose your own category for a category of your bank. The program
          suggests it on the page Review if the payee gives no category, and
          never confirms it by itself.
        </p>
        <p role="status" className="text-sm font-medium empty:-mb-4">
          {changed.size > 0 &&
            `${changed.size === 1 ? "1 match was" : `${String(changed.size)} matches were`} changed in another tab. Each is marked below.`}
        </p>
        {banks.length === 0 && (
          <p className="text-sm">
            There is nothing to match. Open a file of a bank that sends
            categories, and choose its account first.
          </p>
        )}
        {banks.map((bank) => (
          <fieldset key={bank.key} className="flex flex-col gap-3">
            <legend className="mb-2 font-semibold break-words">
              {bank.name}
            </legend>
            <div className="grid gap-x-4 gap-y-2 sm:grid-cols-2">
              {bank.categories.map((one) => (
                <Match
                  key={one.key}
                  toMatch={one}
                  value={choices.get(one.key) ?? one.categoryId}
                  categories={categories}
                  isChanged={changed.has(one.key)}
                  onChange={(id) => {
                    setChoices((before) => new Map(before).set(one.key, id));
                  }}
                />
              ))}
            </div>
          </fieldset>
        ))}
        {withoutBank > 0 && (
          <p className="text-sm">
            {count(withoutBank, "row")} with a bank category{" "}
            {withoutBank === 1 ? "is" : "are"} left out, because the account has
            no bank name. Enter it on the page{" "}
            <a href="#/accounts" className="font-medium text-primary underline">
              Accounts
            </a>
            .
          </p>
        )}
        {open.files_not_counted > 0 && (
          <p className="text-sm">
            {count(open.files_not_counted, "file")}{" "}
            {open.files_not_counted === 1 ? "is" : "are"} left out, because the
            account or the layout is not chosen yet.
          </p>
        )}
        {open.not_shown > 0 && (
          <p className="text-sm">
            Only the most frequent ones are shown.{" "}
            {open.not_shown.toLocaleString("en")} more are in the open files.
          </p>
        )}
      </div>
    </Form>
  );
}

function Match({
  toMatch: { name, rows, categoryId },
  value,
  categories,
  isChanged,
  onChange,
}: {
  toMatch: ToMatch;
  value: string;
  categories: Category[];
  /** Another tab saved something else since the form was opened. */
  isChanged: boolean;
  onChange: (id: string) => void;
}) {
  const chosen = categories.find((one) => one.id === value);
  const isArchived = chosen?.is_active === false;
  const where = rows > 0 ? count(rows, "open row") : "Not in the open files";
  return (
    <Field
      label={name}
      hint={
        isArchived
          ? `${where}. This category is archived, so it is not suggested on the page Review.`
          : where
      }
      note={
        isChanged
          ? `Changed in another tab. Saved now: ${nameOf(categories, categoryId)}.`
          : undefined
      }
      error={undefined}
    >
      {(input) => (
        <select
          {...input}
          value={value}
          onChange={(event) => {
            onChange(event.currentTarget.value);
          }}
        >
          <option value="">None</option>
          {value !== "" && !chosen?.is_active && (
            <option value={value}>{nameOf(categories, value)}</option>
          )}
          <CategoriesByKind all={categories} />
        </select>
      )}
    </Field>
  );
}
