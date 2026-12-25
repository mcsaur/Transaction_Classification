import { useRef, useState } from "react";

import { CategoriesByKind } from "@/components/category-options";
import { Field } from "@/components/field";
import { Button, LinkButton } from "@/components/ui/button";
import { UnsavedChanges } from "@/components/unsaved-changes";
import { ApiError, type Category, type CategoryNames } from "@/lib/api";
import { KIND_NAMES, KINDS, nameOf, useCategories } from "@/lib/categories";
import {
  ADD,
  alsoChanged,
  countNew,
  describeNew,
  IGNORE,
  isChanged,
  isNew,
  mainOf,
  NO_CHANGES,
  PER_PAYEE,
  toSend,
  useCategoryNames,
  useChooseCategoryNames,
  whyNotChosen,
  WHY_NOT_ADDED,
  withChanges,
  type ChosenName,
} from "@/lib/category-names";
import { BUDGET_PAGES } from "@/lib/navigation";
import { count } from "@/lib/session";

/** Decides what each category name of the budget becomes. */
export function BudgetCategoriesPage() {
  const { data: names, error } = useCategoryNames();
  const { data: categories, isError: noCategories } = useCategories();
  const isClosed = error instanceof ApiError && error.code === "NOT_FOUND";
  return (
    <>
      {isClosed ? (
        <p>No export of a budget is open.</p>
      ) : names && categories ? (
        <NamesForm answer={names} categories={categories} />
      ) : (
        (error !== null || noCategories) && (
          <p role="alert">
            The category names cannot be shown. The program may have stopped.
          </p>
        )
      )}
      <LinkButton variant="outline" href={BUDGET_PAGES[0].address}>
        Back to the export
      </LinkButton>
    </>
  );
}

function NamesForm({
  answer,
  categories,
}: {
  answer: CategoryNames;
  categories: Category[];
}) {
  const { mutateAsync: save, isPending } = useChooseCategoryNames();
  const { refetch } = useCategoryNames();
  // Only what the user changed here. Everything else follows a change in another tab.
  const [changes, setChanges] = useState(NO_CHANGES);
  // Not the newest one: it can arrive without a click, and must not be overwritten unseen.
  const [revision, setRevision] = useState(answer.revision);
  const [message, setMessage] = useState("");
  const [problem, setProblem] = useState("");
  const [isChecked, setIsChecked] = useState(false);
  const form = useRef<HTMLFormElement>(null);
  const names = withChanges(answer.names, changes);
  const added = countNew(names);
  const open = names.filter(({ chosen }) => chosen === "").length;

  if (names.length === 0) return <p>The export has no category names.</p>;

  function change(next: Partial<typeof changes>) {
    setMessage("");
    setProblem("");
    setChanges((before) => ({ ...before, ...next }));
  }

  async function saveAll() {
    setMessage("");
    setProblem("");
    const all = [...added.values()].reduce((sum, some) => sum + some, 0);
    if (names.some(({ chosen, kind }) => chosen === ADD && kind === null)) {
      setIsChecked(true);
      setProblem("Nothing was saved. Choose the kind of each new category.");
      form.current
        ?.querySelector<HTMLSelectElement>("select[data-kind-missing]")
        ?.focus();
      return;
    }
    if (!isNew(names)) {
      setProblem("Nothing is different yet, so nothing was saved.");
      return;
    }
    try {
      const saved = await save({ choices: toSend(names), revision });
      setRevision(saved.revision);
      setChanges(NO_CHANGES);
      setIsChecked(false);
      setMessage(
        all === 0
          ? "Your choices were saved."
          : `Your choices were saved, and ${count(all, "category was", "categories were")} added.`,
      );
    } catch (error) {
      if (error instanceof ApiError && error.code === "OLD_REVISION")
        setRevision((await refetch()).data?.revision ?? revision);
      setProblem(whyNotChosen(error));
    }
  }

  return (
    <>
      <div className="flex flex-col gap-2 text-sm text-muted-foreground">
        <p>
          Decide what each name becomes. Nothing is added before you save, and
          names that you leave open can wait.
        </p>
        <ul className="list-disc pl-5">
          <li>
            <strong>Your own category:</strong> rows with this name belong to
            it.
          </li>
          <li>
            <strong>Add as a new category:</strong> with this name and a kind
            that you confirm.
          </li>
          <li>
            <strong>Decide for each payee:</strong> for a vague name, such as
            Miscellaneous.
          </li>
          <li>
            <strong>Ignore:</strong> its rows teach no category, but still the
            payee.
          </li>
        </ul>
      </div>
      {categories.length === 0 && (
        <p className="rounded-md bg-review-background p-3 text-sm text-review">
          You have no categories yet. If you want to start with the list that
          comes with the program, add it first on the page{" "}
          <a href="#/categories" className="font-medium underline">
            Categories
          </a>
          .
        </p>
      )}
      <form
        ref={form}
        noValidate
        aria-label="Category names"
        className="flex flex-col gap-6 rounded-lg border bg-card p-4"
        onSubmit={(event) => {
          event.preventDefault();
          if (!isPending) void saveAll();
        }}
      >
        <ul className="flex flex-col gap-4">
          {names.map((name) => (
            <li key={name.one.name} className="border-b pb-3">
              <NameChoice
                name={name}
                categories={categories}
                isChecked={isChecked}
                alsoChanged={alsoChanged(names, changes, name.one.name)}
                onChoose={(chosen) => {
                  change({
                    choices: new Map(changes.choices).set(
                      name.one.name,
                      chosen,
                    ),
                  });
                }}
                onKind={(kind) => {
                  change({
                    kinds: new Map(changes.kinds).set(mainOf(name.one.name), {
                      kind,
                      changedAt: name.one.name,
                    }),
                  });
                }}
              />
            </li>
          ))}
        </ul>
        {answer.names_not_shown > 0 && (
          <p className="text-sm">
            Only the most frequent names are shown.{" "}
            {count(answer.names_not_shown, "more name")} cannot be decided here.
          </p>
        )}
        <div className="flex flex-col gap-3">
          <p className="text-sm">
            {added.size > 0 &&
              `Adds ${describeNew(added)}. The kind cannot be changed later. `}
            {open === 0
              ? "All names are decided."
              : `${count(open, "name")} ${open === 1 ? "is" : "are"} still open.`}
          </p>
          <Button
            type="submit"
            className="self-start"
            disabled={isPending}
            focusableWhenDisabled
          >
            Save
          </Button>
          <p role="status" className="text-sm font-medium empty:-mt-3">
            {message}
          </p>
          <p
            role="alert"
            className="text-sm font-medium text-error empty:-mt-3"
          >
            {problem}
          </p>
        </div>
      </form>
      {isChanged(names) && <UnsavedChanges />}
    </>
  );
}

function NameChoice({
  name: { one, chosen, kind },
  categories,
  isChecked,
  alsoChanged,
  onChoose,
  onKind,
}: {
  name: ChosenName;
  categories: Category[];
  /** The user tried to save, so a missing kind is a mistake now. */
  isChecked: boolean;
  /** Other names that got another kind when the user changed the one of this name. */
  alsoChanged: string[];
  onChoose: (chosen: string) => void;
  onKind: (kind: Category["kind"]) => void;
}) {
  const why = one.cannot_add && WHY_NOT_ADDED[one.cannot_add];
  const isCategory = !["", ADD, IGNORE, PER_PAYEE].includes(chosen);
  const isInUse = categories.some(
    (some) => some.id === chosen && some.is_active,
  );
  const isMissing = kind === null;
  return (
    <div className="grid gap-x-4 gap-y-2 sm:grid-cols-2">
      <Field
        label={one.name}
        hint={[count(one.rows, "row"), why].filter(Boolean).join(". ")}
        note={
          chosen === ADD && one.also_adds !== null
            ? `Also adds the main category ${one.also_adds}, if it is not there yet.`
            : undefined
        }
        error={undefined}
      >
        {(input) => (
          <select
            {...input}
            value={chosen}
            onChange={(event) => {
              onChoose(event.currentTarget.value);
            }}
          >
            <option value="">Not decided yet</option>
            {one.cannot_add === null && (
              <option value={ADD}>Add as a new category</option>
            )}
            <option value={PER_PAYEE}>Decide for each payee</option>
            <option value={IGNORE}>Ignore</option>
            {isCategory && !isInUse && (
              <option value={chosen}>{nameOf(categories, chosen)}</option>
            )}
            <CategoriesByKind all={categories} />
          </select>
        )}
      </Field>
      {chosen === ADD &&
        (one.kind_is_fixed && kind !== null ? (
          <p className="text-sm sm:pt-8">
            Kind: {KIND_NAMES[kind]}, as its main category.
          </p>
        ) : (
          <div>
            {" "}
            <Field
              label={`Kind of ${one.name}`}
              hint="It cannot be changed later. A main category and those below it have the same kind."
              error={isChecked && isMissing ? "Choose a kind." : undefined}
            >
              {(input) => (
                <select
                  {...input}
                  {...(isMissing && { "data-kind-missing": true })}
                  value={kind ?? ""}
                  onChange={(event) => {
                    onKind(event.currentTarget.value as Category["kind"]);
                  }}
                >
                  {isMissing && <option value="">Choose</option>}
                  {KINDS.map((some) => (
                    <option key={some} value={some}>
                      {KIND_NAMES[some]}
                    </option>
                  ))}
                </select>
              )}
            </Field>
            <p role="status" className="text-sm font-medium break-words">
              {alsoChanged.length > 0 &&
                `Also changed: ${alsoChanged.join(", ")}.`}
            </p>
          </div>
        ))}
    </div>
  );
}
