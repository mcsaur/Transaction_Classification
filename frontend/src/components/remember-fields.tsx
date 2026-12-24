import { useFormContext } from "react-hook-form";

import { Checkbox } from "@/components/checkbox";
import { Field } from "@/components/field";
import { TextFields, type TextValues } from "@/components/text-fields";
import { Button } from "@/components/ui/button";
import type { NameWithoutPayee, Payee } from "@/lib/api";
import { KIND_NAMES, useSwitchOn } from "@/lib/payees";
import { whyNotDone } from "@/lib/problems";
import type { ChoiceOwner } from "@/lib/remember";

/** What the form contains besides the correction. */
export interface RememberValues extends TextValues {
  remember: "just" | "always";
  /** Only for a new payee. */
  kind: Payee["kind"];
  only_this_account: boolean;
}

interface RememberFieldsProps {
  isAlways: boolean;
  isSeveral: boolean;
  /** For a payee that is asked about each time, the choice is only filled in. */
  isDefault: boolean;
  owner: ChoiceOwner;
  /** Why it is not possible, or null. */
  problem: string | null;
  /** The name to recognize, if the program does not know it yet. */
  found: NameWithoutPayee | null;
  /** The rows that the form corrects. */
  rowIds: string[];
  /** The account, if all rows are from the same one. */
  accountName: string | null;
  /** What else the user should know before saving. */
  notes: (string | null)[];
  onAlways: () => void;
}

/** Asks whether the correction is only for these rows, and what the program needs otherwise. */
export function RememberFields({
  isAlways,
  isSeveral,
  isDefault,
  owner,
  problem,
  found,
  rowIds,
  accountName,
  notes,
  onAlways,
}: RememberFieldsProps) {
  const {
    register,
    formState: { errors },
  } = useFormContext<RememberValues>();
  const input = register("remember", {
    validate: (value) => value === "just" || (problem ?? true),
    onChange: (event: React.ChangeEvent<HTMLInputElement>) => {
      if (event.target.value === "always") onAlways();
    },
  });
  return (
    <fieldset className="flex flex-col gap-4">
      <legend className="mb-2 text-sm font-medium">Next time</legend>
      <Choice
        {...input}
        value="just"
        label={isSeveral ? "Just these" : "Just this one"}
        hint="Nothing is saved."
      />
      <Choice
        {...input}
        value="always"
        label={isDefault ? "Use as default" : "Always for this payee"}
        hint={
          isDefault
            ? "Later rows of this payee are filled in, and you still check each one."
            : "Later rows of this payee are ready without a review. If the store sells all kinds of things, one category may not fit."
        }
      />
      {isAlways && (
        <div className="flex flex-col gap-4 border-l-2 pl-4">
          <p role="status" className="text-sm font-medium break-words">
            {problem}
          </p>
          {errors.remember && !problem && (
            <p className="text-sm font-medium text-error">
              {errors.remember.message}
            </p>
          )}
          {owner.saved && !owner.saved.is_active && (
            <SwitchOn payee={owner.saved} />
          )}
          {!owner.saved && (
            <Field
              label="Kind"
              hint="The new payee is saved with it. People and payment services are asked about each time."
              error={undefined}
            >
              {(field) => (
                <select {...field} {...register("kind")}>
                  {Object.entries(KIND_NAMES).map(([kind, name]) => (
                    <option key={kind} value={kind}>
                      {name}
                    </option>
                  ))}
                </select>
              )}
            </Field>
          )}
          {found && (
            <>
              <p className="text-sm">
                The program recognizes the payee next time by this text:
              </p>
              <TextFields
                found={found}
                rowIds={rowIds}
                {...(owner.saved && { payeeId: owner.saved.id })}
              />
            </>
          )}
          {accountName !== null && (
            <Checkbox
              label={`Only for ${accountName}`}
              hint="Otherwise the choice is for all accounts."
              {...register("only_this_account")}
            />
          )}
          {notes.map(
            (note) =>
              note && (
                <p key={note} className="text-sm break-words">
                  {note}
                </p>
              ),
          )}
        </div>
      )}
    </fieldset>
  );
}

function Choice({
  label,
  hint,
  ...input
}: React.ComponentProps<"input"> & { label: string; hint: string }) {
  const id = `remember-${String(input.value)}`;
  return (
    <div className="flex items-start gap-3">
      <input
        {...input}
        id={id}
        type="radio"
        aria-describedby={`${id}-hint`}
        className="mt-0.5 size-5 shrink-0 accent-primary outline-none focus-visible:ring-3 focus-visible:ring-ring"
      />
      <div>
        <label htmlFor={id} className="text-sm font-medium">
          {label}
        </label>
        <p id={`${id}-hint`} className="text-sm text-muted-foreground">
          {hint}
        </p>
      </div>
    </div>
  );
}

/** The program finds only payees that are in use. It never switches one on by itself. */
function SwitchOn({ payee }: { payee: Payee }) {
  const switchOn = useSwitchOn();
  const { setFocus } = useFormContext<RememberValues>();
  return (
    <div className="flex flex-col items-start gap-2 text-sm">
      <Button
        variant="outline"
        size="sm"
        disabled={switchOn.isPending}
        focusableWhenDisabled
        onClick={() => {
          switchOn.mutate(payee, {
            onSuccess: () => {
              setFocus("remember"); // this button disappears
            },
          });
        }}
      >
        Switch on {payee.name}
      </Button>
      <p role="alert" className="text-error">
        {switchOn.error &&
          whyNotDone(switchOn.error, "The payee was not switched on")}
      </p>
    </div>
  );
}
