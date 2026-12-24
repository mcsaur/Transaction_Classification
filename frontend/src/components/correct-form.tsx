import { useId, useState } from "react";
import { useForm, useWatch } from "react-hook-form";

import {
  CategoriesByKind,
  CategoryOptions,
} from "@/components/category-options";
import { Field } from "@/components/field";
import { Form } from "@/components/form";
import { Button } from "@/components/ui/button";
import type { ReviewRow } from "@/lib/api";
import { useCategories } from "@/lib/categories";
import {
  archivedMatchOf,
  asDecision,
  categoriesOfPayee,
  categoryOf,
  describeTypes,
  KEEP,
  OTHER,
  payeeNamed,
  payeeOf,
  startValues,
  stillPossible,
  typeOf,
  typesWith,
  whatBankSays,
  type CorrectionValues,
} from "@/lib/correction";
import { usePayees } from "@/lib/payees";
import {
  canBeCorrected,
  describeArchived,
  MOST_ROWS,
  showSigned,
  useDecide,
  useRows,
  whyNotDecided,
  withParent,
} from "@/lib/review";
import { count } from "@/lib/session";
import { TYPE_NAMES, type TransactionType } from "@/lib/transaction-types";

/** The other rows are only counted, so that the form stays short. */
const ROWS_LISTED = 5;

interface CorrectFormProps {
  /** The rows as the user saw them. Keep the same ones while the form is open. */
  rows: ReviewRow[];
  revision: number;
  /** Where the row is among those that need a review. */
  position: { number: number; all: number } | null;
  /** Whether "Save and next" is offered. */
  hasNext: boolean;
  /** Gets what was done, in words. */
  onSaved: (what: string, isNext: boolean) => Promise<void>;
  onCancel: () => void;
}

/** Chooses payee, category and type for one or several rows, and confirms them. */
export function CorrectForm({
  rows: before,
  revision: revisionBefore,
  position,
  hasNext,
  onSaved,
  onCancel,
}: CorrectFormProps) {
  // Another tab can change the rows. What the user entered stays.
  const { data } = useRows({
    row_ids: before.map((row) => row.id),
    limit: MOST_ROWS,
  });
  const rows = (data?.rows ?? before).filter(canBeCorrected);
  const gone = before.length - rows.length;
  // Of the rows that the form shows, not of a newer list.
  const revision = data?.revision ?? revisionBefore;
  const { data: payees = [] } = usePayees();
  const { data: categories = [] } = useCategories();
  const decide = useDecide();
  const typeText = useId();
  // As soon as the user chooses a category, another payee does not change it.
  const [isCategoryChosen, setIsCategoryChosen] = useState(false);

  const form = useForm<CorrectionValues>({
    defaultValues: startValues(before),
  });
  const {
    control,
    formState,
    register,
    clearErrors,
    setError,
    setFocus,
    setValue,
  } = form;
  const { errors } = formState;
  const entered = useWatch({ control }) as CorrectionValues;
  const values = stillPossible(entered, rows);
  const possible = startValues(rows);
  const result = typesWith(rows, values, categories);
  const problem = result && "problem" in result ? result : null;
  const saved = values.payee === OTHER ? payeeNamed(values.name, payees) : null;
  const ofPayee = categoriesOfPayee(values.payee, rows, payees, categories);
  const [only] = rows.length === 1 ? rows : [];
  const archived = archivedMatchOf(rows);

  /** The categories of a payee that suit all rows. */
  function suitableOf(payee: string) {
    return categoriesOfPayee(payee, rows, payees, categories).filter(
      ({ id }) => {
        const types = typesWith(rows, { ...values, category: id }, categories);
        return types && "types" in types;
      },
    );
  }

  /** Another payee has other categories, so an old suggestion does not stay. */
  function suggestFor(payee: string) {
    if (isCategoryChosen || rows.every((row) => row.decision)) return;
    clearErrors("category");
    if (payee === KEEP) {
      setValue("category", possible.category);
      return;
    }
    const suitable = suitableOf(payee);
    // The category of the bank counts for every payee that gives none.
    if (
      suitable.length === 0 &&
      rows.every((row) => row.category.reason === "bank_category")
    ) {
      setValue("category", possible.category);
      return;
    }
    const [first] = suitable;
    setValue("category", (suitable.length === 1 && first?.id) || "");
  }

  async function save(entered: CorrectionValues, isNext: boolean) {
    // Rows that are right as they are only need to be confirmed.
    const decision =
      asDecision(rows, stillPossible(entered, rows)) ??
      (rows.every((row) => row.can_be_confirmed)
        ? { row_ids: rows.map((row) => row.id), action: "confirm" as const }
        : null);
    if (rows.length === 0) return;
    if (!decision) {
      setError("root", {
        message: "Nothing is different yet. Change something, or cancel.",
      });
      return;
    }
    try {
      const done = await decide.mutateAsync({ decision, revision });
      const what =
        decision.action === "confirm" ? "confirmed" : "corrected and confirmed";
      await onSaved(`${count(done.rows, "row")} ${what}.`, isNext);
    } catch (error) {
      setError("root", { message: whyNotDecided(error, "form") });
    }
  }

  return (
    <Form
      title={
        before.length === 1
          ? `Correct ${before[0]?.original_text ?? ""}`
          : `Correct ${count(before.length, "row")}`
      }
      form={form}
      first="payee"
      submit="Confirm"
      onSave={(values) => save(values, false)}
      other={
        hasNext
          ? { name: "Save and next", onSave: (values) => save(values, true) }
          : null
      }
      onCancel={onCancel}
    >
      {position && (
        <p className="text-sm text-muted-foreground">
          Row {position.number.toLocaleString("en")} of{" "}
          {position.all.toLocaleString("en")} that need review
        </p>
      )}
      <ul className="flex flex-col gap-1 text-sm">
        {rows.slice(0, ROWS_LISTED).map((row) => (
          <li key={row.id} className="flex justify-between gap-4">
            <span className="min-w-0 break-words">
              {row.date} {row.original_text}
            </span>
            <span className="whitespace-nowrap tabular-nums">
              {showSigned(row)}
            </span>
          </li>
        ))}
        {rows.length > ROWS_LISTED && (
          <li>and {count(rows.length - ROWS_LISTED, "more row")}</li>
        )}
      </ul>
      {gone > 0 && (
        <p role="alert" className="text-sm font-medium">
          {rows.length === 0
            ? "None of these rows can be corrected any more. They were closed or left out in another tab."
            : `${count(gone, "row")} cannot be corrected any more, because of a change in another tab. The others can.`}
        </p>
      )}
      <Field label="Payee" error={errors.payee?.message}>
        {(input) => (
          <select
            {...input}
            value={values.payee}
            {...register("payee", {
              // The value of now: right after a change, `values` is still the one before.
              validate: (payee) => {
                if (payee === "" || (payee === KEEP && possible.payee !== KEEP))
                  return "Choose a payee.";
                return (
                  [KEEP, OTHER].includes(payee) ||
                  payees.some((one) => one.id === payee) ||
                  "This payee was deleted. Choose another one."
                );
              },
              onChange: (event: React.ChangeEvent<HTMLSelectElement>) => {
                suggestFor(event.target.value);
              },
            })}
          >
            <KeepOption
              isPossible={possible.payee === KEEP}
              isChosen={values.payee !== ""}
              shown={only && payeeOf(only)?.name}
            />
            <Deleted id={values.payee} known={[KEEP, OTHER, ...payees]} />
            <option value={OTHER}>Another name, only for this</option>
            {payees.map((one) => (
              <option key={one.id} value={one.id}>
                {one.name}
                {!one.is_active && " (switched off)"}
              </option>
            ))}
          </select>
        )}
      </Field>
      {values.payee === OTHER && (
        <div className="flex flex-col items-start gap-2">
          <div className="w-full">
            <Field
              label="Name"
              hint="This name is not saved, so next month the program does not know it."
              error={errors.name?.message}
            >
              {(input) => (
                <input
                  {...input}
                  {...register("name", {
                    validate: (name) => {
                      if (name.trim() === "") return "Enter a name.";
                      return (
                        !payeeNamed(name, payees) ||
                        "This is one of your payees. Use it, or enter another name."
                      );
                    },
                  })}
                  autoComplete="off"
                  maxLength={80}
                />
              )}
            </Field>
          </div>
          <p role="status" className="text-sm">
            {saved &&
              (saved.is_active
                ? `${saved.name} is one of your payees.`
                : `${saved.name} is one of your payees, but it is switched off. You can use it here; it stays switched off.`)}
          </p>
          {saved && (
            <Button
              size="sm"
              variant="outline"
              onClick={() => {
                setValue("payee", saved.id);
                clearErrors(["payee", "name"]);
                suggestFor(saved.id);
                setFocus("payee"); // this button disappears
              }}
            >
              Use {saved.name}
            </Button>
          )}
        </div>
      )}
      <Field
        label="Category"
        hint={
          categories.length === 0
            ? "There are no categories yet. Add them on the Categories page."
            : whatBankSays(rows)
        }
        note={
          archived &&
          values.category === "" &&
          suitableOf(values.payee).length === 0
            ? describeArchived(archived)
            : undefined
        }
        error={errors.category?.message}
      >
        {(input) => (
          <select
            {...input}
            value={values.category}
            {...register("category", {
              validate: (category) => {
                if (
                  category === "" ||
                  (category === KEEP && possible.category !== KEEP)
                )
                  return "Choose a category.";
                return (
                  category === KEEP ||
                  categories.some(
                    (one) => one.id === category && one.is_active,
                  ) ||
                  "This category was deleted or archived. Choose another one."
                );
              },
              onChange: () => {
                setIsCategoryChosen(true);
              },
            })}
          >
            <KeepOption
              isPossible={possible.category === KEEP}
              isChosen={values.category !== ""}
              shown={only && shownCategory(only)}
            />
            <Deleted
              id={values.category}
              known={[KEEP, ...categories.filter((one) => one.is_active)]}
            />
            <CategoryOptions
              label="Possible categories of this payee"
              some={ofPayee}
              all={categories}
            />
            <CategoriesByKind all={categories} without={ofPayee} />
          </select>
        )}
      </Field>
      <div className="flex flex-col items-start gap-2">
        <div className="w-full">
          <Field label="Type" error={undefined}>
            {(input) => (
              <select
                {...input}
                value={values.type}
                {...register("type", { validate: () => problem === null })}
                aria-invalid={problem !== null}
                aria-describedby={typeText}
              >
                <KeepOption
                  isPossible
                  isChosen
                  shown={only && TYPE_NAMES[typeOf(only)]}
                />
                {(Object.keys(TYPE_NAMES) as TransactionType[])
                  .filter((type) => type !== "unknown")
                  .map((type) => (
                    <option key={type} value={type}>
                      {TYPE_NAMES[type]}
                    </option>
                  ))}
              </select>
            )}
          </Field>
        </div>
        <p
          id={typeText}
          role="status"
          className={
            problem ? "text-sm font-medium text-error" : "text-sm font-medium"
          }
        >
          {problem
            ? problem.problem
            : result &&
              "types" in result &&
              describeTypes(result.types, rows, values.type !== KEEP)}
        </p>
        {problem?.offer && (
          <Button
            size="sm"
            variant="outline"
            onClick={() => {
              if (problem.offer) setValue("type", problem.offer);
              setFocus("type"); // this button disappears
            }}
          >
            Change to {TYPE_NAMES[problem.offer].toLowerCase()}
          </Button>
        )}
      </div>
    </Form>
  );
}

function shownCategory(row: ReviewRow): string | undefined {
  const category = categoryOf(row);
  return category ? withParent(category) : undefined;
}

/** The first choices: nothing yet, and what the rows show if all of them have it. */
function KeepOption({
  isPossible,
  isChosen,
  shown,
}: {
  isPossible: boolean;
  /** Without a choice, the list must not look as if there were one. */
  isChosen: boolean;
  /** Only for a single row. */
  shown: string | undefined;
}) {
  return (
    <>
      {(!isPossible || !isChosen) && <option value="">Choose</option>}
      {isPossible && (
        <option value={KEEP}>
          {shown === undefined ? "As each row shows" : `As shown: ${shown}`}
        </option>
      )}
    </>
  );
}

/** Keeps a choice visible that another tab has taken away. */
function Deleted({
  id,
  known,
}: {
  id: string;
  known: (string | { id: string })[];
}) {
  const isKnown =
    id === "" ||
    known.some((one) => (typeof one === "string" ? one : one.id) === id);
  return isKnown ? null : <option value={id}>Not there any more</option>;
}
