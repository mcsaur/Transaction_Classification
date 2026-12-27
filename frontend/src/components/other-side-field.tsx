import { useFormContext } from "react-hook-form";

import { Field } from "@/components/field";
import type { Account, ReviewRow } from "@/lib/api";
import { ELSEWHERE, whyAsked, type OtherSideValues } from "@/lib/other-side";

/** Asks where the other side of possible transfers is. One answer is for all of the rows. */
export function OtherSideField({
  rows,
  accounts,
  chosen,
  nameOf,
  onAnswer,
}: {
  rows: ReviewRow[];
  /** Those that can have the other side of every row. */
  accounts: Account[];
  chosen: string;
  nameOf: (accountId: string) => string;
  onAnswer: () => void;
}) {
  const {
    register,
    formState: { errors },
  } = useFormContext<OtherSideValues>();
  const isAccount = accounts.some((one) => one.id === chosen);
  return (
    <div className="flex flex-col gap-2 border-l-2 pl-4">
      <p className="text-sm">{whyAsked(rows, nameOf)}</p>
      <Field
        label={
          rows.length === 1
            ? "Where is the other side?"
            : "Where are the other sides?"
        }
        hint={
          isAccount
            ? "Confirmed with only this side. To wait for the file of this account instead, cancel, and say so in the list."
            : undefined
        }
        error={errors.other_side?.message}
      >
        {(input) => (
          <select
            {...input}
            {...register("other_side", {
              // Another tab can switch off the account that was chosen.
              validate: (answer) =>
                answer === ELSEWHERE ||
                accounts.some((one) => one.id === answer) ||
                "Say where the other side is, or choose a category that is not for transfers.",
              onChange: onAnswer,
            })}
          >
            <option value="">Choose</option>
            {accounts.map((one) => (
              <option key={one.id} value={one.id}>
                {one.name}
              </option>
            ))}
            <option value={ELSEWHERE}>
              The other account is not in this program
            </option>
          </select>
        )}
      </Field>
    </div>
  );
}
