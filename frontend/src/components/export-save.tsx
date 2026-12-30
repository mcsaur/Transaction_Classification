import { Button } from "@/components/ui/button";
import type { ExportCheck, Target } from "@/lib/api";
import {
  hintOf,
  isOutdated,
  targetName,
  type useSaveExport,
} from "@/lib/export";
import { targetAddress } from "@/lib/navigation";
import { count } from "@/lib/session";

/** The button that saves the file, with what to do before the import. */
export function SaveFile({
  check,
  target,
  isBusy,
  onSave,
}: {
  check: ExportCheck;
  target: Target;
  isBusy: boolean;
  onSave: () => void;
}) {
  return (
    <section aria-labelledby="save" className="flex flex-col gap-3 text-sm">
      <h2 id="save" className="text-xl font-semibold">
        Save the file
      </h2>
      <AccountsThere check={check} target={target} />
      <div>
        <Button aria-disabled={isBusy} onClick={onSave}>
          Save the file
        </Button>
      </div>
    </section>
  );
}

/** Says which accounts have to be created or renamed in the budget program first. */
function AccountsThere({
  check: { accounts_not_in_budget: missing },
  target,
}: {
  check: ExportCheck;
  target: Target;
}) {
  // Other files do not say what kind of account a new one is.
  const adds =
    target.format === "qif" ? " New ones would be added as bank accounts." : "";
  if (missing === null)
    return adds ? (
      <p>Create your accounts in your budget program first.{adds}</p>
    ) : null;
  const compared = `Compared with the open budget export (layout “${missing.layout_name}”).`;
  if (missing.accounts.length === 0)
    return <p>Every account in this file is also in your budget. {compared}</p>;
  return (
    <div className="flex flex-col gap-2 rounded-md bg-review-background p-3 text-review">
      <p>
        The open budget export does not have{" "}
        {missing.accounts.length === 1 ? "this account" : "these accounts"}:
      </p>
      <ul className="list-disc pl-5 break-words">
        {missing.accounts.map(({ written, similar }) => (
          <li key={written}>
            {written}
            {similar !== null &&
              ` is called ${similar} there. Give it the same name here and there.`}
          </li>
        ))}
      </ul>
      <p>
        An account without entries can be missing in that export. Look in your
        budget program, and create what is not there first.{adds}
      </p>
      <p>{compared}</p>
    </div>
  );
}

/** Says what happened after the button. It names the file, so it stays true later. */
export function SavedFile({
  save: { data: file, error, isPending, variables },
  targets,
}: {
  save: ReturnType<typeof useSaveExport>;
  targets: Target[];
}) {
  const target = targets.find(
    (one) => one.key === variables?.wanted.target_profile,
  );
  return (
    <>
      <div role="status" className="flex flex-col gap-3 text-sm">
        {isPending && <p>Writing the file …</p>}
        {error && (
          <p className="rounded-md bg-review-background p-3 text-review">
            {!isOutdated(error)
              ? "No file was saved. The program may have stopped."
              : target
                ? "Something has changed since the check, so no file was saved. The check above is new. Look at it again, then save the file."
                : "This budget program was switched off since the check, so no file was saved. Choose another one, or switch it on again."}
          </p>
        )}
        {file && (
          <div className="flex flex-col gap-2 rounded-md bg-ready-background p-3 text-ready">
            <p className="break-words">
              Your browser saves the file as{" "}
              <strong className="font-medium">{file.name}</strong>.
            </p>
            {target?.hints.saved_file && (
              <p>{hintOf(target, target.hints.saved_file)}</p>
            )}
            <p>
              Compare after the import: the file has{" "}
              {count(file.entries, "entry", "entries")}
              {file.transfers > 0 &&
                `, and ${count(file.transfers, "of them is a transfer", "of them are transfers")} between your accounts`}
              .
            </p>
            <p>
              Delete the file after the import. It contains your transactions,
              and this program keeps no copy.
            </p>
          </div>
        )}
      </div>
      {file && target && <ImportSteps target={target} />}
    </>
  );
}

/** Says that the steps may not fit. It goes away once the user has said that they are right. */
function StepsToCheck({ target }: { target: Target }) {
  const { copied_from, format } = target;
  return (
    <p className="font-medium">
      {copied_from
        ? `This profile was copied from ${targetName({ program: copied_from, format })}, and its import steps haven't been checked yet. `
        : "The import steps of this profile haven't been checked yet. "}
      <a
        href={targetAddress(target.key, "change")}
        // This page would forget the saved file and these steps.
        target="_blank"
        rel="noreferrer"
        className="underline"
      >
        Check them (opens a new tab)
      </a>
    </p>
  );
}

/** What to do in the budget program. Not read out with the message, because it is long. */
function ImportSteps({ target }: { target: Target }) {
  const { import_steps: steps, import_notes: notes } = target.hints;
  if (steps.length + notes.length === 0) return null;
  return (
    <section aria-labelledby="import" className="flex flex-col gap-3 text-sm">
      <h2 id="import" className="text-xl font-semibold">
        Import into {targetName(target)}
      </h2>
      {!target.is_builtin && (
        <p>
          These {steps.length > 0 ? "steps" : "notes"} come from the profile{" "}
          {target.program}.
        </p>
      )}
      {target.steps_to_check && steps.length > 0 && (
        <StepsToCheck target={target} />
      )}
      {steps.length > 0 && (
        <ol className="flex list-decimal flex-col gap-2 pl-5 break-words">
          {steps.map((one) => (
            <li key={one}>{one}</li>
          ))}
        </ol>
      )}
      {notes.length > 0 && (
        <>
          <h3 className="text-base font-semibold">
            {target.is_builtin ? "Good to know" : "Notes from this profile"}
          </h3>
          <ul className="flex list-disc flex-col gap-2 pl-5 break-words">
            {notes.map((one) => (
              <li key={one}>{one}</li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
