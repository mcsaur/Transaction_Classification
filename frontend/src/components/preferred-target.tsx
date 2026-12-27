import { Checkbox } from "@/components/checkbox";
import { ApiError, type Target } from "@/lib/api";
import { targetName } from "@/lib/export";
import {
  useUnsavedPreferences,
  type useChangePreferences,
} from "@/lib/preferences";
import { explain } from "@/lib/problems";

/** Lets the user decide which budget program the page Export starts with. Saved at once. */
export function PreferredTarget({
  target,
  targets,
  saved,
  change: { mutate: change, error },
}: {
  target: Target | undefined;
  targets: Target[];
  saved: string | null;
  change: ReturnType<typeof useChangePreferences>;
}) {
  const preferred = useUnsavedPreferences().reduce(
    (key, { preferred_target }) =>
      preferred_target === undefined ? key : preferred_target,
    saved,
  );
  // One that is switched off is not named, because the page does not start with it.
  const other = targets.find(
    (one) => one.key === preferred && one.key !== target?.key,
  );
  return (
    <>
      {target && (
        <Checkbox
          label="Start with this one next time"
          hint={
            other
              ? `At the moment, this page starts with ${targetName(other)}.`
              : "This page then opens with this budget program. The choice is saved in your settings."
          }
          checked={preferred === target.key}
          onChange={(event) => {
            change({
              preferred_target: event.currentTarget.checked ? target.key : null,
            });
          }}
        />
      )}
      <p role="alert" className="text-sm font-medium text-error empty:hidden">
        {error &&
          (error instanceof ApiError && error.code === "NOT_FOUND"
            ? "Your choice was not saved, because this budget program was switched off in another tab."
            : explain(
                error,
                "Your choice",
                "your settings were changed in another tab. Choose again.",
              ))}
      </p>
    </>
  );
}
