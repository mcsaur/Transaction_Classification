import { useId } from "react";
import { useController, useFormContext } from "react-hook-form";

import { Field } from "@/components/field";
import { NewCategory, NO_CATEGORIES } from "@/components/new-category";
import { Button } from "@/components/ui/button";
import { KIND_NAMES, KINDS, pathOf, useCategories } from "@/lib/categories";

/** The inputs of a form that chooses several categories. */
export interface CategoryValues {
  category_ids: string[];
  /** Chosen in the list, but not added yet. */
  next_category: string;
}

/** Says that a choice was not added, instead of losing it. */
const NOT_ADDED = 'Press "Add to list" for this one, or choose none.';

/** Chooses the possible categories of a payee inside a form. */
export function CategoryChooser() {
  const { data: all } = useCategories();
  const { control, formState, register, resetField, setFocus, getValues } =
    useFormContext<CategoryValues>();
  const { field } = useController({ control, name: "category_ids" });
  const inputId = useId();
  const chosen = field.value;
  // One that was deleted in another tab stays visible, so that the user can remove it.
  const shown = [
    ...(all ?? []).filter((one) => chosen.includes(one.id)),
    ...chosen.filter((id) => all && !all.some((one) => one.id === id)),
  ];

  function add() {
    const id = getValues("next_category");
    if (id === "") return;
    field.onChange([...chosen, id]);
    resetField("next_category");
    setFocus("next_category");
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-start">
        <div className="min-w-0 grow">
          <Field
            id={inputId}
            label="Possible categories"
            hint={
              all?.length === 0
                ? NO_CATEGORIES
                : "Optional. The program suggests them for this payee, but never chooses one by itself."
            }
            error={formState.errors.next_category?.message}
          >
            {(input) => (
              <select
                {...input}
                {...register("next_category", {
                  validate: (id) => id === "" || NOT_ADDED,
                })}
              >
                <option value="">None</option>
                {KINDS.map((kind) => ({
                  kind,
                  options: (all ?? []).filter(
                    (one) =>
                      one.kind === kind &&
                      one.is_active &&
                      !chosen.includes(one.id),
                  ),
                }))
                  .filter(({ options }) => options.length > 0)
                  .map(({ kind, options }) => (
                    <optgroup key={kind} label={KIND_NAMES[kind]}>
                      {options.map((one) => (
                        <option key={one.id} value={one.id}>
                          {pathOf(all ?? [], one)}
                        </option>
                      ))}
                    </optgroup>
                  ))}
              </select>
            )}
          </Field>
        </div>
        <Button variant="outline" className="shrink-0 sm:mt-6.5" onClick={add}>
          Add to list
        </Button>
        <div className="flex shrink-0 flex-col sm:mt-6.5">
          <NewCategory
            kind="expense"
            note="The category is saved right away, even if you do not save the payee."
            inputId={inputId}
            onChosen={({ id }) => {
              if (!chosen.includes(id)) field.onChange([...chosen, id]);
            }}
          />
        </div>
      </div>
      {shown.length > 0 && (
        <ul aria-label="Chosen categories" className="flex flex-col gap-2">
          {shown.map((one) => {
            const id = typeof one === "string" ? one : one.id;
            const name =
              typeof one === "string"
                ? "A category that was deleted"
                : `${pathOf(all ?? [], one)}${one.is_active ? "" : " (archived)"}`;
            return (
              <li
                key={id}
                className="flex items-center justify-between gap-2 text-sm"
              >
                <span className="min-w-0 break-words">{name}</span>
                <Button
                  variant="outline"
                  size="sm"
                  aria-label={`Remove category: ${name}`}
                  onClick={() => {
                    field.onChange(chosen.filter((other) => other !== id));
                    setFocus("next_category"); // this button disappears
                  }}
                >
                  Remove
                </Button>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
