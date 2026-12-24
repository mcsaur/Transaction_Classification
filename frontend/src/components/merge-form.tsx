import { useState } from "react";
import { useForm } from "react-hook-form";

import { Field } from "@/components/field";
import { Form } from "@/components/form";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import type { Category } from "@/lib/api";
import {
  countMatches,
  describeUses,
  useBankCategories,
} from "@/lib/bank-categories";
import {
  countUses,
  pathOf,
  useCategories,
  useMergeCategory,
  whyNotMerged,
} from "@/lib/categories";
import { usePayees } from "@/lib/payees";

interface MergeFormProps {
  /** The category that is deleted. Keep the same one while the form is open. */
  category: Category;
  onMerged: (message: string, into: Category) => void;
  onCancel: () => void;
}

/** Chooses the category that replaces another one, and asks before anything changes. */
export function MergeForm({ category, onMerged, onCancel }: MergeFormProps) {
  const { data: all = [] } = useCategories();
  const { data: payees = [] } = usePayees();
  const { data: matched } = useBankCategories();
  const { mutateAsync: merge } = useMergeCategory();
  const [asksFor, setAsksFor] = useState<Category | null>(null);
  const form = useForm({ defaultValues: { into: "" } });
  const { errors } = form.formState;
  const targets = all.filter(
    (one) =>
      one.kind === category.kind && one.is_active && one.id !== category.id,
  );

  async function save(into: Category) {
    try {
      const changed = await merge({ category, intoId: into.id });
      onMerged(
        `${category.name} was merged into ${pathOf(all, into)}, and ${describeUses(changed.payees, changed.bank_categories)} changed. If your budget program has ${category.name}, merge it there too. Otherwise earlier transactions keep it.`,
        into,
      );
    } catch (error) {
      form.setError("root", { message: whyNotMerged(error) });
    }
  }

  return (
    <>
      <Form
        title={`Merge ${category.name}`}
        form={form}
        first="into"
        submit="Merge"
        onSave={({ into }) => {
          setAsksFor(targets.find((one) => one.id === into) ?? null);
        }}
        onCancel={onCancel}
      >
        <Field
          label="Into"
          hint={
            targets.length > 0
              ? "This category stays. Only categories of the same kind can be merged."
              : "There is no other category of this kind in use."
          }
          error={errors.into?.message}
        >
          {(input) => (
            <select
              {...input}
              {...form.register("into", {
                validate: (id) =>
                  targets.some((one) => one.id === id) || "Choose a category.",
              })}
            >
              <option value="">Choose</option>
              {targets.map((one) => (
                <option key={one.id} value={one.id}>
                  {pathOf(all, one)}
                </option>
              ))}
            </select>
          )}
        </Field>
      </Form>
      {asksFor && (
        <ConfirmDialog
          open
          title={`Merge ${category.name} into ${pathOf(all, asksFor)}?`}
          confirm="Merge"
          onConfirm={() => {
            setAsksFor(null);
            void form.handleSubmit(() => save(asksFor))();
          }}
          onCancel={() => {
            setAsksFor(null);
          }}
        >
          {describeUses(
            countUses(payees, category),
            countMatches(matched?.mappings ?? [], category),
          )}{" "}
          will have {pathOf(all, asksFor)} instead, and {category.name} is
          deleted. This cannot be undone.
        </ConfirmDialog>
      )}
    </>
  );
}
