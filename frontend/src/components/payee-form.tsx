import { useForm, useWatch } from "react-hook-form";

import {
  CategoryChooser,
  type CategoryValues,
} from "@/components/category-chooser";
import { Checkbox } from "@/components/checkbox";
import { Field } from "@/components/field";
import { Form } from "@/components/form";
import {
  NO_TEXT,
  TextFields,
  textOf,
  valuesOf,
  valuesOfName,
  type TextValues,
} from "@/components/text-fields";
import { Button } from "@/components/ui/button";
import {
  ApiError,
  type NameWithoutPayee,
  type Payee,
  type PayeeText,
} from "@/lib/api";
import {
  canHaveMerchantType,
  MERCHANT_TYPES,
  type MerchantType,
} from "@/lib/merchant-types";
import {
  asksEachTime,
  whichKindSuggested,
  whyAskEachTime,
  KIND_NAMES,
  useAddPayee,
  useChangePayee,
  usePayees,
  useSaveText,
  useSwitchOn,
  whyNoCategory,
  whyNotSaved,
  whyNoText,
  CASH,
  LONGEST_NAME,
  suggestedName,
} from "@/lib/payees";
import { whyNotDone } from "@/lib/problems";

interface FormProps {
  onSaved: (message: string) => void;
  onCancel: () => void;
}

/** The inputs of a payee, and for a new one also those of its first text. */
interface PayeeValues extends TextValues, CategoryValues {
  name: string;
  kind: Payee["kind"];
  /** Empty: not chosen. */
  merchant_type: MerchantType | "";
  ask_each_time: boolean;
  is_active: boolean;
}

/**
 * Adds a payee, or changes the one that is given. Keep the same `payee` while the form is open:
 * its revision belongs to the shown values. A new one can be filled in: from a name in the open
 * files, or for cash.
 */
export function PayeeForm({
  payee,
  found,
  isCash = false,
  onSaved,
  onCancel,
}: FormProps & {
  payee?: Payee;
  found?: NameWithoutPayee;
  isCash?: boolean;
}) {
  const { data: all = [] } = usePayees();
  const { mutateAsync: add } = useAddPayee();
  const change = useChangePayee(payee ?? NOT_SAVED);
  const layoutAsks = found?.ask_each_time ?? false;
  const layoutKind = found?.suggested_kind ?? null;
  const firstKind =
    payee?.kind ?? (isCash ? "cash" : (layoutKind ?? "merchant"));
  const form = useForm<PayeeValues>({
    defaultValues: {
      ...(found ? valuesOfName(found) : NO_TEXT),
      name:
        payee?.name ??
        (isCash
          ? CASH
          : found
            ? suggestedName(found.suggested_payee, found.name)
            : ""),
      kind: firstKind,
      merchant_type: payee?.merchant_type ?? "",
      ask_each_time:
        payee?.ask_each_time ?? asksEachTime(firstKind, layoutAsks),
      is_active: payee?.is_active ?? true,
      category_ids: payee?.category_ids ?? [],
      next_category: "",
    },
  });
  const { register, getValues, setError, setValue } = form;
  const { dirtyFields, errors } = form.formState;
  const hasMerchantType = canHaveMerchantType(
    useWatch({ control: form.control, name: "kind" }),
  );

  /** Follows the kind of a new payee until the user decides. */
  function suggest() {
    if (payee || dirtyFields.ask_each_time) return;
    setValue("ask_each_time", asksEachTime(getValues("kind"), layoutAsks));
  }

  async function save(values: PayeeValues) {
    const { kind, ask_each_time, is_active, category_ids } = values;
    // What was chosen before another kind stays in the form, but is not saved.
    const merchant_type =
      (canHaveMerchantType(kind) && values.merchant_type) || null;
    const name = values.name.trim();
    const text = values.text.trim() === "" ? null : textOf(values);
    try {
      if (payee) {
        await change.mutateAsync({
          name,
          kind,
          merchant_type,
          ask_each_time,
          is_active,
          category_ids,
        });
      } else {
        const aliases = text ? [text] : [];
        await add({
          name,
          kind,
          merchant_type,
          ask_each_time,
          aliases,
          category_ids,
        });
      }
    } catch (error) {
      const wrongText = text && whyNoText(error, text, all);
      const wrongCategory = whyNoCategory(error);
      if (error instanceof ApiError && error.code === "PAYEE_NAME_TAKEN") {
        const message = "Another payee has this name already.";
        setError("name", { message }, { shouldFocus: true });
      } else if (wrongText) {
        setError("text", { message: wrongText }, { shouldFocus: true });
      } else if (wrongCategory) {
        const message = wrongCategory;
        setError("next_category", { message }, { shouldFocus: true });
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
            maxLength={LONGEST_NAME}
            {...register("name", {
              validate: (name) => name.trim() !== "" || "Enter a name.",
            })}
          />
        )}
      </Field>
      <Field
        label="Kind"
        hint={
          (!payee && whichKindSuggested(layoutKind)) ||
          "Withdrawals from cash machines use the payee of the kind Cash."
        }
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
      {hasMerchantType && (
        <Field
          label="Merchant type"
          hint="Optional. For rules about all payees of one type, which follow in a later version."
          error={undefined}
        >
          {(input) => (
            <select {...input} {...register("merchant_type")}>
              <option value="">Not chosen</option>
              {MERCHANT_TYPES.map(([key, name]) => (
                <option key={key} value={key}>
                  {name}
                </option>
              ))}
            </select>
          )}
        </Field>
      )}
      <Checkbox
        label="Ask each time"
        hint={whyAskEachTime(!payee && layoutAsks)}
        {...register("ask_each_time")}
      />
      {payee ? (
        <Checkbox
          label="In use"
          hint="The texts of a payee that is switched off fit no rows. Nothing is deleted."
          {...register("is_active")}
        />
      ) : (
        <TextFields optional {...(found && { found })} />
      )}
      <CategoryChooser />
    </Form>
  );
}

/** Never used for a request: the form for a new payee does not change one. */
const NOT_SAVED: Payee = {
  id: "",
  name: "",
  kind: "other",
  merchant_type: null,
  ask_each_time: false,
  is_active: true,
  aliases: [],
  category_ids: [],
  revision: 0,
};

/** Adds a text to a payee, or changes the one that is given. */
export function TextForm({
  payee,
  text: replaced,
  found,
  onSwitchedOn,
  onSaved,
  onCancel,
}: FormProps & {
  payee: Payee;
  text?: PayeeText;
  /** The name in the open files that the new text is for. */
  found?: NameWithoutPayee;
  /** Gets the payee with its new revision. The form stays open. */
  onSwitchedOn: (payee: Payee) => void;
}) {
  const { data: all = [] } = usePayees();
  const { mutateAsync } = useSaveText(payee, replaced);
  const switchOn = useSwitchOn();
  const form = useForm<TextValues>({
    defaultValues: replaced
      ? valuesOf(replaced)
      : found
        ? valuesOfName(found)
        : NO_TEXT,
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
      {!payee.is_active && (
        <div className="flex flex-col items-start gap-2 text-sm">
          <p className="font-medium break-words">
            {payee.name} is switched off. Its texts fit no rows until you switch
            it on.
          </p>
          <Button
            variant="outline"
            size="sm"
            disabled={switchOn.isPending || form.formState.isSubmitting}
            focusableWhenDisabled
            onClick={() => {
              switchOn.mutate(payee, {
                onSuccess: (changed) => {
                  onSwitchedOn(changed);
                  form.setFocus("text"); // this button disappears
                },
              });
            }}
          >
            Switch on {payee.name}
          </Button>
          <p role="alert" className="text-error">
            {switchOn.error &&
              (switchOn.error instanceof ApiError &&
              switchOn.error.code === "OLD_REVISION"
                ? "The payee was not switched on, because it was changed in another tab. Cancel to see the current state, and try again."
                : whyNotDone(switchOn.error, "The payee was not switched on"))}
          </p>
        </div>
      )}
      <TextFields
        payeeId={payee.id}
        {...(replaced && { replaced })}
        {...(found && { found })}
      />
    </Form>
  );
}
