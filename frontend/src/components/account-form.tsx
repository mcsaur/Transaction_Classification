import { useEffect, useId, useRef, useState } from "react";
import { useForm, useWatch } from "react-hook-form";

import { Checkbox } from "@/components/checkbox";
import { Field } from "@/components/field";
import { concernsTexts, RenameBank } from "@/components/rename-bank";
import { Button } from "@/components/ui/button";
import {
  isReferenceKey,
  suggestReferenceKey,
  useAccounts,
  useAddAccount,
  useChangeAccount,
} from "@/lib/accounts";
import {
  ApiError,
  tryBank,
  type Account,
  type AccountChange,
  type BankRename,
  type NewAccount,
} from "@/lib/api";
import { banksOf, simpleText } from "@/lib/payees";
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

/** What the page says after saving. */
export interface SavedAccount {
  name: string;
  /** What happened to the texts, if they should be taken along to another bank. */
  moved?: { oldBank: string; newBank: string; texts: BankRename };
  /** The changeover date, if it is new and the account can have bank files. */
  newDate?: string;
  /** A new account for which the user wants to choose a bank file. */
  wantsFile?: Account;
}

interface FormProps {
  onSaved: (saved: SavedAccount) => void;
  onCancel: () => void;
}

export function NewAccountForm(props: FormProps) {
  const { mutateAsync: add } = useAddAccount();
  return (
    <AccountForm
      {...props}
      title="New account"
      canChooseFile
      onSave={async (values, wantsFile) => {
        const account = await add({
          name: values.name,
          institution: values.institution,
          currency_code: values.currency_code as NewAccount["currency_code"],
          reference_key: values.reference_key,
          changeover_date: values.changeover_date || null,
          is_imported: !values.only_in_budget,
        });
        return {
          name: values.name,
          ...newDateIn(values, null),
          ...(wantsFile && { wantsFile: account }),
        };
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
  const [question, setQuestion] = useState<Question | null>(null);
  const oldBank = account.institution;

  /** Returns whether the texts are taken along, or null if the user cancelled. */
  async function askAboutTexts(newBank: string): Promise<boolean | null> {
    if (oldBank === "" || simpleText(newBank) === simpleText(oldBank))
      return false;
    const rename = await tryBank(account.id, newBank);
    if (!concernsTexts(rename)) return false;
    const answer = await new Promise<boolean | null>((onAnswer) => {
      setQuestion({ newBank, rename, onAnswer });
    });
    setQuestion(null);
    return answer;
  }

  return (
    <>
      <AccountForm
        {...props}
        title={`Change ${account.name}`}
        account={account}
        onSave={async (values) => {
          const newBank = values.institution.trim();
          const takesTexts = await askAboutTexts(newBank);
          if (takesTexts === null) return null;
          const change: AccountChange = {
            name: values.name,
            institution: values.institution,
            changeover_date: values.changeover_date || null,
            is_imported: !values.only_in_budget,
            is_active: values.is_active,
            ...(takesTexts && { take_texts: true }),
          };
          const { texts } = await save(change);
          return {
            name: values.name,
            ...(texts && { moved: { oldBank, newBank, texts } }),
            ...newDateIn(values, account.changeover_date),
          };
        }}
      />
      {question && (
        <RenameBank
          oldBank={oldBank}
          newBank={question.newBank}
          rename={question.rename}
          onConfirm={question.onAnswer}
          onCancel={() => {
            question.onAnswer(null);
          }}
        />
      )}
    </>
  );
}

function newDateIn(
  { changeover_date, only_in_budget, is_active }: Values,
  before: string | null,
): Pick<SavedAccount, "newDate"> {
  const isNew = changeover_date !== "" && changeover_date !== before;
  return isNew && is_active && !only_in_budget
    ? { newDate: changeover_date }
    : {};
}

interface Question {
  newBank: string;
  rename: BankRename;
  onAnswer: (takesTexts: boolean | null) => void;
}

interface AccountFormProps extends FormProps {
  title: string;
  account?: Account;
  /** Offers to choose a bank file right after saving. */
  canChooseFile?: boolean;
  /** Returns null if the user changed their mind. Then the form stays as it is. */
  onSave: (values: Values, wantsFile: boolean) => Promise<SavedAccount | null>;
}

function AccountForm({
  title,
  account,
  canChooseFile = false,
  onSave,
  onSaved,
  onCancel,
}: AccountFormProps) {
  const titleId = useId();
  const form = useRef<HTMLFormElement>(null);
  const banksId = useId();
  const fileHint = useId();
  const { data: accounts } = useAccounts();
  const banks = banksOf(
    (accounts ?? []).filter((other) => other.id !== account?.id),
  );
  const {
    control,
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

  const isOnlyInBudget = useWatch({ control, name: "only_in_budget" });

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

  async function save(values: Values, wantsFile: boolean) {
    let saved;
    try {
      saved = await onSave({ ...values, name: values.name.trim() }, wantsFile);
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
    if (saved) onSaved(saved);
  }

  return (
    <form
      ref={form}
      noValidate
      aria-labelledby={titleId}
      className="flex flex-col gap-4 rounded-lg border bg-card p-6"
      onSubmit={(event) => {
        void handleSubmit((values) => save(values, false))(event);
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
          <>
            <input
              {...input}
              type="text"
              autoComplete="off"
              maxLength={80}
              list={banksId}
              {...register("institution", { onChange: suggest })}
            />
            <datalist id={banksId}>
              {[...banks.values()].map((bank) => (
                <option key={bank} value={bank} />
              ))}
            </datalist>
          </>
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
      {canChooseFile && !isOnlyInBudget && (
        <p id={fileHint} className="text-sm text-muted-foreground">
          If you have a file from your bank, you can choose it right away. The
          program reads the column names from the file. You describe a new bank
          only once.
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={isSubmitting} focusableWhenDisabled>
          Save
        </Button>
        {canChooseFile && !isOnlyInBudget && (
          <Button
            variant="outline"
            aria-describedby={fileHint}
            disabled={isSubmitting}
            focusableWhenDisabled
            onClick={() => {
              void handleSubmit((values) => save(values, true))();
            }}
          >
            Save and choose a bank file
          </Button>
        )}
        <Button variant="outline" onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </form>
  );
}
