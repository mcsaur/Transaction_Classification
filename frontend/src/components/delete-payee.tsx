import { useState } from "react";

import { Checkbox } from "@/components/checkbox";
import { NO_WAY_BACK } from "@/components/settings-copies";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import type { Payee } from "@/lib/api";
import { countChoices } from "@/lib/payee-defaults";
import { count } from "@/lib/session";

interface DeletePayeeProps {
  payee: Payee;
  /** How many "always" choices it has. */
  choices: number;
  /** The copies from before upgrades. Undefined: the page does not know them. */
  copies: string[] | undefined;
  onConfirm: (withCopies: boolean) => void;
  onCancel: () => void;
}

/** Asks before a payee is deleted. Deleting the copies too is a choice of its own. */
export function DeletePayee({
  payee,
  choices,
  copies,
  onConfirm,
  onCancel,
}: DeletePayeeProps) {
  const [withCopies, setWithCopies] = useState(false);
  return (
    <ConfirmDialog
      open
      title={`Delete ${payee.name}?`}
      confirm="Delete"
      onConfirm={() => {
        onConfirm(withCopies);
      }}
      onCancel={onCancel}
      choice={
        copies !== undefined &&
        copies.length > 0 && (
          <Checkbox
            label={`Also delete ${count(copies.length, "copy", "copies")} of my settings`}
            hint={NO_WAY_BACK}
            checked={withCopies}
            onChange={(event) => {
              setWithCopies(event.currentTarget.checked);
            }}
          />
        )
      }
    >
      Its texts{choices > 0 && ` and ${countChoices(choices)}`} are deleted too.
      To keep them, switch the payee off instead.
      {copies?.length !== 0 &&
        " Copies of your settings from before upgrades can still contain the name."}
    </ConfirmDialog>
  );
}
