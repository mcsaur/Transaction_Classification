import { useEffect, useState } from "react";

import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { holdPage } from "@/lib/navigation";

/** Asks before the page is left. Show it only while something is changed and not saved. */
export function UnsavedChanges() {
  // Where the user wants to go.
  const [next, setNext] = useState<string | null>(null);
  const [isAgreed, setIsAgreed] = useState(false);

  useEffect(() => (isAgreed ? undefined : holdPage(setNext)), [isAgreed]);

  useEffect(() => {
    // Only now is the page free to go.
    if (isAgreed && next !== null) window.location.hash = next;
  }, [isAgreed, next]);

  return (
    <ConfirmDialog
      open={next !== null && !isAgreed}
      title="Leave without saving?"
      confirm="Leave"
      onConfirm={() => {
        setIsAgreed(true);
      }}
      onCancel={() => {
        setNext(null);
      }}
    >
      What you changed on this page is not saved yet, and it is lost if you
      leave.
    </ConfirmDialog>
  );
}
