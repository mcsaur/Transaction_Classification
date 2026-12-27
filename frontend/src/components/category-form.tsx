import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";

import { Checkbox } from "@/components/checkbox";
import { Field } from "@/components/field";
import { Form } from "@/components/form";
import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import type { Category } from "@/lib/api";
import {
  categoryNamed,
  checkName,
  childrenOf,
  KIND_NAMES,
  KINDS,
  mainCategories,
  pathOf,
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
  /** The kind that a new one starts with. The user can change it. */
  startKind?: Category["kind"];
  /** What the user should know before they save. */
  note?: string;
  /** Offers a category that has the name already, and gets it. An archived one is in use again. */
  onUse?: (category: Category) => Promise<void> | void;
  onSaved: (message: string, category: Category) => Promise<void> | void;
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
  startKind = "expense",
  note,
  onUse,
  onSaved,
  onCancel,
}: CategoryFormProps) {
  const { data: all = [] } = useCategories();
  const { mutateAsync: add } = useAddCategory();
  const { mutateAsync: change } = useChangeCategory();
  const [isAsking, setIsAsking] = useState(false);
  // Only after a refusal: while the user types a longer name, a shorter one is no mistake.
  const [isRefused, setIsRefused] = useState(false);
  const [isUsing, setIsUsing] = useState(false);
  const form = useForm<CategoryValues>({
    defaultValues: {
      name: category?.name ?? "",
      description: category?.description ?? "",
      kind: category?.kind ?? parent?.kind ?? startKind,
      parent_id: category?.parent_id ?? parent?.id ?? "",
      is_active: category?.is_active ?? true,
    },
  });
  const { register, setError, setValue } = form;
  const [kind, name, parentId] = useWatch({
    control: form.control,
    name: ["kind", "name", "parent_id"],
  });
  const { errors } = form.formState;
  const below = category ? childrenOf(all, category) : [];
  const activeBelow = below.filter((one) => one.is_active);
  // An archived main category is only shown where the category already is.
  const places = mainCategories(all, kind).filter(
    (one) =>
      one.id !== category?.id &&
      (one.is_active || one.id === category?.parent_id),
  );

  const existing =
    onUse && isRefused ? categoryNamed(all, name, parentId || null) : null;

  async function save(values: CategoryValues) {
    const name = values.name.trim();
    const description = values.description.trim();
    const parent_id = values.parent_id === "" ? null : values.parent_id;
    const { kind, is_active } = values;
    let saved: Category;
    try {
      if (category)
        saved = await change({
          category,
          change: { name, description, parent_id, is_active },
        });
      else
        saved = await add({
          name,
          description,
          ...(parent_id === null ? { kind } : { parent_id }),
        });
    } catch (error) {
      const { field, message } = whyNotSaved(error);
      setIsRefused(true);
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
    await onSaved(notes.join(" "), saved);
  }

  /** Takes the category that has the name already, instead of a new one. */
  async function use(one: Category) {
    setIsUsing(true);
    try {
      await onUse?.(
        one.is_active
          ? one
          : await change({ category: one, change: { is_active: true } }),
      );
    } catch (error) {
      setError("root", { message: whyNotSaved(error).message });
    } finally {
      setIsUsing(false);
    }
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
        {note && <p className="text-sm">{note}</p>}
        <Field
          label="Name"
          hint="Without a colon and square brackets, because they have a meaning in the files for budget programs."
          error={
            existing ? describeExisting(all, existing) : errors.name?.message
          }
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
        {existing && (
          <Button
            size="sm"
            variant="outline"
            className="self-start"
            disabled={isUsing}
            focusableWhenDisabled
            onClick={() => {
              void use(existing);
            }}
          >
            {existing.is_active
              ? `Choose ${existing.name}`
              : `Use ${existing.name} again`}
          </Button>
        )}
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
            hint="A refund belongs to a spending category. The kind cannot be changed later."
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

function describeExisting(all: Category[], one: Category): string {
  const what = `You already have ${pathOf(all, one)}, of the kind "${KIND_NAMES[one.kind]}"`;
  return one.is_active ? `${what}.` : `${what}, but it is archived.`;
}
