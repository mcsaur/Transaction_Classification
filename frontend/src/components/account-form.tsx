import { useEffect, useId, useRef } from "react";
import { useForm } from "react-hook-form";

import { Field } from "@/components/field";
import { Button } from "@/components/ui/button";
import {
  isReferenceKey,
  suggestReferenceKey,
  useAddAccount,
  useChangeAccount,
} from "@/lib/accounts";
import {
  ApiError,
  type Account,
  type AccountChange,
  type NewAccount,
} from "@/lib/api";
import { explain } from "@/lib/problems";

// A currency that the program does not know does not compile here.
const CURRENCIES = [
  "CAD",
  "USD",
  "EUR",
  "GBP",
] as const satisfies NewAccount["currency_code"][];

/** What the inputs contain. An empty date is an empty text there. */
interface Values {
  name: string;
  institution: string;
  currency_code: NewAccount["currency_code"] | "";
  reference_key: string;
  changeover_date: string;
  only_in_budget: boolean;
  is_active: boolean;
}

interface FormProps {
  onSaved: (name: string) => void;
  onCancel: () => void;
}

export function NewAccountForm(props: FormProps) {
  const { mutateAsync: add } = useAddAccount();
  return (
    <AccountForm
      {...props}
      title="New account"
      onSave={async (values) => {
        await add({
          name: values.name,
          institution: values.institution,
          currency_code: values.currency_code as NewAccount["currency_code"],
          reference_key: values.reference_key,
          changeover_date: values.changeover_date || null,
          is_imported: !values.only_in_budget,
        });
      }}
    />
  );
}

/** Keep the same `account` while the form is open: its revision belongs to the shown values. */
export function ChangeAccountForm({
  account,
  ...props
}: FormProps & { account: Account }) {
  const { mutateAsync: save } = useChangeAccount(account);
  return (
    <AccountForm
      {...props}
      title={`Change ${account.name}`}
      account={account}
      onSave={async (values) => {
        const change: AccountChange = {
          name: values.name,
          institution: values.institution,
          changeover_date: values.changeover_date || null,
          is_imported: !values.only_in_budget,
          is_active: values.is_active,
        };
        await save(change);
      }}
    />
  );
}

interface AccountFormProps extends FormProps {
  title: string;
  account?: Account;
  onSave: (values: Values) => Promise<void>;
}

function AccountForm({
  title,
  account,
  onSave,
  onSaved,
  onCancel,
}: AccountFormProps) {
  const titleId = useId();
  const form = useRef<HTMLFormElement>(null);
  const {
    register,
    handleSubmit,
    getValues,
    setError,
    setFocus,
    setValue,
    formState: { dirtyFields, errors, isSubmitted, isSubmitting },
  } = useForm<Values>({
    defaultValues: {
      name: account?.name ?? "",
      institution: account?.institution ?? "",
      currency_code: "",
      reference_key: "",
      changeover_date: account?.changeover_date ?? "",
      only_in_budget: account ? !account.is_imported : false,
      is_active: account?.is_active ?? true,
    },
  });

  useEffect(() => {
    setFocus("name");
  }, [setFocus]);

  /** Follows the name and the bank until the user types a key. */
  function suggest() {
    if (account || dirtyFields.reference_key) return;
    const { institution, name } = getValues();
    setValue("reference_key", suggestReferenceKey(institution, name), {
      shouldValidate: isSubmitted,
    });
  }

  async function save(values: Values) {
    const name = values.name.trim();
    try {
      await onSave({ ...values, name });
    } catch (error) {
      const code = error instanceof ApiError && error.code;
      if (code === "NAME_TAKEN") {
        const message = "Another account has this name already.";
        setError("name", { message }, { shouldFocus: true });
      } else if (code === "REFERENCE_KEY_TAKEN") {
        const message = "Another account has this reference key already.";
        setError("reference_key", { message }, { shouldFocus: true });
      } else {
        setError("root", {
          message: explain(
            error as Error,
            "The account",
            "it was changed in another tab. The list shows the current state. Cancel and open the account again.",
          ),
        });
      }
      return;
    }
    onSaved(name);
  }

  return (
    <form
      ref={form}
      noValidate
      aria-labelledby={titleId}
      className="flex flex-col gap-4 rounded-lg border bg-card p-6"
      onSubmit={(event) => {
        void handleSubmit(save)(event);
      }}
    >
      <h2 id={titleId} className="text-xl font-semibold">
        {title}
      </h2>
      <Field label="Name" error={errors.name?.message}>
        {(input) => (
          <input
            {...input}
            type="text"
            autoComplete="off"
            maxLength={80}
            {...register("name", {
              validate: (name) => name.trim() !== "" || "Enter a name.",
              onChange: suggest,
            })}
          />
        )}
      </Field>
      <Field
        label="Bank"
        hint="Optional. Leave it empty for cash, for example."
        error={errors.institution?.message}
      >
        {(input) => (
          <input
            {...input}
            type="text"
            autoComplete="off"
            maxLength={80}
            {...register("institution", { onChange: suggest })}
          />
        )}
      </Field>
      {account ? (
        <p className="text-sm text-muted-foreground">
          The currency ({account.currency_code}) and the reference key (
          {account.reference_key}) cannot be changed.
        </p>
      ) : (
        <>
          <Field
            label="Currency"
            hint="You cannot change it later."
            error={errors.currency_code?.message}
          >
            {(input) => (
              <select
                {...input}
                {...register("currency_code", {
                  required: "Choose the currency.",
                })}
              >
                <option value="">Choose</option>
                {CURRENCIES.map((code) => (
                  <option key={code}>{code}</option>
                ))}
              </select>
            )}
          </Field>
          <Field
            label="Reference key"
            hint="You can never change it, because it is part of every transaction number. Small letters, digits and hyphens. Do not use your real account number."
            error={errors.reference_key?.message}
          >
            {(input) => (
              <input
                {...input}
                type="text"
                autoComplete="off"
                autoCapitalize="none"
                spellCheck={false}
                maxLength={60}
                {...register("reference_key", {
                  validate: (key) =>
                    isReferenceKey(key) ||
                    "Use 3 to 60 small letters, digits and single hyphens, with fewer than five digits in a row.",
                })}
              />
            )}
          </Field>
        </>
      )}
      <Field
        label="Changeover date"
        hint="Optional. Earlier transactions are shown but not exported, because they are in your budget program already."
        error={errors.changeover_date?.message}
      >
        {(input) => (
          <input
            {...input}
            type="date"
            min="2000-01-01"
            {...register("changeover_date", {
              // The browser knows more than the value: an unfinished date looks like an empty one.
              validate: () =>
                !form.current?.querySelector("input[type=date]:invalid") ||
                "Enter a complete date from 2000 on, or clear it.",
            })}
          />
        )}
      </Field>
      <Checkbox
        label="This account exists only in my budget program"
        hint="You have no bank files for it, but you transfer money to or from it."
        {...register("only_in_budget")}
      />
      {account && (
        <Checkbox
          label="In use"
          hint="Switch off an account that you no longer need. Nothing is deleted."
          {...register("is_active")}
        />
      )}
      <p role="alert" className="text-sm">
        {errors.root?.message}
      </p>
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={isSubmitting} focusableWhenDisabled>
          Save
        </Button>
        <Button variant="outline" onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

function Checkbox({
  label,
  hint,
  ...input
}: React.ComponentProps<"input"> & { label: string; hint: string }) {
  const id = useId();
  return (
    <div className="flex items-start gap-3">
      <input
        {...input}
        id={id}
        type="checkbox"
        aria-describedby={`${id}-hint`}
        className="mt-0.5 size-5 shrink-0 accent-primary outline-none focus-visible:ring-3 focus-visible:ring-ring"
      />
      <div>
        <label htmlFor={id} className="text-sm font-medium">
          {label}
        </label>
        <p id={`${id}-hint`} className="text-sm text-muted-foreground">
          {hint}
        </p>
      </div>
    </div>
  );
}
