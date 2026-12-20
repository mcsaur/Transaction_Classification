import { useState } from "react";

import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { sendChange, type Session } from "@/lib/api";
import { count, useReloadSession } from "@/lib/session";

interface QuitButtonProps {
  onStopped: () => void;
}

/** Stops the program. It refuses while files are open, and then the page asks the user. */
export function QuitButton({ onStopped }: QuitButtonProps) {
  const [stopping, setStopping] = useState(false);
  const [problem, setProblem] = useState("");
  // What the user is asked to discard. Only this state, not a later one.
  const [asked, setAsked] = useState<Session | null>(null);
  const [changed, setChanged] = useState(false);
  const reload = useReloadSession();

  async function quit(agreed?: Session) {
    setStopping(true);
    setProblem("");
    const status = await sendChange("/quit", agreed?.revision);
    if (status === 204) {
      onStopped();
      return;
    }
    if (status === 409 || status === 412) {
      try {
        setAsked(await reload());
        setChanged(status === 412);
      } catch {
        setAsked(null);
        setProblem("The program does not answer. It may have stopped already.");
      }
      setStopping(false);
      return;
    }
    setStopping(false);
    setAsked(null);
    setProblem(
      status === null
        ? "The program does not answer. It may have stopped already."
        : `The program did not stop (code ${String(status)}). Press Ctrl+C in its window instead.`,
    );
  }

  return (
    <div className="flex flex-col items-end gap-2">
      <Button
        variant="outline"
        disabled={stopping}
        focusableWhenDisabled
        onClick={() => {
          void quit();
        }}
      >
        Quit
      </Button>
      <p role="alert" className="text-right text-sm">
        {problem}
      </p>
      <ConfirmDialog
        open={asked !== null}
        title={`Discard ${count(asked?.files.length ?? 0, "open file")} and quit?`}
        confirm="Discard and quit"
        onConfirm={() => {
          if (asked && !stopping) void quit(asked);
        }}
        onCancel={() => {
          setAsked(null);
        }}
      >
        {changed && "The open files have changed in the meantime. "}
        The files exist only in memory, so your work on them is lost. The
        downloads from your bank are not touched.
      </ConfirmDialog>
    </div>
  );
}
