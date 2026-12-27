import type { Ref } from "react";

import { Button } from "@/components/ui/button";
import type { RowChange } from "@/lib/correction";

/** Says what changed in the rows behind the user's back. They confirm that they saw it. */
export function ChangedRows({
  isSeveral,
  changes,
  button,
  onSeen,
}: {
  /** Whether the form is for several rows. */
  isSeveral: boolean;
  changes: RowChange[];
  button: Ref<HTMLButtonElement>;
  onSeen: () => void;
}) {
  return (
    <div className="flex flex-col items-start gap-2 rounded-md border border-input p-4 text-sm">
      <p role="alert" className="font-medium">
        {isSeveral ? "These rows were" : "This row was"} changed in the
        meantime, for example in another tab. What you entered is kept. Look at
        the changes before you confirm.
      </p>
      {changes.length > 0 && (
        <ul
          aria-label="Changes"
          className="max-h-48 max-w-full overflow-y-auto pl-5 break-words"
        >
          {changes.map(({ row, parts }) => (
            <li key={row.id} className="list-disc">
              {row.date} {row.original_text}. {parts.join(" ")}
            </li>
          ))}
        </ul>
      )}
      <Button ref={button} size="sm" variant="outline" onClick={onSeen}>
        I&apos;ve looked at it
      </Button>
    </div>
  );
}
