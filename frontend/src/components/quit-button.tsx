import { useState } from "react";

import { Button } from "@/components/ui/button";
import { sendChange } from "@/lib/api";

interface QuitButtonProps {
  onStopped: () => void;
}

/** Stops the program. Asking first follows in M2-02, when there are open files to lose. */
export function QuitButton({ onStopped }: QuitButtonProps) {
  const [stopping, setStopping] = useState(false);
  const [problem, setProblem] = useState("");

  async function quit() {
    setStopping(true);
    setProblem("");
    const status = await sendChange("/quit");
    if (status === 204) {
      onStopped();
      return;
    }
    setStopping(false);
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
    </div>
  );
}
