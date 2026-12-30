import { useState } from "react";

import { Button, LinkButton } from "@/components/ui/button";
import type { SavedTarget } from "@/lib/api";
import { targetAddress } from "@/lib/navigation";
import { targetName, useSavedTargets, useSwitchTarget } from "@/lib/export";
import { usePreferences } from "@/lib/preferences";
import { whyNotDone } from "@/lib/problems";

/** The target profiles: those that come with the program, and those of the user. */
export function TargetList() {
  const { data: targets, isError } = useSavedTargets();
  const { data: preferences } = usePreferences();
  const change = useSwitchTarget();
  const [message, setMessage] = useState("");

  function switchTo(target: SavedTarget, on: boolean) {
    setMessage("");
    change.mutate(
      { target, on },
      {
        onSuccess: () => {
          setMessage(
            `${targetName(target)} was switched ${on ? "on" : "off"}.`,
          );
        },
      },
    );
  }

  if (!targets)
    return isError ? (
      <p role="alert">
        The budget programs cannot be shown. The program may have stopped.
      </p>
    ) : null;
  const failed = change.error && change.variables;
  return (
    <>
      <p>
        Files can be written for these programs. What each one expects is
        described in a profile. You choose one on the page{" "}
        <a href="#/export" className="font-medium underline">
          Export
        </a>
        . If yours is not here, copy the one that is most like it and change the
        copy.
      </p>
      <p role="status" className="text-sm empty:hidden">
        {message}
      </p>
      {failed && (
        <p role="alert" className="text-sm font-medium text-error">
          {whyNotDone(
            change.error,
            `${targetName(failed.target)} was not switched ${failed.on ? "on" : "off"}`,
            "budget program",
          )}
        </p>
      )}
      <ul aria-label="Budget programs" className="flex flex-col gap-3">
        {targets.map((target) => (
          <li
            key={target.key}
            className="flex flex-wrap items-start justify-between gap-4 rounded-lg border bg-card p-4"
          >
            <Details
              target={target}
              isPreferred={preferences?.preferred_target === target.key}
            />
            <div className="flex flex-wrap gap-2">
              {target.definition &&
                (["copy", "change"] as const).map(
                  (action) =>
                    !(target.is_builtin && action === "change") && (
                      <LinkButton
                        key={action}
                        variant="outline"
                        size="sm"
                        href={targetAddress(target.key, action)}
                        label={`${action === "copy" ? "Copy" : "Change"} ${targetName(target)}`}
                      >
                        {action === "copy" ? "Copy" : "Change"}
                      </LinkButton>
                    ),
                )}
              {!target.is_builtin && (
                <Button
                  variant="outline"
                  size="sm"
                  aria-label={`Switch ${target.is_active ? "off" : "on"} ${targetName(target)}`}
                  disabled={change.isPending}
                  focusableWhenDisabled
                  onClick={() => {
                    switchTo(target, !target.is_active);
                  }}
                >
                  Switch {target.is_active ? "off" : "on"}
                </Button>
              )}
            </div>
          </li>
        ))}
      </ul>
    </>
  );
}

function Details({
  target,
  isPreferred,
}: {
  target: SavedTarget;
  isPreferred: boolean;
}) {
  const { definition, is_active, is_builtin } = target;
  const versions = definition?.tested_versions ?? [];
  const notes = [
    isPreferred && "Preferred",
    !is_active && "Switched off",
  ].filter(Boolean);
  return (
    <div className="min-w-0 break-words">
      <p className="font-semibold">{targetName(target)}</p>
      <p className="text-sm text-muted-foreground">
        {[
          is_builtin ? "Comes with the program" : "Your own",
          definition &&
            (versions.length > 0
              ? `Tested with ${versions.join(", ")}`
              : "Not tested yet"),
        ]
          .filter(Boolean)
          .join(" · ")}
      </p>
      {notes.length > 0 && <p className="text-sm">{notes.join(" · ")}</p>}
      {definition?.steps_to_check && (
        <p className="text-sm">
          Its import steps are not checked yet. Change it to see them.
        </p>
      )}
      {isPreferred && !is_active && (
        <p className="text-sm">
          The page Export does not start with it until you switch it on again.
        </p>
      )}
      {!definition && (
        <p className="text-sm font-medium text-error">
          This profile cannot be used, because it breaks a rule of this version
          of the program. Nothing was deleted.
        </p>
      )}
    </div>
  );
}
