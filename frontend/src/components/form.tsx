import { useEffect, useId } from "react";
import {
  FormProvider,
  type FieldValues,
  type Path,
  type UseFormReturn,
} from "react-hook-form";

import { Button } from "@/components/ui/button";
import { ButtonWithHint } from "@/components/ui/tooltip";

/** The frame of a form on a page: title, inputs, what went wrong, Save and Cancel. */
export function Form<Values extends FieldValues>({
  title,
  form,
  first,
  submit = "Save",
  onSave,
  other,
  onCancel,
  children,
}: {
  title: string;
  form: UseFormReturn<Values>;
  /** The input that gets the focus when the form opens. */
  first: Path<Values>;
  /** The name of the button that sends the form. */
  submit?: string;
  onSave: (values: Values) => Promise<void> | void;
  /** Another button that sends the form. */
  other?: {
    name: string;
    /** What it does. Shown next to it on demand. */
    hint: string;
    onSave: (values: Values) => Promise<void> | void;
  } | null;
  onCancel: () => void;
  children: React.ReactNode;
}) {
  const titleId = useId();
  const { setFocus } = form;
  const { errors, isSubmitting } = form.formState;

  useEffect(() => {
    setFocus(first);
  }, [setFocus, first]);

  return (
    <FormProvider {...form}>
      <form
        noValidate
        aria-labelledby={titleId}
        className="flex flex-col gap-4 rounded-lg border bg-card p-6"
        onSubmit={(event) => {
          // React also tells the form around a dialog, although it is elsewhere on the page.
          event.stopPropagation();
          void form.handleSubmit(onSave)(event);
        }}
      >
        <h2 id={titleId} className="text-xl font-semibold break-words">
          {title}
        </h2>
        {children}
        <p role="alert" className="text-sm">
          {errors.root?.message}
        </p>
        <div className="flex flex-wrap gap-2">
          <Button type="submit" disabled={isSubmitting} focusableWhenDisabled>
            {submit}
          </Button>
          {other && (
            <ButtonWithHint
              hint={other.hint}
              variant="outline"
              disabled={isSubmitting}
              focusableWhenDisabled
              onClick={() => {
                void form.handleSubmit(other.onSave)();
              }}
            >
              {other.name}
            </ButtonWithHint>
          )}
          <Button variant="outline" onClick={onCancel}>
            Cancel
          </Button>
        </div>
      </form>
    </FormProvider>
  );
}
