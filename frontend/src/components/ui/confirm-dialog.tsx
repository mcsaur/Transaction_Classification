import { AlertDialog } from "@base-ui/react/alert-dialog";
import { useRef, type ReactNode } from "react";

import { Button } from "@/components/ui/button";

interface ConfirmDialogProps {
  open: boolean;
  title: string;
  children: ReactNode;
  /** A choice that belongs to the question. */
  choice?: ReactNode;
  /** What happens, for example "Discard and quit". */
  confirm: string;
  onConfirm: () => void;
  onCancel: () => void;
}

/** Asks before something is lost. Escape and Cancel change nothing; Cancel has the focus. */
export function ConfirmDialog({
  open,
  title,
  children,
  choice,
  confirm,
  onConfirm,
  onCancel,
}: ConfirmDialogProps) {
  const cancel = useRef<HTMLButtonElement>(null);
  return (
    <AlertDialog.Root
      open={open}
      onOpenChange={(next) => {
        if (!next) onCancel();
      }}
    >
      <AlertDialog.Portal>
        <AlertDialog.Backdrop className="fixed inset-0 bg-background/80" />
        <AlertDialog.Popup
          initialFocus={cancel}
          className="fixed top-1/2 left-1/2 flex max-h-[calc(100%-2rem)] w-[calc(100%-2rem)] max-w-md -translate-x-1/2 -translate-y-1/2 flex-col gap-4 overflow-y-auto rounded-lg border border-input bg-card p-6 outline-none"
        >
          <AlertDialog.Title className="text-xl font-semibold">
            {title}
          </AlertDialog.Title>
          <AlertDialog.Description>{children}</AlertDialog.Description>
          {choice}
          <div className="flex flex-wrap gap-2">
            <AlertDialog.Close
              ref={cancel}
              render={<Button variant="outline" />}
            >
              Cancel
            </AlertDialog.Close>
            <Button onClick={onConfirm}>{confirm}</Button>
          </div>
        </AlertDialog.Popup>
      </AlertDialog.Portal>
    </AlertDialog.Root>
  );
}
