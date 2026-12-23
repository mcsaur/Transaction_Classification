import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import type { useDeleteCopies } from "@/lib/payees";
import { whyNotDone } from "@/lib/problems";
import { count } from "@/lib/session";

/** What is lost with the copies. The same words wherever the user is asked. */
export const NO_WAY_BACK =
  "Afterwards, you cannot go back to your settings from before an upgrade.";

interface SettingsCopiesProps {
  names: string[];
  removal: ReturnType<typeof useDeleteCopies>;
  onDeleted: () => void;
}

/**
 * The copies of the settings from before upgrades. This is always here while there are any, so
 * that deleting can be tried again, also after the page was reloaded.
 */
export function SettingsCopies({
  names,
  removal,
  onDeleted,
}: SettingsCopiesProps) {
  const titleId = useId();
  const [isAsked, setIsAsked] = useState(false);
  const isInUse = !removal.isPending && (removal.data?.names.length ?? 0) > 0;

  function remove() {
    setIsAsked(false);
    removal.mutate(undefined, {
      onSuccess: (left) => {
        if (left.names.length === 0) onDeleted();
      },
    });
  }

  return (
    <section aria-labelledby={titleId} className="flex flex-col gap-3 text-sm">
      <h2 id={titleId} className="text-xl font-semibold">
        Copies of your settings
      </h2>
      <p className="text-muted-foreground">
        The program made them before upgrades. They can still contain payees
        that you deleted since then.
      </p>
      <ul aria-labelledby={titleId} className="list-disc pl-5 break-words">
        {names.map((name) => (
          <li key={name}>{name}</li>
        ))}
      </ul>
      <p role="alert" className="font-medium text-error">
        {isInUse &&
          `${count(names.length, "copy", "copies")} could not be deleted, because another program is using ${names.length === 1 ? "it" : "them"}. Close that program and try again.`}
        {removal.error &&
          whyNotDone(removal.error, "The copies were not deleted")}
      </p>
      <Button
        variant="outline"
        className="self-start"
        disabled={removal.isPending}
        focusableWhenDisabled
        onClick={() => {
          // The user has agreed already.
          if (isInUse) remove();
          else setIsAsked(true);
        }}
      >
        {isInUse ? "Try again" : "Delete copies"}
      </Button>
      <ConfirmDialog
        open={isAsked}
        title={`Delete ${count(names.length, "copy", "copies")} of your settings?`}
        confirm="Delete"
        onConfirm={remove}
        onCancel={() => {
          setIsAsked(false);
        }}
      >
        {NO_WAY_BACK} Your current settings stay as they are.
      </ConfirmDialog>
    </section>
  );
}
