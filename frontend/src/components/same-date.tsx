import { useEffect, useId, useRef, useState } from "react";

import { Checkbox } from "@/components/checkbox";
import { Button } from "@/components/ui/button";
import { useSetChangeoverDate } from "@/lib/accounts";
import type { Account } from "@/lib/api";
import { explain } from "@/lib/problems";
import { useRowsTakenOut } from "@/lib/review";
import { count } from "@/lib/session";

interface SameDateProps {
  /** The new changeover date of the account that was saved. */
  day: string;
  name: string;
  /** The accounts with another date or none. At least one. */
  others: Account[];
  /** Gets what the page says about it. */
  onSaved: (message: string) => void;
  onCancel: () => void;
}

/** Offers the changeover date of one account to the others (Export Design §4). */
export function SameDate({
  day,
  name,
  others,
  onSaved,
  onCancel,
}: SameDateProps) {
  const titleId = useId();
  const title = useRef<HTMLHeadingElement>(null);
  const [ticks, setTicks] = useState<Record<string, boolean>>({});
  const { mutate: save, error, isPending } = useSetChangeoverDate();
  // An account that has a date keeps it, unless the user decides otherwise.
  const isTicked = (one: Account) =>
    ticks[one.id] ?? one.changeover_date === null;
  const ticked = others.filter(isTicked);

  useEffect(() => {
    title.current?.focus();
  }, []);

  return (
    <form
      aria-labelledby={titleId}
      className="flex flex-col gap-4 rounded-lg border bg-card p-6"
      onSubmit={(event) => {
        event.preventDefault();
        if (isPending || ticked.length === 0) return;
        save(
          {
            changeover_date: day,
            revisions: Object.fromEntries(
              ticked.map((one) => [one.id, one.revision]),
            ),
          },
          {
            onSuccess: () => {
              onSaved(
                `The changeover date ${day} was saved for ${ticked.map((one) => one.name).join(", ")}.`,
              );
            },
          },
        );
      }}
    >
      <h2
        id={titleId}
        ref={title}
        tabIndex={-1}
        className="text-xl font-semibold outline-none"
      >
        Use {day} for your other accounts too?
      </h2>
      <p className="text-sm">
        {name} has this changeover date now. With the same date everywhere, the
        program does not have to ask about transfers around it.
      </p>
      {others.map((one) => (
        <OtherAccount
          key={one.id}
          account={one}
          day={day}
          checked={isTicked(one)}
          onChange={(event) => {
            setTicks({ ...ticks, [one.id]: event.target.checked });
          }}
        />
      ))}
      <p role="alert" className="text-sm">
        {error &&
          explain(
            error,
            "The date",
            "one of the accounts was changed in another tab. The list shows the current state. Check it and save again.",
          )}
      </p>
      <div className="flex flex-wrap gap-2">
        <Button
          type="submit"
          disabled={isPending || ticked.length === 0}
          focusableWhenDisabled
        >
          Use this date
        </Button>
        <Button variant="outline" onClick={onCancel}>
          Not now
        </Button>
      </div>
    </form>
  );
}

/** An account that can get the date, and what that changes for it. */
function OtherAccount({
  account,
  day,
  ...input
}: { account: Account; day: string } & Pick<
  React.ComponentProps<"input">,
  "checked" | "onChange"
>) {
  const rows = useRowsTakenOut(account, day);
  return (
    <Checkbox
      {...input}
      label={account.name}
      hint={describeDate(account.changeover_date, day, rows)}
    />
  );
}

/** Says what the new date changes. Without open rows that it concerns, only in general. */
function describeDate(
  before: string | null,
  day: string,
  rows: number,
): string {
  const openRows = count(rows, "open row");
  if (before === null)
    return `No date yet, so everything is exported. ${
      rows > 0
        ? `${openRows} before this date will not be exported.`
        : "With this date, earlier transactions are not exported."
    }`;
  if (before < day)
    return `Exported from ${before} now. ${
      rows > 0
        ? `${openRows} between the two dates will not be exported.`
        : "With the later date, less is exported."
    }`;
  return `Exported from ${before} now. With the earlier date, more is exported. Entries since ${day} that this program did not write would be in your budget twice.`;
}
