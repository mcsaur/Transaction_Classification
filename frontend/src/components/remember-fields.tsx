import { useFormContext } from "react-hook-form";

import { Checkbox } from "@/components/checkbox";
import { Choice } from "@/components/choice";
import { Field } from "@/components/field";
import { TextFields, type TextValues } from "@/components/text-fields";
import { Button } from "@/components/ui/button";
import type { NameWithoutPayee, Payee } from "@/lib/api";
import {
  asksEachTime,
  KIND_NAMES,
  useSwitchOn,
  whichKindSuggested,
  whyAskEachTime,
} from "@/lib/payees";
import { whyNotDone } from "@/lib/problems";
import type { ChoiceOwner } from "@/lib/remember";

/** What the form contains besides the correction. */
export interface RememberValues extends TextValues {
  remember: "just" | "always";
  /** Only for a new payee. */
  kind: Payee["kind"];
  /** Only for a new payee. */
  ask_each_time: boolean;
  only_this_account: boolean;
}

interface RememberFieldsProps {
  isAlways: boolean;
  isSeveral: boolean;
  /** For a payee that is asked about each time, the choice is only filled in. */
  isDefault: boolean;
  /** Whether later rows still need an answer about the other side of a transfer. */
  isAskedAgain: boolean;
  owner: ChoiceOwner;
  /** Whether the bank's layout suggests to ask about a new payee each time. */
  layoutAsks: boolean;
  /** The kind that the layout suggests for a new payee, or null. */
  layoutKind: Payee["kind"] | null;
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
  isAskedAgain,
  owner,
  layoutAsks,
  layoutKind,
  problem,
  found,
  rowIds,
  accountName,
  notes,
  onAlways,
}: RememberFieldsProps) {
  const {
    register,
    setValue,
    formState: { errors, dirtyFields },
  } = useFormContext<RememberValues>();
  // Follows the kind until the user decides.
  const kind = register("kind", {
    onChange: (event: React.ChangeEvent<HTMLSelectElement>) => {
      if (dirtyFields.ask_each_time) return;
      const kind = event.target.value as Payee["kind"];
      setValue("ask_each_time", asksEachTime(kind, layoutAsks));
    },
  });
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
            : isAskedAgain
              ? "The payee and category are remembered. Whether the other account is in this program is asked again each time."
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
              hint={`The new payee is saved with it. ${whichKindSuggested(layoutKind) ?? ""}`}
              error={undefined}
            >
              {(field) => (
                <select {...field} {...kind}>
                  {Object.entries(KIND_NAMES).map(([kind, name]) => (
                    <option key={kind} value={kind}>
                      {name}
                    </option>
                  ))}
                </select>
              )}
            </Field>
          )}
          {!owner.saved && (
            <Checkbox
              label="Ask each time"
              hint={whyAskEachTime(layoutAsks)}
              {...register("ask_each_time")}
            />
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
