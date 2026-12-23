import { useState } from "react";

import { Checkbox } from "@/components/checkbox";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import type { BankRename, LeftText } from "@/lib/api";
import { count } from "@/lib/session";

interface RenameBankProps {
  oldBank: string;
  /** Empty: the account has no bank any more. */
  newBank: string;
  rename: BankRename;
  onConfirm: (takeTexts: boolean) => void;
  onCancel: () => void;
}

/** Whether another bank name changes anything for the saved texts. */
export function concernsTexts({ taken, left, unused }: BankRename): boolean {
  return taken + left.length + unused > 0;
}

/** Asks what happens to the texts of the old bank. Nothing is saved before the answer. */
export function RenameBank({
  oldBank,
  newBank,
  rename: { taken, is_copied, left, unused },
  onConfirm,
  onCancel,
}: RenameBankProps) {
  const [takeTexts, setTakeTexts] = useState(true);
  const texts = taken + left.length;
  return (
    <ConfirmDialog
      open
      title={newBank ? `Change the bank to ${newBank}?` : "Remove the bank?"}
      confirm="Save"
      onConfirm={() => {
        onConfirm(taken > 0 && takeTexts);
      }}
      onCancel={onCancel}
      choice={
        <>
          {taken > 0 && (
            <Checkbox
              label={`Take ${count(taken, "text")} along`}
              hint={
                is_copied
                  ? `Copies them to ${newBank}. They also stay at ${oldBank}, because another account uses it.`
                  : `Moves them from ${oldBank} to ${newBank}.`
              }
              checked={takeTexts}
              onChange={(event) => {
                setTakeTexts(event.currentTarget.checked);
              }}
            />
          )}
          <LeftTexts left={left} oldBank={oldBank} newBank={newBank} />
        </>
      }
    >
      {unused > 0
        ? `${count(unused, "text")} for ${oldBank} will no longer be used for this account. The texts themselves do not change.`
        : `Your payees have ${count(texts, "text")} for ${oldBank}. Texts that are not taken along no longer fit the rows of this account.`}
    </ConfirmDialog>
  );
}

/** Names the texts that stay at the old bank, because another payee has them at the new one. */
export function LeftTexts({
  left,
  oldBank,
  newBank,
}: {
  left: LeftText[];
  oldBank: string;
  newBank: string;
}) {
  if (left.length === 0) return null;
  return (
    <div className="text-sm break-words">
      <p className="font-medium">
        {count(left.length, "text")} {left.length === 1 ? "stays" : "stay"} at{" "}
        {oldBank}:
      </p>
      <ul className="max-h-48 list-disc overflow-y-auto pl-5">
        {left.map((one) => (
          <li key={`${one.match} ${one.text}`}>
            {one.match === "prefix" ? "Starts with" : "Is"} &quot;{one.text}
            &quot; of {one.payee_name}. {one.owner_name}
            {one.owner_is_active ? "" : " (switched off)"} has it at {newBank}{" "}
            already.
          </li>
        ))}
      </ul>
    </div>
  );
}
