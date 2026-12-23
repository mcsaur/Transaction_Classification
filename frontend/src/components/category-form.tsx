import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";

import { Checkbox } from "@/components/checkbox";
import { Field } from "@/components/field";
import { Form } from "@/components/form";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import type { Category } from "@/lib/api";
import {
  checkName,
  childrenOf,
  KIND_NAMES,
  KINDS,
  mainCategories,
  useAddCategory,
  useCategories,
  useChangeCategory,
  whyNotSaved,
} from "@/lib/categories";
import { count } from "@/lib/session";

interface CategoryFormProps {
  /** The category to change. Keep the same one while the form is open: it has the revision. */
  category?: Category;
  /** The main category below which a new one is added. */
  parent?: Category;
  onSaved: (message: string) => void;
  onCancel: () => void;
}

interface CategoryValues {
  name: string;
  description: string;
  kind: Category["kind"];
  /** Empty: a main category. */
  parent_id: string;
  is_active: boolean;
}

/** Adds a category, or changes the one that is given. */
export function CategoryForm({
  category,
  parent,
  onSaved,
  onCancel,
}: CategoryFormProps) {
  const { data: all = [] } = useCategories();
  const { mutateAsync: add } = useAddCategory();
  const { mutateAsync: change } = useChangeCategory();
  const [isAsking, setIsAsking] = useState(false);
  const form = useForm<CategoryValues>({
    defaultValues: {
      name: category?.name ?? "",
      description: category?.description ?? "",
      kind: category?.kind ?? parent?.kind ?? "expense",
      parent_id: category?.parent_id ?? parent?.id ?? "",
      is_active: category?.is_active ?? true,
    },
  });
  const { register, setError, setValue } = form;
  const kind = useWatch({ control: form.control, name: "kind" });
  const { errors } = form.formState;
  const below = category ? childrenOf(all, category) : [];
  const activeBelow = below.filter((one) => one.is_active);
  // An archived main category is only shown where the category already is.
  const places = mainCategories(all, kind).filter(
    (one) =>
      one.id !== category?.id &&
      (one.is_active || one.id === category?.parent_id),
  );

  async function save(values: CategoryValues) {
    const name = values.name.trim();
    const description = values.description.trim();
    const parent_id = values.parent_id === "" ? null : values.parent_id;
    const { kind, is_active } = values;
    try {
      if (category)
        await change({
          category,
          change: { name, description, parent_id, is_active },
        });
      else
        await add({
          name,
          description,
          ...(parent_id === null ? { kind } : { parent_id }),
        });
    } catch (error) {
      const { field, message } = whyNotSaved(error);
      setError(field, { message }, { shouldFocus: true });
      return;
    }
    const notes = [`${name} was saved.`];
    if (category && !category.is_active && is_active && below.length > 0)
      notes.push("The categories below it are still archived.");
    if (
      category &&
      (name !== category.name || parent_id !== category.parent_id)
    )
      notes.push(
        "If your budget program already has this category, change it there too. Otherwise the next import adds it a second time.",
      );
    onSaved(notes.join(" "));
  }

  async function askOrSave(values: CategoryValues) {
    if (category?.is_active && !values.is_active && activeBelow.length > 0)
      setIsAsking(true);
    else await save(values);
  }

  return (
    <>
      <Form
        title={
          category
            ? `Change ${category.name}`
            : parent
              ? `New category below ${parent.name}`
              : "New category"
        }
        form={form}
        first="name"
        onSave={askOrSave}
        onCancel={onCancel}
      >
        <Field
          label="Name"
          hint="Without a colon and square brackets, because they have a meaning in the files for budget programs."
          error={errors.name?.message}
        >
          {(input) => (
            <input
              {...input}
              type="text"
              autoComplete="off"
              maxLength={80}
              {...register("name", { validate: checkName })}
            />
          )}
        </Field>
        <Field
          label="Description"
          hint="Optional. Helps to tell similar categories apart. It is not exported."
          error={undefined}
        >
          {(input) => (
            <input
              {...input}
              type="text"
              autoComplete="off"
              maxLength={200}
              {...register("description")}
            />
          )}
        </Field>
        {!category && !parent && (
          <Field
            label="Kind"
            hint="The kind cannot be changed later."
            error={undefined}
          >
            {(input) => (
              <select
                {...input}
                {...register("kind", {
                  // The place belongs to the kind.
                  onChange: () => {
                    setValue("parent_id", "");
                  },
                })}
              >
                {KINDS.map((kind) => (
                  <option key={kind} value={kind}>
                    {KIND_NAMES[kind]}
                  </option>
                ))}
              </select>
            )}
          </Field>
        )}
        {below.length > 0 ? (
          <p className="text-sm text-muted-foreground">
            This stays a main category, because it has others below it.
          </p>
        ) : (
          <Field
            label="Place"
            hint="There are two levels. Main categories can be chosen for transactions too."
            error={errors.parent_id?.message}
          >
            {(input) => (
              <select {...input} {...register("parent_id")}>
                <option value="">Main category</option>
                {places.map((one) => (
                  <option key={one.id} value={one.id}>
                    Below {one.name}
                    {!one.is_active && " (archived)"}
                  </option>
                ))}
              </select>
            )}
          </Field>
        )}
        {category && (
          <Checkbox
            label="In use"
            hint="Without this, the category is archived: it is not offered any more, but nothing is deleted."
            {...register("is_active")}
          />
        )}
      </Form>
      {category && isAsking && (
        <ConfirmDialog
          open
          title={`Archive ${category.name}?`}
          confirm="Archive"
          onConfirm={() => {
            setIsAsking(false);
            void form.handleSubmit(save)();
          }}
          onCancel={() => {
            setIsAsking(false);
          }}
        >
          This also archives{" "}
          {count(activeBelow.length, "category", "categories")} below it. If you
          use {category.name} again later, you choose for each of them.
        </ConfirmDialog>
      )}
    </>
  );
}
