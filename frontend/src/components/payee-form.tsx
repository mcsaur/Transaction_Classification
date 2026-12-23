import { useEffect, useId } from "react";
import {
  FormProvider,
  useForm,
  type FieldValues,
  type Path,
  type UseFormReturn,
} from "react-hook-form";

import { Checkbox } from "@/components/checkbox";
import { Field } from "@/components/field";
import {
  NO_TEXT,
  TextFields,
  textOf,
  valuesOf,
  type TextValues,
} from "@/components/text-fields";
import { Button } from "@/components/ui/button";
import { ApiError, type Payee, type PayeeText } from "@/lib/api";
import {
  asksEachTime,
  KIND_NAMES,
  useAddPayee,
  useChangePayee,
  usePayees,
  useSaveText,
  whyNotSaved,
  whyNoText,
} from "@/lib/payees";

interface FormProps {
  onSaved: (message: string) => void;
  onCancel: () => void;
}

/** The inputs of a payee, and for a new one also those of its first text. */
interface PayeeValues extends TextValues {
  name: string;
  kind: Payee["kind"];
  ask_each_time: boolean;
  is_active: boolean;
}

/**
 * Adds a payee, or changes the one that is given. Keep the same `payee` while the form is open:
 * its revision belongs to the shown values.
 */
export function PayeeForm({
  payee,
  onSaved,
  onCancel,
}: FormProps & { payee?: Payee }) {
  const { data: all = [] } = usePayees();
  const { mutateAsync: add } = useAddPayee();
  const change = useChangePayee(payee ?? NOT_SAVED);
  const form = useForm<PayeeValues>({
    defaultValues: {
      ...NO_TEXT,
      name: payee?.name ?? "",
      kind: payee?.kind ?? "merchant",
      ask_each_time: payee?.ask_each_time ?? false,
      is_active: payee?.is_active ?? true,
    },
  });
  const { register, getValues, setError, setValue } = form;
  const { dirtyFields, errors } = form.formState;

  /** Follows the kind of a new payee until the user decides. */
  function suggest() {
    if (payee || dirtyFields.ask_each_time) return;
    setValue("ask_each_time", asksEachTime(getValues("kind")));
  }

  async function save(values: PayeeValues) {
    const { kind, ask_each_time, is_active } = values;
    const name = values.name.trim();
    const text = values.text.trim() === "" ? null : textOf(values);
    try {
      if (payee) {
        await change.mutateAsync({ name, kind, ask_each_time, is_active });
      } else {
        const aliases = text ? [text] : [];
        await add({ name, kind, ask_each_time, aliases });
      }
    } catch (error) {
      const wrongText = text && whyNoText(error, text, all);
      if (error instanceof ApiError && error.code === "PAYEE_NAME_TAKEN") {
        const message = "Another payee has this name already.";
        setError("name", { message }, { shouldFocus: true });
      } else if (wrongText) {
        setError("text", { message: wrongText }, { shouldFocus: true });
      } else {
        setError("root", { message: whyNotSaved(error, "The payee") });
      }
      return;
    }
    onSaved(`${name} was saved.`);
  }

  return (
    <Form
      title={payee ? `Change ${payee.name}` : "New payee"}
      form={form}
      first="name"
      onSave={save}
      onCancel={onCancel}
    >
      <Field label="Name" error={errors.name?.message}>
        {(input) => (
          <input
            {...input}
            type="text"
            autoComplete="off"
            maxLength={80}
            {...register("name", {
              validate: (name) => name.trim() !== "" || "Enter a name.",
            })}
          />
        )}
      </Field>
      <Field
        label="Kind"
        hint="Withdrawals from cash machines use the payee of the kind Cash."
        error={undefined}
      >
        {(input) => (
          <select {...input} {...register("kind", { onChange: suggest })}>
            {Object.entries(KIND_NAMES).map(([kind, name]) => (
              <option key={kind} value={kind}>
                {name}
              </option>
            ))}
          </select>
        )}
      </Field>
      <Checkbox
        label="Ask each time"
        hint="Every payment can be for something else, for example with friends."
        {...register("ask_each_time")}
      />
      {payee ? (
        <Checkbox
          label="In use"
          hint="The texts of a payee that is switched off fit no rows. Nothing is deleted."
          {...register("is_active")}
        />
      ) : (
        <TextFields optional />
      )}
    </Form>
  );
}

/** Never used for a request: the form for a new payee does not change one. */
const NOT_SAVED: Payee = {
  id: "",
  name: "",
  kind: "other",
  ask_each_time: false,
  is_active: true,
  aliases: [],
  revision: 0,
};

/** Adds a text to a payee, or changes the one that is given. */
export function TextForm({
  payee,
  text: replaced,
  onSaved,
  onCancel,
}: FormProps & { payee: Payee; text?: PayeeText }) {
  const { data: all = [] } = usePayees();
  const { mutateAsync } = useSaveText(payee, replaced);
  const form = useForm<TextValues>({
    defaultValues: replaced ? valuesOf(replaced) : NO_TEXT,
  });

  async function save(values: TextValues) {
    const text = textOf(values);
    try {
      await mutateAsync(text);
    } catch (error) {
      const message = whyNoText(error, text, all);
      if (message) form.setError("text", { message }, { shouldFocus: true });
      else form.setError("root", { message: whyNotSaved(error, "The text") });
      return;
    }
    onSaved(`The text of ${payee.name} was saved.`);
  }

  return (
    <Form
      title={`${replaced ? "Change text" : "New text"} of ${payee.name}`}
      form={form}
      first="text"
      onSave={save}
      onCancel={onCancel}
    >
      <TextFields payeeId={payee.id} {...(replaced && { replaced })} />
    </Form>
  );
}

function Form<Values extends FieldValues>({
  title,
  form,
  first,
  onSave,
  onCancel,
  children,
}: {
  title: string;
  form: UseFormReturn<Values>;
  /** The input that gets the focus when the form opens. */
  first: Path<Values>;
  onSave: (values: Values) => Promise<void>;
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
            Save
          </Button>
          <Button variant="outline" onClick={onCancel}>
            Cancel
          </Button>
        </div>
      </form>
    </FormProvider>
  );
}
