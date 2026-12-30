import { useState } from "react";

import { TargetForm } from "@/components/target-form";
import { LinkButton } from "@/components/ui/button";
import type { SavedTarget } from "@/lib/api";
import { targetName, useSavedTargets } from "@/lib/export";
import { targetAddress } from "@/lib/navigation";

/** Copies a budget program, or changes one of the user's own. */
export function TargetPage({
  target: { key, isCopy },
}: {
  target: { key: string; isCopy: boolean };
}) {
  // An older state would look as if another tab had changed something.
  const { data: targets, isError, isFetchedAfterMount } = useSavedTargets();
  // The copy that was just saved. The page then goes on with it.
  const [added, setAdded] = useState<SavedTarget | null>(null);

  if (!targets || !isFetchedAfterMount)
    return isError ? (
      <p role="alert">
        The budget program cannot be shown. The program may have stopped.
      </p>
    ) : null;
  const target = targets.find((one) => one.key === key);
  const { definition } = target ?? {};
  const refusal = !target
    ? "This budget program is not known here."
    : !definition
      ? "This profile cannot be used, because it breaks a rule of this version of the program."
      : target.is_builtin && !isCopy
        ? "This one comes with the program and cannot be changed. You can copy it and change the copy."
        : null;
  return (
    <>
      <div>
        <LinkButton variant="outline" href="#/settings">
          Back to the budget programs
        </LinkButton>
      </div>
      <p role="status" className="font-medium empty:hidden">
        {added?.key === key &&
          !isCopy &&
          `${targetName(added)} was saved. You can choose it on the page Export.`}
      </p>
      {refusal !== null && <p>{refusal}</p>}
      {refusal === null && target && definition && (
        <TargetForm
          // Another one, or the copy after it was saved, starts with its own values.
          key={`${key} ${String(isCopy)}`}
          target={target}
          definition={definition}
          targets={targets}
          isCopy={isCopy}
          onAdded={(saved) => {
            setAdded(saved);
            window.location.hash = targetAddress(saved.key, "change");
          }}
        />
      )}
      {refusal !== null && target?.is_builtin && (
        <LinkButton href={targetAddress(key, "copy")}>
          Copy {targetName(target)}
        </LinkButton>
      )}
    </>
  );
}
