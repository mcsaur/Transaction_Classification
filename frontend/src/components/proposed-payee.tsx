import { useId, useState } from "react";

import { CategoriesByKind } from "@/components/category-options";
import { Checkbox } from "@/components/checkbox";
import { Field } from "@/components/field";
import { Button } from "@/components/ui/button";
import type { Category, Proposal } from "@/lib/api";
import { nameOf } from "@/lib/categories";
import { KIND_NAMES, LONGEST_NAME, whyAskEachTime } from "@/lib/payees";
import {
  canChoose,
  fitsOthers,
  keyOf,
  MOVED,
  needsLook,
  WHY_NO_CHOICE,
  type ChosenPayee,
  type PayeeChanges,
} from "@/lib/proposals";
import { count } from "@/lib/session";

/** One payee of the budget, with everything that would be saved for it. */
export function ProposedPayee({
  chosen,
  isOpenAtFirst,
  categories,
  changes,
  nameProblem,
  onChange,
}: {
  chosen: ChosenPayee;
  /** The user came for this payee, so its details are shown. */
  isOpenAtFirst: boolean;
  categories: Category[];
  changes: PayeeChanges;
  /** What is wrong with the new name. */
  nameProblem: string | undefined;
  onChange: (changes: PayeeChanges) => void;
}) {
  const { one, isTicked, canSave, newName, kind, asks } = chosen;
  const [isOpen, setIsOpen] = useState(isOpenAtFirst || needsLook(one));
  // It also stays open while the user types another name.
  if (nameProblem !== undefined && !isOpen) setIsOpen(true);
  // Empty while the user types.
  const name = newName || one.name;
  const details = useId();
  const change = (next: PayeeChanges) => {
    onChange({ ...changes, ...next });
  };
  const leaveOut = (key: string, isIn: boolean) => {
    change({
      parts: new Map(changes.parts).set(key, isIn),
      // The first part that is wanted ticks the payee, unless the user has to check it first.
      ...(!one.is_left_out &&
        !fitsOthers(one) && { isTicked: changes.isTicked ?? true }),
    });
  };
  const what = one.payee_id === null ? "New" : "Saved already";
  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 break-words">
          <Checkbox
            label={name}
            hint={
              (name === one.budget_name
                ? ""
                : `In the budget: ${one.budget_name}. `) +
              `${count(one.rows, "row")}. ${what}: ${KIND_NAMES[kind]}.` +
              (asks ? " You are asked each time." : "") +
              (canSave ? "" : ` ${whatIsMissing(one)}`)
            }
            checked={isTicked}
            disabled={!canSave}
            onChange={(event) => {
              change({ isTicked: event.currentTarget.checked });
            }}
          />
        </div>
        <Button
          variant="outline"
          size="sm"
          aria-label={`Change ${one.name}`}
          aria-expanded={isOpen}
          aria-controls={details}
          onClick={() => {
            setIsOpen(!isOpen);
          }}
        >
          Change
        </Button>
      </div>
      <div className="flex flex-col gap-2 pl-8 text-sm break-words">
        {!isOpen && <Summary chosen={chosen} categories={categories} />}
        {one.texts.map(
          (text) =>
            text.also_fits.length > 0 && (
              <p
                key={keyOf(text)}
                className="rounded-md bg-review-background p-3 text-review"
              >
                &ldquo;{text.text.text}&rdquo; would also fit{" "}
                {count(
                  text.also_fits.length + text.also_fits_not_shown,
                  "other name",
                )}{" "}
                without a payee: {text.also_fits.join(", ")}
                {text.also_fits_not_shown > 0 &&
                  ` and ${text.also_fits_not_shown.toLocaleString("en")} more`}
                . Tick this payee only if they belong to it.
              </p>
            ),
        )}
        <div id={details} hidden={!isOpen}>
          {isOpen && (
            <Details
              chosen={chosen}
              categories={categories}
              onLeaveOut={leaveOut}
              onChange={change}
              typedName={changes.name ?? one.budget_name}
              nameProblem={nameProblem}
              picked={changes.picked}
            />
          )}
        </div>
        {!asks && kind !== "person" && one.categories.length > 0 && (
          <fieldset className="flex flex-col gap-1">
            <legend className="pb-1">
              Possible categories. They are only suggested later:
            </legend>
            {one.categories.map(({ category_id, entries }) => (
              <label key={category_id} className="flex items-start gap-2">
                <input
                  type="checkbox"
                  className="mt-0.5 size-4 shrink-0 accent-primary outline-none focus-visible:ring-3 focus-visible:ring-ring"
                  checked={chosen.categories.includes(category_id)}
                  onChange={(event) => {
                    leaveOut(category_id, event.currentTarget.checked);
                  }}
                />
                {nameOf(categories, category_id)} ({count(entries, "row")})
              </label>
            ))}
          </fieldset>
        )}
      </div>
    </div>
  );
}

function whatIsMissing(one: Proposal): string {
  if (!one.is_recognized)
    return "It cannot be saved without a text that finds it.";
  return "Nothing is selected for it yet.";
}

/** What is saved, in short. */
function Summary({
  chosen: { one, texts, choices },
  categories,
}: {
  chosen: ChosenPayee;
  categories: Category[];
}) {
  return (
    <ul className="flex flex-col gap-1">
      {texts.map((text) => (
        <li key={keyOf(text)}>{describeText(text)}</li>
      ))}
      {choices.map(({ direction, category_id }) => (
        <li key={direction} className="font-medium">
          {MOVED[direction]}: always {nameOf(categories, category_id)} (
          {count(
            one.choices.find((some) => some.direction === direction)?.entries ??
              0,
            "row",
          )}{" "}
          in the budget)
        </li>
      ))}
    </ul>
  );
}

function describeText({ text }: Proposal["texts"][number]): string {
  const what =
    text.match === "prefix"
      ? `Names that start with "${text.text}"`
      : `"${text.text}"`;
  return `${what}, ${text.institution ?? "all banks"}`;
}

function Details({
  chosen: { one, kind, asks, texts, choices },
  categories,
  typedName,
  nameProblem,
  picked,
  onLeaveOut,
  onChange,
}: {
  chosen: ChosenPayee;
  categories: Category[];
  typedName: string;
  nameProblem: string | undefined;
  picked: PayeeChanges["picked"];
  onLeaveOut: (key: string, isIn: boolean) => void;
  onChange: (changes: PayeeChanges) => void;
}) {
  return (
    <div className="flex flex-col gap-3 pb-2">
      {one.payee_id === null && (
        <>
          <Field
            label={`Name of ${one.budget_name}`}
            hint="If you change it, change it in your budget program too."
            error={nameProblem}
          >
            {(input) => (
              <input
                {...input}
                value={typedName}
                maxLength={LONGEST_NAME}
                autoComplete="off"
                onChange={(event) => {
                  onChange({ name: event.currentTarget.value });
                }}
              />
            )}
          </Field>
          <Field label={`Kind of ${one.name}`} error={undefined}>
            {(input) => (
              <select
                {...input}
                value={kind}
                onChange={(event) => {
                  onChange({
                    kind: event.currentTarget.value as Proposal["kind"],
                    // What is usual for the new kind. The user can change it again.
                    asks: undefined,
                  });
                }}
              >
                {Object.entries(KIND_NAMES).map(([some, name]) => (
                  <option key={some} value={some}>
                    {name}
                  </option>
                ))}
              </select>
            )}
          </Field>
          <Checkbox
            label="Ask each time"
            hint={whyAskEachTime(false)}
            checked={asks}
            onChange={(event) => {
              onChange({ asks: event.currentTarget.checked });
            }}
          />
        </>
      )}
      {one.texts.length > 0 && (
        <fieldset className="flex flex-col gap-2">
          <legend className="pb-1 font-medium">Texts that find it</legend>
          {one.texts.map((text) => (
            <Checkbox
              key={keyOf(text)}
              label={describeText(text)}
              hint={`${count(text.rows, "row")}${
                text.text.match === "prefix" ? `: ${text.names.join(", ")}` : ""
              }`}
              checked={texts.includes(text)}
              onChange={(event) => {
                onLeaveOut(keyOf(text), event.currentTarget.checked);
              }}
            />
          ))}
        </fieldset>
      )}
      {one.choices.map((choice) => {
        const { direction, entries, reason, suitable_kinds } = choice;
        if (asks || !canChoose(choice))
          return (
            <p key={direction}>
              {MOVED[direction]}, {count(entries, "row")} in the budget: no
              &ldquo;always&rdquo; choice, because{" "}
              {WHY_NO_CHOICE[asks ? "asks_each_time" : (reason ?? "decide")]}.
            </p>
          );
        const value =
          choices.find((some) => some.direction === direction)?.category_id ??
          "";
        const suitable = categories.filter((some) =>
          suitable_kinds.includes(some.kind),
        );
        const isListed = suitable.some(
          (some) => some.id === value && some.is_active,
        );
        return (
          <Field
            key={direction}
            label={`${MOVED[direction]} of ${one.name}: always`}
            hint={
              `${count(entries, "row")} in the budget.` +
              (reason === "decide"
                ? " The category there is vague, so choose one, or leave it."
                : "")
            }
            error={undefined}
          >
            {(input) => (
              <select
                {...input}
                value={value}
                onChange={(event) => {
                  const category = event.currentTarget.value;
                  onChange({
                    picked: { ...picked, [direction]: category },
                    // Who chooses a category wants it saved, but others have to be checked first.
                    ...(category !== "" &&
                      !fitsOthers(one) && { isTicked: true }),
                  });
                }}
              >
                <option value="">No &ldquo;always&rdquo; choice</option>
                {value !== "" && !isListed && (
                  <option value={value}>{nameOf(categories, value)}</option>
                )}
                <CategoriesByKind all={categories} some={suitable} />
              </select>
            )}
          </Field>
        );
      })}
    </div>
  );
}
