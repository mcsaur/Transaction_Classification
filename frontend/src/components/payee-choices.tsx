import { useForm, useWatch } from "react-hook-form";

import { CategoriesByKind } from "@/components/category-options";
import { Field } from "@/components/field";
import { Form } from "@/components/form";
import { Button } from "@/components/ui/button";
import type { Account, Payee, PayeeDefault } from "@/lib/api";
import { nameOf, useCategories, useNewestCategories } from "@/lib/categories";
import {
  describeChoice,
  describeException,
  describePlace,
  typesFor,
  useChangeChoice,
  whyNotThisCategory,
  whatRowsDid,
  whatWasDone,
  whyNotUsed,
  type DeletedChoice,
} from "@/lib/payee-defaults";
import { whyNotSaved } from "@/lib/payees";
import { showDay } from "@/lib/session";
import { TYPE_NAMES, type TransactionType } from "@/lib/transaction-types";

interface ChoiceListProps {
  payee: Payee;
  choices: PayeeDefault[];
  accounts: Account[];
  isBusy: boolean;
  onOpen: (choice: PayeeDefault, button: HTMLElement) => void;
  onSwitch: (choice: PayeeDefault) => void;
  onDelete: (choice: PayeeDefault) => void;
}

/** What the user chose with "always for this payee", or as the default. */
export function ChoiceList({
  payee,
  choices,
  accounts,
  isBusy,
  onOpen,
  onSwitch,
  onDelete,
}: ChoiceListProps) {
  const { data: categories = [] } = useCategories();
  const titleId = `choices-${payee.id}`;
  const button = {
    variant: "outline",
    size: "sm",
    disabled: isBusy,
    focusableWhenDisabled: true,
  } as const;
  return (
    <div className="flex flex-col gap-2">
      <p id={titleId} className="text-sm font-medium">
        {payee.ask_each_time
          ? "Filled in, and you check each row"
          : "Always for this payee"}
      </p>
      <ul aria-labelledby={titleId} className="flex flex-col gap-2">
        {choices.map((choice) => {
          const described = describeChoice(choice, accounts, categories);
          const notes = [
            `Chosen on ${showDay(choice.created_on)}.`,
            describeException(choice),
            !choice.is_active && "Switched off.",
          ].filter(Boolean);
          return (
            <li
              key={choice.id}
              className="flex flex-wrap items-center justify-between gap-2 text-sm"
            >
              <div className="min-w-0 break-words">
                <p>{described}</p>
                <p className="text-muted-foreground">{notes.join(" ")}</p>
                <p className="font-medium">{whyNotUsed(choice, categories)}</p>
              </div>
              <span className="flex flex-wrap gap-2">
                <Button
                  {...button}
                  aria-label={`Change choice: ${described}`}
                  onClick={(event) => {
                    onOpen(choice, event.currentTarget);
                  }}
                >
                  Change
                </Button>
                <Button
                  {...button}
                  aria-label={`${choice.is_active ? "Switch off" : "Switch on"} choice: ${described}`}
                  onClick={() => {
                    onSwitch(choice);
                  }}
                >
                  {choice.is_active ? "Switch off" : "Switch on"}
                </Button>
                <Button
                  {...button}
                  aria-label={`Delete choice: ${described}`}
                  onClick={() => {
                    onDelete(choice);
                  }}
                >
                  Delete
                </Button>
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

/** What the user deleted since the page was opened, and could want back. */
export function DeletedChoices({
  payee,
  deleted,
  accounts,
  isBusy,
  onBringBack,
}: {
  payee: Payee;
  deleted: DeletedChoice[];
  accounts: Account[];
  isBusy: boolean;
  onBringBack: (choice: PayeeDefault) => void;
}) {
  const { data: categories = [] } = useCategories();
  return (
    <ul
      aria-label={`Deleted choices for ${payee.name}`}
      className="flex flex-col gap-2"
    >
      {deleted.map(({ choice, rows }) => {
        const described = describeChoice(choice, accounts, categories);
        return (
          <li
            key={choice.id}
            className="flex flex-wrap items-center justify-between gap-2 text-sm"
          >
            <div className="min-w-0 break-words">
              <p>Deleted: {described}</p>
              <p className="text-muted-foreground">
                {!choice.is_active && "It was switched off. "}
                {whatRowsDid(rows, categories)} You can bring it back until you
                leave this page.
              </p>
            </div>
            <Button
              variant="outline"
              size="sm"
              disabled={isBusy}
              focusableWhenDisabled
              aria-label={`Bring back choice: ${described}`}
              onClick={() => {
                onBringBack(choice);
              }}
            >
              Bring back
            </Button>
          </li>
        );
      })}
    </ul>
  );
}

interface ChoiceValues {
  category: string;
  /** Empty: the user has to choose. */
  type: TransactionType | "";
}

/**
 * Changes category and type. Keep the same `choice` while the form is open: its revision belongs
 * to the shown values.
 */
export function ChoiceForm({
  payee,
  choice,
  accounts,
  onSaved,
  onCancel,
}: {
  payee: Payee;
  choice: PayeeDefault;
  accounts: Account[];
  onSaved: (message: string) => void;
  onCancel: () => void;
}) {
  const { data: categories = [] } = useCategories();
  const newestCategories = useNewestCategories();
  const { mutateAsync } = useChangeChoice();
  const form = useForm<ChoiceValues>({
    defaultValues: { category: choice.category_id, type: choice.type },
  });
  const { control, register, setError, setValue, getValues } = form;
  const { errors } = form.formState;
  const { category, type } = useWatch({ control }) as ChoiceValues;
  const possible = (id: string) =>
    typesFor(
      choice,
      categories.find((one) => one.id === id),
    );
  // For money out, for example, there is no category for income.
  const suitable = categories.filter((one) => possible(one.id).length > 0);
  const isOffered = suitable.some(
    (one) => one.id === category && one.is_active,
  );

  async function save(values: ChoiceValues) {
    if (values.type === "") return;
    const change = { category_id: values.category, type: values.type };
    let saved;
    try {
      saved = await mutateAsync({ choice, change });
    } catch (error) {
      const message = whyNotThisCategory(error);
      if (message) setError("category", { message }, { shouldFocus: true });
      else setError("root", { message: whyNotSaved(error, "The choice") });
      return;
    }
    onSaved(whatWasDone("save", payee, saved, newestCategories()));
  }

  return (
    <Form
      title={`Change choice for ${payee.name}`}
      form={form}
      first="category"
      onSave={save}
      onCancel={onCancel}
    >
      <p className="text-sm">
        {describePlace(choice, accounts)}. Rows that you confirmed do not
        change.
      </p>
      <Field label="Category" error={errors.category?.message}>
        {(input) => (
          <select
            {...input}
            value={category}
            {...register("category", {
              onChange: () => {
                // Never another type by itself: a refund must not become income.
                const { category, type } = getValues();
                if (type !== "" && !possible(category).includes(type))
                  setValue("type", "");
              },
            })}
          >
            {!isOffered && (
              <option value={category}>{nameOf(categories, category)}</option>
            )}
            <CategoriesByKind all={categories} some={suitable} />
          </select>
        )}
      </Field>
      <Field
        label="Type"
        hint="Only types that suit the category."
        error={errors.type?.message}
      >
        {(input) => (
          <select
            {...input}
            value={type}
            {...register("type", {
              validate: (type) => type !== "" || "Choose the type.",
            })}
          >
            {type === "" && <option value="">Choose</option>}
            {possible(category).map((one) => (
              <option key={one} value={one}>
                {TYPE_NAMES[one]}
              </option>
            ))}
          </select>
        )}
      </Field>
    </Form>
  );
}
